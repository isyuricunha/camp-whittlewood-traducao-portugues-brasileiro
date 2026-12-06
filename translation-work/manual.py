"""Validate and apply manual PT-BR updates against an accepted catalog."""
import json
import re
import unicodedata

from font import PT_GLYPHS
from journal import Journal


VISIBLE = set(map(chr, range(32, 127))) | set(PT_GLYPHS) | {"\n", "\r", "\u25af"}
NEWLINES = re.compile(r"\r\n|\r|\n")


def validate_text(original, value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("PTBR precisa ser um texto não vazio")
    if unicodedata.normalize("NFC", value) != value:
        raise ValueError("Use composição Unicode NFC em PTBR")
    missing = set(value) - VISIBLE
    if missing:
        raise ValueError(f"Glifos indisponíveis: {sorted(missing)!r}")
    if NEWLINES.findall(original) != NEWLINES.findall(value):
        raise ValueError("Quebras de linha estruturais diferentes da fonte")
    if len(original) != len(original.strip()) and (
        original[:len(original) - len(original.lstrip())] != value[:len(original) - len(original.lstrip())]
        or original[len(original.rstrip()):] != value[len(value.rstrip()):]
    ):
        raise ValueError("Espaços estruturais nas extremidades diferentes da fonte")


def apply(root, translations, payload, verify, canonical_line, digest, overwrite=False):
    journal = Journal(root)
    with journal.locked():
        journal.guard()
        verify()
        manifest = json.loads((translations / "manifest.json").read_bytes())
        generation = digest(canonical_line(manifest).encode())
        if payload["generation"] != generation:
            raise ValueError("Geração de origem divergente")
        updates = {}
        for edit in payload["entries"]:
            if set(edit) != {"id", "PTBR"} or not isinstance(edit["id"], str) or edit["id"] in updates:
                raise ValueError("Payload contém entrada inválida ou duplicada")
            updates[edit["id"]] = edit["PTBR"]
        if not updates:
            raise ValueError("Payload vazio")

        changes = {}
        applied = []
        rejected = {}
        for batch in manifest["batches"]:
            if not updates:
                break
            path = translations / batch["file"]
            before = path.read_bytes()
            rows = [json.loads(line) for line in before.decode("utf-8").splitlines()]
            changed = False
            for row in rows:
                identifier = row["id"]
                if identifier not in updates:
                    continue
                value = updates.pop(identifier)
                if value == row["PTBR"] and value:
                    applied.append(identifier)
                    continue
                try:
                    validate_text(row["EN"], value)
                    if row.get("inventory_prefix") and not value.endswith("("):
                        raise ValueError("Preserve o parêntese que precede a quantidade")
                    if row["PTBR"] and not overwrite:
                        raise ValueError("PTBR existente. Use --overwrite para substituição explícita")
                except ValueError as error:
                    rejected[identifier] = str(error)
                    continue
                row["PTBR"] = value
                changed = True
                applied.append(identifier)
            if changed:
                changes[path.relative_to(root).as_posix()] = (
                    before, "".join(map(canonical_line, rows)).encode("utf-8")
                )
        rejected.update({key: "Identificador desconhecido" for key in updates})
        count = journal.commit(changes)
    return {"applied": applied, "rejected": rejected, "batches_changed": count}
