"""Build a Portuguese glyph extension without repainting the original glyphs."""
from hashlib import sha256
from pathlib import Path
import json
import unicodedata

RUSSO = Path(__file__).with_name("vendor") / "russo-one" / "RussoOne-Regular.ttf"
RUSSO_SHA256 = "bc0abcc660bd8b7ad3000ecb2898a27c58a29a50f7ec81652fa12e75148d09df"
PT_GLYPHS = "ÁÀÂÃÉÊÍÓÔÕÚÜÇáàâãéêíóôõúüç"


def extend_atlas(original_png, metrics, destination):
    """Keep original pixels/metrics and append rasterized Latin glyphs."""
    from PIL import Image, ImageDraw, ImageFont

    if sha256(RUSSO.read_bytes()).hexdigest() != RUSSO_SHA256:
        raise ValueError("SHA-256 divergente para Russo One")
    original = Image.open(original_png).convert("RGBA")
    with Path(metrics).open(encoding="utf-8-sig") as stream:
        existing = {chr(row["Character"]): row for row in json.load(stream)}
    if original.size != (256, 128) or len(existing) != 96:
        raise ValueError("Atlas base diferente do perfil validado")
    if set(PT_GLYPHS) & existing.keys():
        raise ValueError("Glifos PT-BR já presentes no atlas original")

    atlas = Image.new("RGBA", (256, 160), (255, 255, 255, 0))
    atlas.paste(original)
    font = ImageFont.truetype(str(RUSSO), 12)
    added = []
    for index, char in enumerate(PT_GLYPHS):
        base = unicodedata.normalize("NFD", char)[0]
        metric = existing[base]
        left, top, right, bottom = font.getbbox(char, anchor="ls")
        if top < -14 or bottom > 4 or right - left > 13:
            raise ValueError(f"Glifo excede a célula da fonte: {char}")
        x = 2 + (index % 16) * 16
        y = 128 + (index // 16) * 16
        alpha = Image.new("L", (right - left, 14))
        mask = Image.new("L", (right - left, bottom - top))
        ImageDraw.Draw(mask).text((-left, -top), char, font=font, anchor="ls", fill=255)
        if top < -10:
            mask = mask.resize((mask.width, bottom + 10), Image.Resampling.LANCZOS)
            top = -10
        alpha.paste(mask, (0, 10 + top))
        pixels = Image.new("RGBA", alpha.size, (255, 255, 255, 0))
        pixels.putalpha(alpha)
        atlas.paste(pixels, (x, y))
        added.append({
            "Character": ord(char), "SourceX": x, "SourceY": y,
            "SourceWidth": pixels.width, "SourceHeight": pixels.height,
            "Shift": metric["Shift"], "Offset": left,
        })
    destination.mkdir()
    atlas.save(destination / "font.png")
    (destination / "glyphs.json").write_text(json.dumps(added), encoding="utf-8")
    return added
