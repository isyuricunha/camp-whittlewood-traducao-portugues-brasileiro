"""Read-only, cross-platform preflight for the localization workspace."""
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

from catalog import digest
from gamemaker import GameData
from native import run_cli


def guarded_file(root, name):
    path = root / name
    if not path.is_relative_to(root) or not path.resolve().is_relative_to(root) or path.is_symlink():
        raise ValueError(f"Caminho inválido no recibo: {name}")
    return path


def verified_bytes(root, name, specification):
    raw = guarded_file(root, name).read_bytes()
    kind = specification["mode"]
    if kind == "lf":
        raw = raw.replace(b"\r\n", b"\n")
    elif kind != "binary":
        raise ValueError(f"Modo de integridade desconhecido: {kind}")
    if digest(raw) != specification["sha256"]:
        raise ValueError(f"Checksum SHA-256 divergente: {name}")
    return raw


def load_receipts(root):
    support = json.loads(guarded_file(root, "translation-work/runtime-support.json").read_bytes())
    if support["schema"] != 1:
        raise ValueError("Recibo de runtime incompatível")
    toolchain = json.loads(verified_bytes(root, "translation-work/toolchain.json", support["toolchain"]))
    if toolchain["schema"] != 1:
        raise ValueError("Recibo da ferramenta incompatível")
    shapes = json.loads(verified_bytes(root, "translation-work/engine-shapes.json", toolchain["shapes"]))
    if shapes["schema"] != 1:
        raise ValueError("Recibo do formato incompatível")
    for name, entry in toolchain["files"].items():
        verified_bytes(root, name, entry)
    return support, shapes


def resolve_cli(executable):
    raw = Path(executable).expanduser()
    if raw.suffix.lower() == ".dll":
        if not raw.is_file():
            raise ValueError(f"Dependência ausente: {raw}")
        dotnet = shutil.which("dotnet")
        if not dotnet:
            raise ValueError("Runtime ausente: dotnet 10 para executar UndertaleModCli.dll")
        return [dotnet, str(raw.resolve())]
    found = shutil.which(str(raw))
    if not found:
        raise ValueError(f"Dependência ausente no PATH: {executable}")
    return [found]


def require_cli_version(command, expected):
    try:
        version = subprocess.run(
            [*command, "--version"], capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=30, check=False,
        )
    except OSError as error:
        raise ValueError("Runtime nativo indisponível ou incompatível com a arquitetura") from error
    if version.returncode:
        raise ValueError(f"Runtime ou dependência do UndertaleModCli indisponível: {version.stderr.strip()}")
    if version.stdout.strip() != expected:
        raise ValueError(f"Versão do UndertaleModCli não verificada: {version.stdout.strip()}")
    return version.stdout.strip()


def doctor(root, check, executable, *, host=None, architecture=None):
    host = host or platform.system()
    architecture = (architecture or platform.machine()).lower()
    support, shapes = load_receipts(root)
    if architecture not in support["platforms"].get(host, []):
        raise ValueError(f"Arquitetura ou sistema sem suporte: {host}/{architecture}")
    if sys.version_info < (3, 10):
        raise ValueError("Runtime ausente: Python 3.10 ou mais recente")
    command = resolve_cli(executable)
    try:
        from PIL import Image, ImageFont
    except ImportError as error:
        raise ValueError("Dependência ausente: Pillow") from error
    version = require_cli_version(command, support["utmt_version"])
    fixture = guarded_file(root, "translation-work/tests/fixtures/blank.win")
    try:
        baseline = GameData(fixture.read_bytes())
        index = shapes["fixture_index"]
        original = baseline.strings[index]
        if original != shapes["fixture_original"]:
            raise ValueError("literal de teste inesperado")
    except (IndexError, OSError, ValueError) as error:
        raise ValueError(f"Fixture GameMaker inválida: {error}") from error

    status = check(check_source=False)
    replacement = original + " ABC"
    with tempfile.TemporaryDirectory(prefix="whittlewood-doctor-") as temporary:
        area = Path(temporary)
        edits = area / "edits.json"
        output = area / "rebuild.win"
        edits.write_text(json.dumps([{
            "index": index, "original": original, "replacement": replacement,
        }]), encoding="utf-8")
        run_cli(command, fixture, ["rewrite-strings.csx"],
                dict(os.environ, WHITTLEWOOD_STRING_EDITS=str(edits)), output)
        parsed = GameData(output.read_bytes())
        expected = list(baseline.strings)
        expected[index] = replacement
        if parsed.strings != tuple(expected) or tuple(parsed.chunks) != tuple(baseline.chunks):
            raise ValueError("Fixture reconstruída diverge da tabela esperada")
        font = ImageFont.truetype(str(guarded_file(root, "translation-work/vendor/russo-one/RussoOne-Regular.ttf")), 12)
        if not font.getmask("Ação").getbbox():
            raise ValueError("O rasterizador não produziu pixels de teste")
        with Image.new("RGBA", (16, 16)) as image:
            image.save(area / "test.png")
        with Image.open(area / "test.png") as image:
            image.verify()
    return {"doctor": "ok", "host": host, "architecture": architecture,
            "utmt": version, "generation": status["generation"]}
