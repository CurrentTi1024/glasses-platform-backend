using Microsoft.AspNetCore.WebUtilities;
using System.Text.RegularExpressions;
using TGlasses.Platform.Adapters;
using TGlasses.Platform.Modules.Startup;

namespace TGlasses.Platform.Modules.Apps;

public static partial class AppPolicy
{
    [GeneratedRegex(@"\A[a-z][a-z0-9-]{0,63}\z", RegexOptions.CultureInvariant)]
    public static partial Regex AppIdSyntax();
    [GeneratedRegex(@"\A[a-z][a-z0-9.-]{0,63}\z", RegexOptions.CultureInvariant)]
    public static partial Regex CapabilitySyntax();
    [GeneratedRegex(@"\A(0|[1-9][0-9]{0,8})[.](0|[1-9][0-9]{0,8})[.](0|[1-9][0-9]{0,8})\z", RegexOptions.CultureInvariant)]
    public static partial Regex BridgeVersionSyntax();

    // Only synthetic approved pilot audiences; a real audience adapter must replace this
    // with the actual current authenticated employee and policy source.
    public static bool HasApprovedAudience(string appId, DevelopmentFixtureOptions fixture) =>
        fixture.AppGranted && fixture.ApprovedAudienceAppIds.Contains(appId, StringComparer.Ordinal);
    public static bool SupportedCapabilities(string[] caps, DevelopmentFixtureOptions fixture) =>
        caps.All(cap => fixture.CapabilityOptions.Any(option => option.Value == cap));
    public static bool ApprovedUrls(AppRecord row, DevelopmentFixtureOptions fixture) =>
        Approved(row.EntryUrl, fixture.ApprovedOrigin) && Approved(row.IconUrl, fixture.ApprovedOrigin);
    public static bool AllowedByPolicy(AppRecord row, DevelopmentFixtureOptions fixture) =>
        row.Status == "PUBLISHED" && HasApprovedAudience(row.AppId, fixture) &&
        ApprovedUrls(row, fixture) && SupportedCapabilities(row.RequiredCapabilities, fixture);
    public static bool Visible(AppRecord row, DevelopmentFixtureOptions fixture) =>
        AllowedByPolicy(row, fixture) && row.RequiredCapabilities.All(
            cap => fixture.AllowedCapabilities.Contains(cap, StringComparer.Ordinal));

    public static bool LaunchCompatible(LaunchRequest request, AppRecord row, DevelopmentFixtureOptions fixture)
    {
        var appVersion = StartupPolicy.Parse(request.AppVersion);
        var bridgeVersion = StartupPolicy.Parse(request.BridgeVersion);
        var minimumBridge = StartupPolicy.Parse(row.MinBridgeVersion);
        return appVersion is not null && bridgeVersion is not null && minimumBridge is not null &&
            StartupPolicy.CheckVersion(appVersion, fixture) is { ForceUpdate: false } &&
            bridgeVersion >= minimumBridge && row.RequiredCapabilities.All(
                cap => fixture.AllowedCapabilities.Contains(cap, StringComparer.Ordinal));
    }

    public static bool Approved(string url, string origin)
    {
        if (!TrySafeUrl(url, out var entry) || !TrySafeUrl(origin, out var allowed)) return false;
        return allowed.AbsolutePath == "/" && allowed.Query.Length == 0 && allowed.Fragment.Length == 0 &&
            entry.IdnHost.Equals(allowed.IdnHost, StringComparison.OrdinalIgnoreCase) && entry.Port == allowed.Port;
    }

    public static bool TrySafeUrl(string? value, out Uri uri)
    {
        uri = null!;
        if (value is null || value.Length is < 1 or > 2048 || !value.StartsWith("https://", StringComparison.Ordinal) ||
            value.Any(char.IsWhiteSpace) || value.Any(char.IsControl) || value.Contains('\\') ||
            !Uri.TryCreate(value, UriKind.Absolute, out var parsed) || !parsed.IsWellFormedOriginalString() ||
            parsed.Scheme != Uri.UriSchemeHttps || parsed.HostNameType == UriHostNameType.Unknown ||
            string.IsNullOrWhiteSpace(parsed.Host) || parsed.UserInfo.Length != 0)
            return false;
        // Canonical percent encoding can expand a Unicode path beyond the DTO limit.
        if (parsed.AbsoluteUri.Length > 2048 || SensitivePart(parsed.Query.TrimStart('?'))) return false;
        var fragment = parsed.Fragment.TrimStart('#');
        // Inspect both direct fragment parameters and an optional SPA-route query.
        // Never split the actual URL query on an interior '?' in the value.
        var routeQuery = fragment.IndexOf('?');
        if (SensitivePart(fragment) ||
            (routeQuery >= 0 && SensitivePart(fragment[(routeQuery + 1)..]))) return false;
        uri = parsed;
        return true;
    }

    private static bool SensitivePart(string part)
    {
        if (part.Length == 0) return false;
        return QueryHelpers.ParseQuery(part).Keys.Any(key =>
        {
            var normalized = string.Concat(key.Where(char.IsLetterOrDigit)).ToLowerInvariant();
            return normalized.Contains("token") || normalized.Contains("secret") ||
                normalized.Contains("password") || normalized.Contains("credential") ||
                normalized.Contains("apikey") || normalized.Contains("ticket") ||
                normalized is "code" or "authcode" or "authorization" or "auth" or "session" or "signature" or "jwt";
        });
    }
}
