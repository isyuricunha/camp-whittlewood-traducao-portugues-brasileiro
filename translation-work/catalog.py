"""Identify localized literals using native references and corroborating GML."""
from collections import defaultdict
from hashlib import sha256
import json
import re

from bytecode import string_references
from gamemaker import u32


LITERAL = re.compile(r'"(?:\\.|[^"\\])*"')
ASSIGN = re.compile(r"^(?:var\s+)?(?:\w+\.)*(\w+)(?:\[.+?\])?\s*=(?!=)")
TECHNICAL_FIELDS = {
    "section", "stage", "tag", "state", "material", "sceneStage", "nextSection",
    "sectionArray", "iniString", "key", "archeryState", "mossLocal", "windowLayer",
}
TECHNICAL_CALLS = re.compile(
    r'\b(?:ds_map_set|ds_map_find_value|ds_map_exists|ds_list_find_index|instance_create_layer|'
    r'layer_get_id|layer_exists|layer_set_visible|steam_[gs]et_achievement|show_debug_message|'
    r'scr_atOrPastSection|shader_get_uniform|texture_prefetch|'
    r'ini_write_\w+|ini_read_real|ini_open)\('
)
DIALOGUE_FIELDS = {
    "dialogue", "prePickupDialogue", "postPickupDialogue", "normalDialogue",
    "placeDialogue", "defaultDialogue", "bookDialogue", "lightDialogue",
}
MENU_FIELDS = {"main", "options", "keyboard", "controller", "save", "resolutions"}
LABEL_CODE = re.compile(
    r"^gml_Object_obj_(?:(?:annabel|billy|buggs|caber|clipper|dale|dream3Sign|greene|hailey|"
    r"ivy|mrwhittlewood|msstar|npc|pierce|poole|tiffany)_Create_0|(?:tutorialBus|parents)_Step_0)$"
)
MENU_CODE = re.compile(r"^gml_Object_obj_(?:mainMenu|pauseMenu)_")


def digest(raw):
    return sha256(raw).hexdigest()


def category(line, code):
    """Recognize observed presentation assignments and known drawing calls."""
    shape = LITERAL.sub('""', line).strip()
    if shape.startswith(("draw_text(", "draw_text_ext(")):
        return "interface"
    if code == "gml_GlobalScript_scr_keyString" and shape.startswith('return ""'):
        return "interface"
    if shape.startswith("scr_tugowarDialogue("):
        return "diálogo"
    if re.match(r'^case "":$', shape):
        return "interno"
    if shape.startswith(('if (', 'else if (', 'switch (')) and (
        TECHNICAL_CALLS.search(shape) or re.search(r'(?:==|!=) ""', shape)
    ):
        return "interno"
    match = ASSIGN.match(shape)
    if not match:
        if TECHNICAL_CALLS.match(shape) or shape.startswith((
            'ds_list_add(global.items,', 'ds_list_add(handledItems,',
            'ds_list_add(interact.handledItems,', 'ds_list_add(playerItems,',
            'array_set(ds_map_find_value(global.progress,',
        )):
            return "interno"
        return None
    field = match[1]
    if field == "UIText" and code == "gml_Object_obj_doorInteraction_Create_0":
        return "interface"
    # This state marker also shares a STRG entry with the VM variable name.
    # The visible save label is built separately from displayString and timeString.
    if code == "gml_Object_obj_save_Step_0" and re.fullmatch(r'slot1Time\s*=\s*"saved"\s*;', line.strip()):
        return "interno"
    if field in {"endLabel", "endnum"} and code == "gml_Object_obj_escapeScene_Draw_73":
        return "interface"
    if field == "option" or (field == "displayString" and code == "gml_Object_obj_save_Step_0"):
        return "interface"
    if field == "buttonString" and code == "gml_Object_obj_camera_Draw_0":
        return "interface"
    if field == "name" and LABEL_CODE.match(code):
        return "personagem"
    if field in DIALOGUE_FIELDS:
        return "diálogo"
    if field in MENU_FIELDS and MENU_CODE.match(code):
        return "interface"
    if field == "name" and re.match(r"^gml_RoomCC_rm_(?:cabins|hike|lakeshore|mill|outerLodge|range|trail)_", code):
        return "interno"
    if field in TECHNICAL_FIELDS or TECHNICAL_CALLS.search(shape) or 'section == ""' in shape:
        return "interno"
    return None


DIALOGUE_ARRAY = re.compile(r"^((?:\w+\.)*)dialogue\s*=\s*\[.*\]\s*;$")
SPEAKER_ARRAY = re.compile(r"^((?:\w+\.)*)speaker\s*=\s*\[([-0-9, ]+)\]\s*;$")


def speaker_evidence(code, lines, at, count, objects):
    current = DIALOGUE_ARRAY.match(lines[at].strip())
    if not current or at + 1 == len(lines):
        return [None] * count
    following = SPEAKER_ARRAY.match(lines[at + 1].strip())
    if not following or following[1] != current[1]:
        return [None] * count
    selectors = [int(value) for value in following[2].split(",")]
    if len(selectors) != count:
        return [None] * count
    return [
        {"object": objects[selector], "selector": selector,
         "evidence": {"code": code, "line": at + 2}, "gender": "unknown"}
        if 0 <= selector < len(objects) else None
        for selector in selectors
    ]


def gml_evidence(directory, codes, objects):
    evidence = defaultdict(list)
    for code in sorted(codes):
        if not re.fullmatch(r"[A-Za-z0-9_]+", code):
            raise ValueError(f"Nome de código inválido: {code!r}")
        path = directory / f"{code}.gml"
        if not path.is_file():
            continue
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        for at, line in enumerate(lines):
            if line.lstrip().startswith("//"):
                continue
            label = category(line, code)
            literals = list(LITERAL.finditer(line))
            speakers = speaker_evidence(code, lines, at, len(literals), objects)
            for literal, speaker in zip(literals, speakers):
                try:
                    value = json.loads(literal[0])
                except ValueError:
                    continue
                role = label
                if role is None and "ini_read_string(" in line and len(literals) in (2, 3) and literal.start() != literals[-1].start():
                    role = "interno"
                if role is None and value in ("camp flag", "s'mores") and "string_pos(" in line and "playerItems" in line:
                    role = "interno"
                if value == "default" and code == "gml_Object_obj_interactable_Create_0":
                    role = "interno"
                if value in ("Charcoal", "Lantern") and code in (
                    "gml_Object_obj_lakeshoreFire_Step_0", "gml_Object_obj_lanternPickup_Create_0"
                ) and re.match(r"^(?:interact\.)?name\s*=", line.strip()):
                    role = "interno"
                if value == "empty" and ("ini_read_string(" in line or '== "empty"' in line):
                    role = "interno"
                if value in ("!", "?", ",", "> ", ")"):
                    role = "interno"
                if value == ".png" and "var fName" in line and "current_year" in line:
                    role = "interno"
                context = {"code": code, "line": at + 1, "category": role}
                if speaker:
                    context["speaker"] = speaker
                evidence[code, value].append(context)
    return evidence


def profile_catalog(game, directory):
    references = string_references(game)
    codes = {use["code"] for uses in references.values() for use in uses}
    objects = ()
    if b"OBJT" in game.chunks:
        strings = dict(zip(game.pointers(b"STRG"), game.strings))
        objects = tuple(strings.get(u32(game.data, at) - 4) for at in game.pointers(b"OBJT"))
    evidence = gml_evidence(directory, codes, objects)
    occurrences = defaultdict(list)
    for index, uses in references.items():
        for use in uses:
            occurrences[use["code"], game.strings[index]].append(index)
    rows = []
    review = []
    seen = set()
    for index, uses in sorted(references.items()):
        text = game.strings[index]
        if not text.strip():
            continue
        contexts = []
        for code in sorted({use["code"] for use in uses}):
            matches = evidence[code, text]
            indices = occurrences[code, text]
            if len(matches) != len(indices) or any(i != index for i in indices):
                matches = []
            contexts.extend(matches)
        categories = {context["category"] for context in contexts}
        all_accounted = len(contexts) == len(uses) and None not in categories
        if not all_accounted or "interno" in categories:
            review.append({
                "index": index, "EN": text, "references": uses,
                "presentation_uses": sum(context["category"] not in (None, "interno") for context in contexts),
                "scope": "technical" if all_accounted and categories == {"interno"} else "unresolved",
                "context": contexts,
            })
            continue
        locator = sorted((use["code"], use["literal"]) for use in uses)
        entry_id = "data.win#vm:" + digest(json.dumps(locator, separators=(",", ":")).encode())[:24]
        if entry_id in seen:
            raise ValueError(f"Localizador duplicado: {entry_id}")
        seen.add(entry_id)
        rows.append({
            "id": entry_id, "source_file": "data.win", "row": index,
            "EN": text, "PTBR": "", "category": next(iter(categories)) if len(categories) == 1 else "texto",
            "references": uses, "context": contexts,
        })
    return rows, review


def review_counts(review):
    return {
        "entries": sum(row.get("scope") != "technical" for row in review),
        "technical": sum(row.get("scope") == "technical" for row in review),
    }
