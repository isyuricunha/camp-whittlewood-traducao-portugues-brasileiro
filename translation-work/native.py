"""Stage and verify a native rebuild with UndertaleModCli."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

from bytecode import string_references
from font import PT_GLYPHS, extend_atlas
from gamemaker import GameData


WORK = Path(__file__).resolve().parent


def run_cli(command, source, scripts, env, output=None):
    args = [*command, "load", str(source)]
    for script in scripts:
        args.extend(("-s", str(WORK / script)))
    if output is not None:
        args.extend(("-o", str(output)))
    try:
        result = subprocess.run(
            args, check=False, capture_output=True, text=True, encoding="utf-8",
            errors="replace", env=env, timeout=120,
        )
    except FileNotFoundError as error:
        raise ValueError("UndertaleModCli ausente no caminho configurado") from error
    if result.returncode or (output is not None and not output.is_file()):
        raise ValueError(f"UndertaleModCli falhou:\n{result.stdout}\n{result.stderr}")


def rewrite_strings(source, replacements, command, *, extend_font=False):
    """Return staged native bytes. Keep the original file open for reading only."""
    source = source.resolve(strict=True)
    baseline = GameData(source.read_bytes())
    expected = list(baseline.strings)
    edits = []
    coverage = baseline.glyphs()
    if extend_font:
        coverage |= frozenset(PT_GLYPHS)
    for index, replacement in sorted(replacements.items()):
        if not 0 <= index < len(expected):
            raise ValueError(f"Índice STRG inválido: {index}")
        if not isinstance(replacement, str) or "\0" in replacement:
            raise ValueError(f"Texto de substituição inválido: {index}")
        replacement.encode("utf-8")
        if expected[index] != replacement:
            missing = set(replacement) - coverage - {"\r", "\n"}
            if missing:
                raise ValueError(f"Glifos ausentes no literal {index}: {sorted(missing)!r}")
            edits.append({"index": index, "original": expected[index], "replacement": replacement})
            expected[index] = replacement

    with tempfile.TemporaryDirectory(prefix="whittlewood-") as tmp:
        tmp = Path(tmp)
        payload = tmp / "edits.json"
        output = tmp / "rebuilt.win"
        payload.write_text(json.dumps(edits), encoding="utf-8", newline="\n")
        env = dict(os.environ, WHITTLEWOOD_STRING_EDITS=str(payload))
        scripts = ["rewrite-strings.csx"]
        if extend_font:
            env["WHITTLEWOOD_FONT_STAGE"] = str(tmp)
            run_cli(command, source, ["export-font.csx"], env)
            atlas = tmp / "atlas"
            extend_atlas(tmp / "original.png", tmp / "original.json", atlas)
            env["WHITTLEWOOD_FONT_STAGE"] = str(atlas)
            scripts.append("import-font.csx")
        run_cli(command, source, scripts, env, output)
        rebuilt = GameData(output.read_bytes())

    if not edits and not extend_font and rebuilt.data != baseline.data:
        raise ValueError("A regravação sem edições alterou o original")
    if rebuilt.strings != tuple(expected):
        raise ValueError("A tabela STRG reconstruída diverge do resultado esperado")
    if tuple(rebuilt.chunks) != tuple(baseline.chunks):
        raise ValueError("A estrutura FORM foi alterada")
    if string_references(rebuilt) != string_references(baseline):
        raise ValueError("A reconstrução alterou as referências do código")
    if rebuilt.glyphs() != coverage:
        raise ValueError("A cobertura da fonte diverge do resultado esperado")
    if source.read_bytes() != baseline.data:
        raise ValueError("O arquivo de origem mudou durante a reconstrução")
    return rebuilt.data
