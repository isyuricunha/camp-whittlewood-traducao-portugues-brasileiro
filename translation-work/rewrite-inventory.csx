using UndertaleModLib.Compiler;

EnsureDataLoaded();
var directory = Environment.GetEnvironmentVariable("WHITTLEWOOD_INVENTORY_GML");
var compiler = new CodeImportGroup(Data) { AutoCreateAssets = false };
foreach (var file in Directory.GetFiles(directory, "*.gml"))
    compiler.QueueReplace(Path.GetFileNameWithoutExtension(file), File.ReadAllText(file));
compiler.Import();
