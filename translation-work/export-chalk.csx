using UndertaleModLib.Util;
EnsureDataLoaded();
var dir = Environment.GetEnvironmentVariable("WHITTLEWOOD_CHALK_EXPORT");
using (var worker = new TextureWorker())
{
    foreach (var sprite in Data.Sprites)
    {
        if (!sprite.Name.Content.StartsWith("spr_tutorialChalk")) continue;
        for (int index = 0; index < sprite.Textures.Count; index++)
            worker.ExportAsPNG(sprite.Textures[index].Texture, Path.Combine(dir, sprite.Name.Content + "_" + index + ".png"));
        Console.WriteLine(sprite.Name.Content + " " + sprite.Width + "x" + sprite.Height + " " + sprite.Textures.Count);
    }
}
