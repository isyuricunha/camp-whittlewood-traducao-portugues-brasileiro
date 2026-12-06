"""Apply and verify the localized tutorial textures without repacking the atlas."""
import hashlib
import os
from pathlib import Path
import tempfile

from gamemaker import GameData
from native import run_cli

NAMES = tuple(f"spr_tutorialChalk{name}_{frame}.png"
              for name in ("Bag", "Misc", "Move", "Skip", "Talk") for frame in range(2))
SOURCE_SHA256 = "d726f985d8bb0b0bc24f754134935078ca1ce452fc04fa3d5ab570737fd52602"


def assets(root, source_hash):
    folder = root / "translation-work/assets/tutorial-chalk"
    if not folder.exists():
        return {}
    if folder.is_symlink() or folder.resolve() != folder or source_hash != SOURCE_SHA256:
        raise ValueError("Tutorial chalk assets require the verified source revision")
    if {p.name for p in folder.iterdir()} != set(NAMES):
        raise ValueError("Unexpected or missing tutorial chalk assets")
    result = {}
    for name in NAMES:
        path = folder / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Invalid chalk asset: {name}")
        result[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def rewrite_chalk(root, raw, command, hashes):
    if not hashes:
        return raw
    from PIL import Image
    with tempfile.TemporaryDirectory(prefix="whittlewood-chalk-") as tmp:
        area = Path(tmp)
        source, output = area / "original.win", area / "rebuilt.win"
        source.write_bytes(raw)
        patch, export = area / "assets", area / "export"
        patch.mkdir()
        export.mkdir()
        for name, expected in hashes.items():
            data = (root / "translation-work/assets/tutorial-chalk" / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f"Chalk asset changed: {name}")
            (patch / name).write_bytes(data)
        run_cli(command, source, ["import-chalk.csx"],
                dict(os.environ, WHITTLEWOOD_CHALK_ASSETS=str(patch)), output)
        run_cli(command, output, ["export-chalk.csx"],
                dict(os.environ, WHITTLEWOOD_CHALK_EXPORT=str(export)))
        if {p.name for p in export.glob("*.png")} != set(hashes):
            raise ValueError("Re-exported chalk frame inventory mismatch")
        for name in hashes:
            with Image.open(patch / name) as a, Image.open(export / name) as b:
                if a.size != b.size or a.convert("RGBA").tobytes() != b.convert("RGBA").tobytes():
                    raise ValueError(f"Chalk pixel verification failed: {name}")
        result = output.read_bytes()
    old, new = GameData(raw), GameData(result)
    if tuple(old.chunks) != tuple(new.chunks):
        raise ValueError("Chalk patch changed container structure")
    for tag, chunk in old.chunks.items():
        other = new.chunks[tag]
        if tag != b"TXTR" and raw[chunk.start:chunk.end] != result[other.start:other.end]:
            raise ValueError(f"Chalk patch changed unrelated chunk: {tag!r}")
    return result
