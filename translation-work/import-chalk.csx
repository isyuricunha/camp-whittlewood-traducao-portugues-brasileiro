using System.Linq;
using UndertaleModLib.Util;
using ImageMagick;
EnsureDataLoaded();
var dir = Environment.GetEnvironmentVariable("WHITTLEWOOD_CHALK_ASSETS");
var names = new[] {"Bag","Misc","Move","Skip","Talk"};
foreach (var name in names) {
    var sprite = Data.Sprites.Single(s => s.Name.Content == "spr_tutorialChalk" + name);
    if (sprite.Textures.Count != 2) throw new Exception("Unexpected frame count: " + name);
    for (int i = 0; i < 2; i++) {
        var item = sprite.Textures[i].Texture;
        var path = Path.Combine(dir, sprite.Name.Content + "_" + i + ".png");
        using MagickImage image = TextureWorker.ReadBGRAImageFromFile(path);
        Console.WriteLine(sprite.Name.Content + "_" + i + " target " + item.TargetWidth + "x" + item.TargetHeight + " source " + item.SourceWidth + "x" + item.SourceHeight);
        if (image.Width != item.TargetWidth || image.Height != item.TargetHeight || item.SourceWidth != item.TargetWidth || item.SourceHeight != item.TargetHeight)
            throw new Exception("Unexpected dimensions: " + path);
        if (Data.Sprites.Sum(s => s.Textures.Count(t => t.Texture == item)) != 1)
            throw new Exception("Shared sprite texture item: " + path);
        item.ReplaceTexture(image);
    }
}