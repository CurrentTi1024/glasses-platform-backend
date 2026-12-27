using System.Text;
using System.Text.Json;
using TGlasses.Platform.Modules.Apps;

namespace TGlasses.Platform.Modules.Admin;

// Strict, case-sensitive v0.1 payloads. Unexpected, duplicate, and null properties
// are rejected; all valid shapes have one common error boundary.
public sealed class AdminRequest(JsonElement body, params string[] allowed)
{
    private readonly Dictionary<string, JsonElement> _values = Read(body, allowed);
    private static Dictionary<string, JsonElement> Read(JsonElement body, string[] allowed)
    {
        if (body.ValueKind != JsonValueKind.Object) throw new AdminFault(400, 31000, "Invalid request parameters.");
        Dictionary<string, JsonElement> result = new(StringComparer.Ordinal);
        try
        {
            foreach (var property in body.EnumerateObject())
                if (!allowed.Contains(property.Name, StringComparer.Ordinal) || !result.TryAdd(property.Name, property.Value))
                    throw Invalid();
        }
        catch (InvalidOperationException) { throw Invalid(); }
        return result;
    }

    public string? Text(string name, int max, bool optional = false)
    {
        if (!_values.TryGetValue(name, out var value))
            return optional ? null : throw Invalid();
        if (value.ValueKind != JsonValueKind.String) throw Invalid();
        var text = ReadText(value);
        if (text.EnumerateRunes().Count() > max) throw Invalid();
        return text;
    }
    public string AppId()
    {
        var value = Text("appId", 64)!;
        return AppPolicy.AppIdSyntax().IsMatch(value) ? value : throw Invalid();
    }
    public string Name()
    {
        var value = Text("appName", 100)!.Trim();
        return value.Length > 0 ? value : throw Invalid();
    }
    public string? Url(string key, bool optional = false)
    {
        var value = Text(key, 2048, optional);
        if (value is null && optional) return null;
        return AppPolicy.TrySafeUrl(value, out var uri) ? uri.AbsoluteUri : throw Invalid();
    }
    public string BridgeVersion()
    {
        var value = Text("minBridgeVersion", 29)!;
        return AppPolicy.BridgeVersionSyntax().IsMatch(value) ? value : throw Invalid();
    }
    public string[] Capabilities()
    {
        if (!_values.TryGetValue("requiredCapabilities", out var value) ||
            value.ValueKind != JsonValueKind.Array || value.GetArrayLength() > 32)
            throw Invalid();
        HashSet<string> caps = new(StringComparer.Ordinal);
        foreach (var item in value.EnumerateArray())
            if (item.ValueKind != JsonValueKind.String ||
                !AppPolicy.CapabilitySyntax().IsMatch(ReadText(item)) ||
                !caps.Add(ReadText(item))) throw Invalid();
        return caps.Order(StringComparer.Ordinal).ToArray();
    }
    public string? Status(bool optional = false)
    {
        var value = Text("status", 16, optional);
        if (value is null && optional) return null;
        return value is "DRAFT" or "PUBLISHED" ? value : throw Invalid();
    }
    public long Integer(string name, long max, int? fallback = null)
    {
        if (!_values.TryGetValue(name, out var value))
            return fallback ?? throw Invalid();
        if (value.ValueKind != JsonValueKind.Number ||
            !value.TryGetDecimal(out var number) || number != decimal.Truncate(number) ||
            number < 1 || number > max) throw Invalid();
        return (long)number;
    }
    private static string ReadText(JsonElement value)
    {
        try { return value.GetString() ?? throw Invalid(); }
        catch (InvalidOperationException) { throw Invalid(); }
    }
    private static AdminFault Invalid() => new(400, 31000, "Invalid request parameters.");
}

public sealed class AdminFault(int status, int code, string message) : Exception(message)
{
    public int Status { get; } = status;
    public int Code { get; } = code;
}
