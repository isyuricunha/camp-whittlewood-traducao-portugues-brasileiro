"""Reconcile verified native candidates with the accepted source snapshot."""
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from catalog import profile_catalog, review_counts
from gamemaker import GameData
from journal import Journal, read
from inventory import inventory_rows
from preflight import load_receipts, require_cli_version, resolve_cli


def identity_context(row):
    return row["category"], [
        (context["code"], context["category"], context.get("speaker", {}).get("object"),
         context.get("speaker", {}).get("gender"))
        for context in row["context"]
    ]


def reconcile(old_batches, candidates, batch_size):
    """Keep the prior batch whenever a locator still exists."""
    new = {row["id"]: row.copy() for row in candidates}
    fresh_text = Counter(row["EN"] for row in candidates)
    old_text = Counter(row["EN"] for batch in old_batches for row in batch)
    if len(new) != len(candidates):
        raise ValueError("Identidade duplicada na fonte nova")
    batches = []
    changes = []
    for old_batch in old_batches:
        batch = []
        for before in old_batch:
            identifier = before["id"]
            after = new.pop(identifier, None)
            if after is None:
                changes.append({"type": "removed", "before": before})
                continue
            same_text = before["EN"] == after["EN"]
            same_context = identity_context(before) == identity_context(after)
            if not same_text and (fresh_text[before["EN"]] or old_text[after["EN"]]):
                changes.append({"type": "ambiguous", "before": before, "after": after.copy()})
            elif not same_text or not same_context:
                changes.append({"type": "changed", "before": before, "after": after.copy()})
            else:
                after["PTBR"] = before["PTBR"]
            batch.append(after)
        batches.append(batch)
    for after in new.values():
        changes.append({"type": "added", "after": after.copy()})
        if not batches or len(batches[-1]) >= batch_size:
            batches.append([])
        batches[-1].append(after)
    return batches, changes


def source_path(en, source_file=None, game_root=None, discover=False):
    if source_file:
        return source_file
    if game_root:
        if not (game_root / "CampWhittlewood.exe").is_file():
            raise ValueError("A pasta informada não contém CampWhittlewood.exe")
        return game_root / "data.win"
    if not discover:
        return en
    paths = [path for path in installation_candidates() if valid_installation(path)]
    paths = sorted({path.resolve() for path in paths})
    if len(paths) != 1:
        detail = ", ".join(str(path) for path in paths)
        raise ValueError(f"Instalação ausente ou ambígua. Informe --game-root. {detail}".rstrip())
    return paths[0] / "data.win"


def valid_installation(path):
    return (path / "CampWhittlewood.exe").is_file() and (path / "data.win").is_file()


def installation_candidates():
    yield Path.cwd()
    roots = []
    override = os.environ.get("WHITTLEWOOD_STEAM_ROOT")
    if override:
        roots.append(Path(override))
    if os.name == "nt":
        roots.append(Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Steam")
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                roots.append(Path(winreg.QueryValueEx(key, "SteamPath")[0]))
        except FileNotFoundError:
            pass
    else:
        roots.extend([Path.home() / ".local/share/Steam", Path.home() / ".steam/steam"])
    for steam in roots:
        libraries = [steam]
        registry = steam / "steamapps/libraryfolders.vdf"
        if registry.is_file():
            for path in re.findall(r'^\s*"path"\s*"([^"]+)"', registry.read_text(encoding="utf-8-sig"),
                                   flags=re.MULTILINE):
                libraries.append(Path(path.replace("\\\\", "\\")))
        for library in libraries:
            steamapps = library / "steamapps"
            manifest = steamapps / "appmanifest_4813190.acf"
            if not manifest.is_file():
                continue
            content = manifest.read_text(encoding="utf-8-sig")
            app = re.search(r'^\s*"appid"\s*"4813190"', content, re.MULTILINE)
            directory = re.search(r'^\s*"installdir"\s*"([^"\\/]+)"', content, re.MULTILINE)
            if app and directory and directory[1] not in (".", ".."):
                yield steamapps / "common" / directory[1]


def derive_catalog(root, game, decompiled, executable):
    if decompiled:
        rows, review = profile_catalog(game, decompiled)
        rows.extend(inventory_rows(game, decompiled))
        return rows, review
    support, _ = load_receipts(root)
    command = resolve_cli(executable)
    require_cli_version(command, support["utmt_version"])
    with tempfile.TemporaryDirectory(prefix="whittlewood-sources-") as temp:
        area = Path(temp)
        source = area / "data.win"
        source.write_bytes(game.data)
        output = area / "decompiled"
        output.mkdir()
        result = subprocess.run([*command, "dump", str(source), "-o", str(output), "-c", "UMT_DUMP_ALL"],
                                check=False, timeout=120, capture_output=True, text=True,
                                encoding="utf-8", errors="replace")
        decompiled = output / "CodeEntries"
        if result.returncode or not decompiled.is_dir():
            raise ValueError(f"Falha na desmontagem do candidato: {result.stderr}")
        return derive_catalog(root, game, decompiled, executable)


def sync(root, en, translations, candidate, decompiled, expected, verify, line, digest, *, dry_run=False, executable="UndertaleModCli"):
    journal = Journal(root)
    with journal.locked(read_only=dry_run):
        verify(check_source=False)
        manifest_path = translations / "manifest.json"
        previous = json.loads(manifest_path.read_bytes())
        original = candidate.read_bytes()
        fingerprint = digest(original)
        same_source = fingerprint == previous["source_sha256"]
        if same_source and not decompiled:
            if read(en) != original:
                if not dry_run:
                    journal.commit({en.relative_to(root).as_posix(): (read(en), original)})
                return {"source_sha256": fingerprint, "restored": True, "changes": []}
            return {"source_sha256": fingerprint, "changes": []}
        if not same_source and (not expected or not re.fullmatch(r"[a-fA-F0-9]{64}", expected) or fingerprint != expected.lower()):
            raise ValueError("Nova revisão requer --expected-sha256 verificado independentemente")
        game = GameData(original)
        if "CampWhittlewood" not in game.strings or "fnt_dialogue" not in game.strings:
            raise ValueError("O candidato não corresponde a Camp Whittlewood")
        rows, review = derive_catalog(root, game, decompiled, executable)
        if len(rows) < previous["entries"] // 2:
            raise ValueError("Cobertura caiu abruptamente. Confira a edição e a desmontagem")
        previous_batches = []
        for batch in previous["batches"]:
            path = translations / batch["file"]
            previous_batches.append([json.loads(entry) for entry in path.read_bytes().splitlines()])
        batches, changes = reconcile(previous_batches, rows, previous["batch_size"])
        report = {"previous_source_sha256": previous["source_sha256"], "source_sha256": fingerprint,
                  "counts": dict(Counter(change["type"] for change in changes)), "changes": changes}
        if dry_run:
            return report

        updated = {}
        def stage(path, raw):
            updated[path.relative_to(root).as_posix()] = (read(path), raw)

        metadata = []
        for index, batch in enumerate(batches, 1):
            name = f"batch-{index:04}.jsonl"
            stage(translations / name, "".join(map(line, batch)).encode())
            fixed = "".join(line({k: v for k, v in row.items() if k != "PTBR"}) for row in batch).encode()
            metadata.append({"file": name, "entries": len(batch), "source_sha256": digest(fixed)})
        review_bytes = "".join(map(line, review)).encode()
        stage(translations / "review.jsonl", review_bytes)
        if changes or not same_source:
            stage(translations / "last-diff.json", line(report).encode())
        stage(en, original)
        manifest = dict(previous, source_sha256=fingerprint, entries=len(rows), batches=metadata,
                        review={**review_counts(review), "sha256": digest(review_bytes)})
        stage(manifest_path, line(manifest).encode())
        journal.commit(updated)
        return report
