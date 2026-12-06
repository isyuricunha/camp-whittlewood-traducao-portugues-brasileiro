using System.Text.Json;

EnsureDataLoaded();
var input = Environment.GetEnvironmentVariable("WHITTLEWOOD_STRING_EDITS");
if (String.IsNullOrEmpty(input))
    throw new ScriptException("Missing WHITTLEWOOD_STRING_EDITS.");

var edits = JsonDocument.Parse(File.ReadAllText(input));
var seen = new HashSet<int>();
foreach (var edit in edits.RootElement.EnumerateArray())
{
    int index = edit.GetProperty("index").GetInt32();
    if (index < 0 || index >= Data.Strings.Count || !seen.Add(index))
        throw new ScriptException($"Invalid or duplicate string index: {index}");

    string original = edit.GetProperty("original").GetString();
    string replacement = edit.GetProperty("replacement").GetString();
    if (original == null || replacement == null || Data.Strings[index].Content != original)
        throw new ScriptException($"Original string mismatch: {index}");

    Data.Strings[index].Content = replacement;
}
