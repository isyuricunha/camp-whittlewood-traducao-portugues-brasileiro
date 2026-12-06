"""Camp Whittlewood PT-BR workspace commands."""
import argparse
import json
import re
from pathlib import Path
import sys
import tempfile

sys.dont_write_bytecode = True

from catalog import digest, review_counts
from gamemaker import GameData
from deployment import build, verified_output
from journal import Journal
from manual import apply, validate_text
from sources import derive_catalog, source_path, sync
from preflight import doctor


ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "translation-work"
TRANSLATIONS = WORK / "translations"
SOURCE = ROOT / "EN" / "data.win"
PROFILE = "d726f985d8bb0b0bc24f754134935078ca1ce452fc04fa3d5ab570737fd52602"


def line(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def extract(source, decompiled, batch_size, executable):
    if not 1 <= batch_size <= 500:
        raise ValueError("O tamanho do lote deve estar entre 1 e 500")
    if TRANSLATIONS.exists() or TRANSLATIONS.is_symlink():
        raise ValueError("O catálogo já existe")
    raw = source.read_bytes()
    if digest(raw) != PROFILE:
        raise ValueError("O arquivo não corresponde à revisão inicial verificada")
    if SOURCE.is_symlink() or SOURCE.parent.is_symlink():
        raise ValueError("EN contém um link simbólico")
    if SOURCE.exists() and SOURCE.read_bytes() != raw:
        raise ValueError("EN/data.win já existe e está em outra revisão")
    rows, review = derive_catalog(ROOT, GameData(raw), decompiled, executable)
    if len(rows) < 1600 or len(rows) + len(review) != 2287:
        raise ValueError("A desmontagem GML diverge da revisão inicial verificada")

    with tempfile.TemporaryDirectory(prefix=".extract-", dir=ROOT) as staging:
        stage = Path(staging)
        batches = []
        catalog = stage / "translations"
        catalog.mkdir()
        for start in range(0, len(rows), batch_size):
            batch = rows[start:start + batch_size]
            name = f"batch-{len(batches) + 1:04}.jsonl"
            content = "".join(map(line, batch)).encode("utf-8")
            (catalog / name).write_bytes(content)
            identity = "".join(line({k: v for k, v in row.items() if k != "PTBR"}) for row in batch)
            batches.append({"file": name, "entries": len(batch), "source_sha256": digest(identity.encode())})
        review_data = "".join(map(line, review)).encode("utf-8")
        (catalog / "review.jsonl").write_bytes(review_data)
        manifest = {
            "schema": 1, "source": "EN/data.win", "deployment": "PTBR/data.win",
            "source_sha256": PROFILE, "batch_size": batch_size, "entries": len(rows),
            "batches": batches, "review": {**review_counts(review), "sha256": digest(review_data)},
        }
        (catalog / "manifest.json").write_bytes(line(manifest).encode())
        if not SOURCE.exists():
            SOURCE.parent.mkdir(exist_ok=True)
            candidate = stage / "data.win"
            candidate.write_bytes(raw)
            candidate.replace(SOURCE)
        catalog.rename(TRANSLATIONS)
    return {"entries": len(rows), "review": review_counts(review), "batches": len(batches)}


def check(*, check_source=True):
    Journal(ROOT).guard()
    manifest = json.loads((TRANSLATIONS / "manifest.json").read_bytes())
    if manifest["schema"] != 1 or manifest["source"] != "EN/data.win" or manifest["deployment"] != "PTBR/data.win":
        raise ValueError("Manifesto de geração desconhecida")
    if check_source and digest(SOURCE.read_bytes()) != manifest["source_sha256"]:
        raise ValueError("SHA-256 de EN/data.win divergente")
    review_path = TRANSLATIONS / "review.jsonl"
    review_raw = review_path.read_bytes().replace(b"\r\n", b"\n")
    if digest(review_raw) != manifest["review"]["sha256"]:
        raise ValueError("Fila de revisão alterada")
    observed = review_counts([json.loads(raw) for raw in review_raw.splitlines()])
    if any(manifest["review"].get(key, 0) != count for key, count in observed.items()):
        raise ValueError("Contagem de auditoria do catálogo divergente")
    listed = {batch["file"] for batch in manifest["batches"]}
    if len(listed) != len(manifest["batches"]):
        raise ValueError("Lotes repetidos no manifesto")
    observed_batches = {path.name for path in TRANSLATIONS.iterdir()
                        if re.fullmatch(r"batch-[0-9]+\.jsonl", path.name)}
    if listed != observed_batches:
        raise ValueError("Inventário de lotes diverge do manifesto")
    ids = set()
    pending = 0
    for index, batch in enumerate(manifest["batches"], 1):
        name = f"batch-{index:04}.jsonl"
        if batch["file"] != name:
            raise ValueError("Nome de lote incorreto")
        path = TRANSLATIONS / name
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Lote ausente ou redirecionado: {name}")
        records = [json.loads(record) for record in path.read_text(encoding="utf-8").splitlines()]
        if len(records) != batch["entries"]:
            raise ValueError(f"Contagem incorreta em {name}")
        fixed = []
        for row in records:
            if row["id"] in ids or not isinstance(row["PTBR"], str):
                raise ValueError(f"Registro inválido ou duplicado em {name}")
            ids.add(row["id"])
            pending += not bool(row["PTBR"])
            if row["PTBR"]:
                validate_text(row["EN"], row["PTBR"])
            fixed.append(line({k: v for k, v in row.items() if k != "PTBR"}))
        if digest("".join(fixed).encode()) != batch["source_sha256"]:
            raise ValueError(f"Campos imutáveis alterados em {name}")
    if len(ids) != manifest["entries"]:
        raise ValueError("Contagem de entradas divergente")
    return {"entries": len(ids), "pending": pending, "batches": len(manifest["batches"]),
            "review": manifest["review"]["entries"], "technical": observed["technical"], "generation": digest(line(manifest).encode())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("extract")
    init.add_argument("--source-file", required=True, type=Path)
    init.add_argument("--decompiled", type=Path)
    init.add_argument("--utmt", default="UndertaleModCli")
    init.add_argument("--batch-size", default=500, type=int)
    commands.add_parser("check")
    commands.add_parser("status")
    commands.add_parser("verify-output")
    probe = commands.add_parser("doctor")
    probe.add_argument("--utmt", default="UndertaleModCli")
    deploy = commands.add_parser("build")
    deploy.add_argument("--utmt", default="UndertaleModCli")
    commands.add_parser("resume")
    commands.add_parser("recover")
    commands.add_parser("rollback")
    gc = commands.add_parser("gc")
    gc.add_argument("--dry-run", action="store_true")
    apply_cmd = commands.add_parser("apply")
    apply_cmd.add_argument("payload", type=Path)
    apply_cmd.add_argument("--overwrite", action="store_true")
    for name in ("sync", "update-sources", "diff"):
        update = commands.add_parser(name)
        source = update.add_mutually_exclusive_group()
        source.add_argument("--game-root", type=Path)
        source.add_argument("--source-file", type=Path)
        update.add_argument("--decompiled", type=Path)
        update.add_argument("--expected-sha256")
        update.add_argument("--utmt", default="UndertaleModCli")
        if name != "diff":
            update.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "extract":
            result = extract(args.source_file, args.decompiled, args.batch_size, args.utmt)
        elif args.command in {"sync", "update-sources", "diff"}:
            report_path = TRANSLATIONS / "last-diff.json"
            if args.command == "diff" and not any((args.game_root, args.source_file, args.decompiled, args.expected_sha256)):
                Journal(ROOT).guard()
                result = json.loads(report_path.read_bytes()) if report_path.exists() else {"changes": []}
            else:
                candidate = source_path(SOURCE, args.source_file, args.game_root, args.command == "update-sources")
                result = sync(ROOT, SOURCE, TRANSLATIONS, candidate, args.decompiled, args.expected_sha256,
                              check, line, digest, dry_run=args.command == "diff" or args.dry_run, executable=args.utmt)
        elif args.command == "build":
            result = build(ROOT, SOURCE, args.utmt, check, line, digest)
        elif args.command == "doctor":
            result = doctor(ROOT, check, args.utmt)
        elif args.command == "verify-output":
            result = verified_output(ROOT, check, line, digest)
        elif args.command == "apply":
            payload = json.loads(args.payload.read_bytes())
            result = apply(ROOT, TRANSLATIONS, payload, check, line, digest, args.overwrite)
        elif args.command in {"recover", "rollback", "gc"}:
            journal = Journal(ROOT)
            with journal.locked(read_only=args.command == "gc" and args.dry_run):
                if args.command == "recover":
                    result = {"recovered": journal.recover()}
                elif args.command == "rollback":
                    result = journal.rollback()
                else:
                    result = journal.prune(dry_run=args.dry_run)
        else:
            result = check(check_source=args.command == "check")
        sys.stdout.buffer.write(line(result).encode("utf-8"))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1
    return int(bool(result.get("rejected")))


if __name__ == "__main__":
    sys.exit(main())
