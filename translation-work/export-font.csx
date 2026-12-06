using System.Linq;
using System.Text.Json;
using UndertaleModLib.Util;

EnsureDataLoaded();
var font = Data.Fonts.Single(f => f.Name.Content == "fnt_dialogue");
var dir = Environment.GetEnvironmentVariable("WHITTLEWOOD_FONT_STAGE");
using (var worker = new TextureWorker())
    worker.ExportAsPNG(font.Texture, Path.Combine(dir, "original.png"));
var glyphs = font.Glyphs.Select(g => new { g.Character, g.Shift });
File.WriteAllText(Path.Combine(dir, "original.json"), JsonSerializer.Serialize(glyphs));
