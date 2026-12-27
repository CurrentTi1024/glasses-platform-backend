namespace TGlasses.Platform.Adapters;

// Synthetic local fixture; never use this class as an enterprise user database.
public sealed class DevelopmentFixtureOptions
{
    public bool Enabled { get; init; }
    public bool AdminEnabled { get; init; }
    public string AdminAccess { get; init; } = "WRITE";
    public string[] AdminManageAppIds { get; init; } = [];
    public string RegistryPath { get; init; } = "data/dev-app-registry.sqlite";
    public bool SeedKnowledge { get; init; } = true;
    public string DefaultIconUrl { get; init; } = "https://apps.example.com/icons/default.svg";
    public string[] ApprovedAudienceAppIds { get; init; } = [];
    public string[] JoinedAppIds { get; init; } = [];
    public CapabilityOption[] CapabilityOptions { get; init; } = [];
    public string AuthCode { get; init; } = "";
    public string CodeVerifier { get; init; } = "";
    public string RedirectUri { get; init; } = "";
    public int TokenExpiresIn { get; init; } = 3600;
    public string MinAppVersion { get; init; } = "1.0.0";
    public string LatestAppVersion { get; init; } = "1.1.0";
    public string AppId { get; init; } = "";
    public string AppName { get; init; } = "";
    public bool AppEnabled { get; init; }
    public bool AppGranted { get; init; }
    public string EntryUrl { get; init; } = "";
    public string IconUrl { get; init; } = "";
    public string ApprovedOrigin { get; init; } = "";
    public string MinBridgeVersion { get; init; } = "1.0.0";
    public string[] RequiredCapabilities { get; init; } = [];
    public string[] AllowedCapabilities { get; init; } = [];
    public string[] BoundDeviceIds { get; init; } = [];
}

public sealed record CapabilityOption(string Value, string Label);
