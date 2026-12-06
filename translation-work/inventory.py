"""Localize labels at the inventory drawing boundary."""
from difflib import unified_diff
import json
from pathlib import Path
import re
import subprocess
import tempfile

from bytecode import string_references
from gamemaker import GameData
from native import run_cli
import os


CODE = "gml_Object_obj_camera_Draw_0"
ANCHOR = "                    optionString = ds_list_find_value(playerItems, i);"
ICON_SWITCH = "                    switch (string_lower(ds_list_find_value(playerItems, i)))"
PREFIXES = ("Camp Flag (", "S'mores (")
SLOT_CODES = {"gml_Object_obj_mainMenu_Create_0": "save", "gml_Object_obj_save_Create_0": "option"}
SLOT_ID = "data.win#save:empty"
PORTRAIT = "UIPortraitName"
FALLBACK_CODE = "gml_Object_obj_interactable_Create_0"
FALLBACK_ID = "data.win#interaction:default"



def inventory_rows(game, directory):
    path = directory / f"{CODE}.gml"
    if not path.is_file():
        return []
    source = path.read_text(encoding="utf-8-sig")
    if source.count(ANCHOR) != 1 or source.count(ICON_SWITCH) != 1:
        return []
    segment = source.split(ICON_SWITCH, 1)[1].split("if (string_pos(", 1)[0]
    keys = re.findall(r'case "([^"\\]+)":\s*itemImage = [0-9]+;', segment)
    if not keys or len(keys) != len(set(keys)):
        raise ValueError("Chaves de inventário ausentes ou repetidas")
    originals = set(game.strings)
    rows = []
    for key in keys:
        labels = sorted(value for value in originals if value.lower() == key and value != key)
        label = labels[0] if len(labels) == 1 else key.title() if key.title() in labels else key
        rows.append(make_row(key, label, False))
    for label in PREFIXES:
        if label not in originals:
            raise ValueError(f"Prefixo de quantidade não encontrado: {label}")
        rows.append(make_row(label.lower(), label, True))
    for identifier, english, fields in ((SLOT_ID, "empty", SLOT_CODES),
                                         (FALLBACK_ID, "default", (FALLBACK_CODE,))):
        if english not in originals or any(not (directory / f"{code}.gml").is_file() for code in fields):
            raise ValueError(f"Apresentação de {english} não localizada na desmontagem")
        rows.append({"id": identifier, "source_file": "data.win", "EN": english, "PTBR": "",
                     "category": "interface", "display_patch": True, "references": [],
                     "context": [{"code": code, "category": "interface"} for code in fields]})
    return rows


def make_row(key, english, prefix):
    return {
        "id": "data.win#inventory:" + key, "source_file": "data.win", "EN": english, "PTBR": "",
        "category": "inventário", "inventory_key": key, "inventory_prefix": prefix,
        "references": [], "context": [{"code": CODE, "category": "inventário"}],
    }


def inject(source, rows):
    if source.count(ANCHOR) != 1 or source.count(ICON_SWITCH) != 1:
        raise ValueError("Ponto de desenho do inventário não reconhecido")
    if not rows:
        return source
    lines = []
    for row in sorted(rows, key=lambda row: row["id"]):
        key, translated = (json.dumps(row[field], ensure_ascii=False) for field in ("inventory_key", "PTBR"))
        if row["inventory_prefix"]:
            if not row["PTBR"].endswith("("):
                raise ValueError(f"Preserve o parêntese que precede a quantidade: {row['id']}")
            condition = f"string_pos({key}, string_lower(optionString)) == 1"
            expression = f"{translated} + string_copy(optionString, {len(row['inventory_key']) + 1}, string_length(optionString))"
        else:
            condition = f"string_lower(optionString) == {key}"
            expression = translated
        lines.extend([f"                    {'else if' if lines else 'if'} ({condition})",
                      "                    {", f"                        optionString = {expression};",
                      "                    }"])
    source = source.replace(ANCHOR, ANCHOR + "\n" + "\n".join(lines))
    portrait_labels = {row["inventory_key"]: row["PTBR"] for row in rows
                       if row["inventory_key"] in ("charcoal", "lantern")}
    if portrait_labels:
        lines = source.splitlines(keepends=True)
        count = 0
        for index, line in enumerate(lines):
            if "draw_text(" not in line or not line.rstrip().endswith(", UIPortraitName);"):
                continue
            label = PORTRAIT
            for key, value in sorted(portrait_labels.items()):
                tail = label if label == PORTRAIT else f'({label})'
                label = f'(string_lower({PORTRAIT}) == {json.dumps(key)}) ? {json.dumps(value, ensure_ascii=False)} : {tail}'
            lines[index] = line.replace(", UIPortraitName);", f", {label});")
            count += 1
        if count != 2:
            raise ValueError("Pontos de desenho do rótulo de retrato não reconhecidos")
        source = "".join(lines)
    return source


def inject_slot_labels(source, field, translated):
    escaped = json.dumps(translated, ensure_ascii=False)
    for index in range(3):
        slot = f"slot{index + 1}Time"
        pattern = rf'(^\s*{field}\[{index}\] = "(?:\\.|[^"\\])*" \+) {slot};$'
        source, count = re.subn(pattern, lambda m: f'{m[1]} (({slot} == "empty") ? {escaped} : {slot});',
                                source, flags=re.MULTILINE)
        if count != 1:
            raise ValueError(f"Campo de save sem ponto de desenho verificado: {field}[{index}]")
    return source


def inject_fallback(source, translated):
    literal = json.dumps(translated, ensure_ascii=False)
    for field in ("dialogue", "option"):
        pattern = rf'^({field} = \[)"default"(\];)$'
        source, count = re.subn(pattern, lambda m: m[1] + literal + m[2], source, flags=re.MULTILINE)
        if count != 1:
            raise ValueError(f"Texto padrão de interação não reconhecido: {field}")
    return source


def decompile(command, source, area, codes):
    area.mkdir()
    code_args = [argument for code in codes for argument in ("-c", code)]
    result = subprocess.run([*command, "dump", str(source), "-o", str(area), *code_args],
                            capture_output=True, text=True, encoding="utf-8", errors="replace",
                            check=False, timeout=120)
    paths = {code: area / "CodeEntries" / f"{code}.gml" for code in codes}
    if result.returncode or not all(path.is_file() for path in paths.values()):
        raise ValueError(f"Falha ao desmontar a interface do inventário: {result.stderr}")
    return {code: path.read_text(encoding="utf-8-sig") for code, path in paths.items()}


def non_inventory_refs(game, codes):
    return {index: [use for use in uses if use["code"] not in codes]
            for index, uses in string_references(game).items()
            if any(use["code"] not in codes for use in uses)}


def rewrite_inventory(raw, rows, command):
    if not rows:
        return raw
    with tempfile.TemporaryDirectory(prefix="whittlewood-inventory-") as tmp:
        area = Path(tmp)
        original = area / "original.win"
        rebuilt = area / "rebuilt.win"
        original.write_bytes(raw)
        inventory = [row for row in rows if "inventory_key" in row]
        slots = next((row for row in rows if row["id"] == SLOT_ID), None)
        fallback = next((row for row in rows if row["id"] == FALLBACK_ID), None)
        codes = ([CODE] if inventory else []) + (list(SLOT_CODES) if slots else []) + ([FALLBACK_CODE] if fallback else [])
        before = decompile(command, original, area / "before", codes)
        expected = {}
        if inventory:
            expected[CODE] = inject(before[CODE], inventory)
        if slots:
            for code, field in SLOT_CODES.items():
                expected[code] = inject_slot_labels(before[code], field, slots["PTBR"])
        if fallback:
            expected[FALLBACK_CODE] = inject_fallback(before[FALLBACK_CODE], fallback["PTBR"])
        patch = area / "patch"
        patch.mkdir()
        for code, text in expected.items():
            (patch / f"{code}.gml").write_text(text, encoding="utf-8", newline="\n")
        run_cli(command, original, ["rewrite-inventory.csx"],
                dict(os.environ, WHITTLEWOOD_INVENTORY_GML=str(patch)), rebuilt)
        after = decompile(command, rebuilt, area / "after", codes)
        for code, text in expected.items():
            if after[code].strip() != text.strip():
                delta = "\n".join(list(unified_diff(text.splitlines(), after[code].splitlines(), n=1))[:24])
                raise ValueError(f"Código redesmontado diverge da alteração esperada em {code}\n{delta}")
        result = rebuilt.read_bytes()
    old, new = GameData(raw), GameData(result)
    if new.strings[:len(old.strings)] != old.strings or non_inventory_refs(old, codes) != non_inventory_refs(new, codes):
        raise ValueError("O patch do inventário alterou strings ou referências externas")
    if new.glyphs() != old.glyphs() or tuple(new.chunks) != tuple(old.chunks):
        raise ValueError("O patch do inventário alterou o formato ou a fonte")
    return result
