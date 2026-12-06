using System.Linq;
using System.Text.Json;
using UndertaleModLib.Util;

EnsureDataLoaded();
var font = Data.Fonts.Single(f => f.Name.Content == "fnt_dialogue");
var dir = Environment.GetEnvironmentVariable("WHITTLEWOOD_FONT_STAGE");
var atlas = GMImage.FromPng(File.ReadAllBytes(Path.Combine(dir, "font.png")));
var group = Data.TextureGroupInfo.Single(t => t.Fonts.Any(f => f.Resource == font));
var texture = new UndertaleEmbeddedTexture { Name = new UndertaleString("PTBR Font Texture") };
texture.TextureData.Image = atlas;
Data.EmbeddedTextures.Add(texture);
group.TexturePages.Add(new UndertaleResourceById<UndertaleEmbeddedTexture, UndertaleChunkTXTR> { Resource = texture });

var item = new UndertaleTexturePageItem {
    Name = new UndertaleString("PTBR Font Page"), TexturePage = texture,
    SourceWidth = 256, SourceHeight = 160, TargetWidth = 256, TargetHeight = 160,
    BoundingWidth = 256, BoundingHeight = 160,
};
Data.TexturePageItems.Add(item);
font.Texture = item;
var rows = JsonDocument.Parse(File.ReadAllText(Path.Combine(dir, "glyphs.json")));
var glyphs = font.Glyphs.ToList();
foreach (var row in rows.RootElement.EnumerateArray()) {
    glyphs.Add(new UndertaleFont.Glyph {
        Character = row.GetProperty("Character").GetUInt16(),
        SourceX = row.GetProperty("SourceX").GetUInt16(),
        SourceY = row.GetProperty("SourceY").GetUInt16(),
        SourceWidth = row.GetProperty("SourceWidth").GetUInt16(),
        SourceHeight = row.GetProperty("SourceHeight").GetUInt16(),
        Shift = row.GetProperty("Shift").GetInt16(),
        Offset = row.GetProperty("Offset").GetInt16(),
    });
}
font.Glyphs.Clear();
foreach (var glyph in glyphs.OrderBy(g => g.Character))
    font.Glyphs.Add(glyph);
