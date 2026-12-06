"""Build native deployment files and verify their checked-in receipt."""
import json

from bytecode import string_references
from gamemaker import GameData
from journal import Journal, read
from inventory import rewrite_inventory
from native import rewrite_strings
from chalk import assets, rewrite_chalk
from preflight import resolve_cli

MEMBERS = ("data.win", "OFL-Russo-One.txt")
OFL_SHA256 = "3ac1301549523d9861fedca12871f24e575fbd26d520632fc00ba849b471d275"


def workspace(root, status, line, digest):
    translations = root / "translation-work/translations"
    manifest = json.loads((translations / "manifest.json").read_bytes())
    rows = []
    for batch in manifest["batches"]:
        rows.extend(json.loads(entry) for entry in (translations / batch["file"]).read_bytes().splitlines())
    records = sorted((row["id"], row["category"], row["PTBR"]) for row in rows)
    if len(records) != status["entries"] or not records or any(not row[2] for row in records):
        raise ValueError(f"Build incompleto: {status['pending']} entradas pendentes")
    if status["review"]:
        raise ValueError(f"Cobertura pendente: {status['review']} literais ainda requerem classificação")
    proof = {
        "schema": 1, "complete": True, "entries": len(records), "pending": 0,
        "generation": status["generation"], "source_sha256": manifest["source_sha256"],
        "translations_sha256": digest(line(records).encode()),
    }
    chalk = assets(root, proof["source_sha256"])
    if chalk:
        proof["chalk_assets"] = chalk
    return proof, rows


def inventory(root, allow_missing=False):
    output = root / "PTBR"
    if output.resolve() != output or output.is_symlink():
        raise ValueError("Destino PTBR redirecionado")
    found = set()
    if output.exists():
        for path in output.iterdir():
            if path.is_symlink() or not path.is_file() or path.name not in MEMBERS:
                raise ValueError(f"Arquivo inesperado na saída: {path.name}")
            found.add(path.name)
    if not allow_missing and found != set(MEMBERS):
        raise ValueError("PTBR ausente ou incompleto")


def verified_output(root, check, line, digest):
    source = root / "EN/data.win"
    if source.is_symlink() or source.resolve() != source:
        raise ValueError("Origem EN redirecionada")
    proof, _ = workspace(root, check(check_source=source.is_file()), line, digest)
    if source.is_file() and digest(source.read_bytes()) != proof["source_sha256"]:
        raise ValueError("A origem local mudou desde o build")
    inventory(root)
    actual = {}
    for name in MEMBERS:
        actual[name] = digest((root / "PTBR" / name).read_bytes())
    if actual["OFL-Russo-One.txt"] != OFL_SHA256:
        raise ValueError("Aviso SIL OFL ausente ou divergente")
    proof["outputs"] = actual
    if json.loads((root / "translation-work/build-manifest.json").read_bytes()) != proof:
        raise ValueError("A saída ou o manifesto de build está desatualizado")
    return proof


def build(root, source, command, check, line, digest):
    journal = Journal(root)
    with journal.locked():
        status = check()
        proof, rows = workspace(root, status, line, digest)
        inventory(root, allow_missing=True)
        native = GameData(source.read_bytes())
        references = string_references(native)
        edits = {}
        inventory_records = []
        for row in rows:
            if "inventory_key" in row or row.get("display_patch"):
                inventory_records.append(row)
                continue
            index = row["row"]
            if index in edits or not 0 <= index < len(native.strings):
                raise ValueError(f"Índice STRG duplicado ou inválido: {index}")
            if native.strings[index] != row["EN"] or references.get(index) != row["references"]:
                raise ValueError(f"Literal ou referência divergente: {row['id']}")
            edits[index] = row["PTBR"]

        ofl = root / "translation-work/vendor/russo-one/OFL.txt"
        notice = ofl.read_bytes()
        if digest(notice) != OFL_SHA256:
            raise ValueError("Licença SIL OFL com SHA-256 divergente")
        launcher = resolve_cli(command) if isinstance(command, str) else command
        rebuilt = rewrite_strings(source, edits, launcher, extend_font=True)
        contents = {
            "data.win": rewrite_chalk(root, rewrite_inventory(rebuilt, inventory_records, launcher),
                                      launcher, proof.get("chalk_assets", {})),
            "OFL-Russo-One.txt": notice,
        }
        confirmed, _ = workspace(root, check(), line, digest)
        if confirmed != proof:
            raise ValueError("Catálogo alterado durante o build")
        proof["outputs"] = {name: digest(raw) for name, raw in contents.items()}
        updated = {f"PTBR/{name}": raw for name, raw in contents.items()}
        updated["translation-work/build-manifest.json"] = line(proof).encode()
        journal.commit({name: (read(root / name), raw) for name, raw in updated.items()})
        return verified_output(root, check, line, digest)
