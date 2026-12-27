using System.Text.RegularExpressions;
using TGlasses.Platform.Adapters;

namespace TGlasses.Platform.Modules.Startup;

public sealed record VersionRequest(string? AppVersion);
public sealed record VersionResponse(string MinAppVersion, string LatestAppVersion, bool ForceUpdate);
public sealed record BootstrapRequest(string? AppVersion, string? BridgeVersion);
public sealed record BootstrapResponse(
    string[] EnabledAppIds, string[] AllowedCapabilities, string[] BoundDeviceIds);

public static partial class StartupPolicy
{
    // V0.1 examples use three-part native and bridge versions. No draft pre-release grammar.
    [GeneratedRegex(@"\A(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\z",
        RegexOptions.CultureInvariant)]
    private static partial Regex VersionSyntax();

    public static Version? Parse(string? value)
    {
        if (value is null || value.Length > 32 || !VersionSyntax().IsMatch(value)) return null;
        return Version.TryParse(value, out var version) ? version : null;
    }

    public static VersionResponse? CheckVersion(Version version, DevelopmentFixtureOptions fixture)
    {
        var minimum = Parse(fixture.MinAppVersion);
        var latest = Parse(fixture.LatestAppVersion);
        if (minimum is null || latest is null || latest < minimum) return null;
        return new(fixture.MinAppVersion, fixture.LatestAppVersion, version < minimum);
    }
}
