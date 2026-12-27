using System.Text.Json;
using TGlasses.Platform.Adapters;
using TGlasses.Platform.Modules.Apps;

namespace TGlasses.Platform.Modules.Admin;

public sealed record AdminContext(string UserId, string DisplayName, string[] Permissions,
    CapabilityOption[] CapabilityOptions, string DefaultIconUrl);
public sealed record AdminApp(string AppId, string AppName, string IconUrl, string EntryUrl,
    string MinBridgeVersion, string[] RequiredCapabilities, string Status, long Revision,
    bool HasApprovedAudience, string UpdatedAt);
public sealed record AdminList(AdminApp[] Items, int Total, int Page, int PageSize);

public static class AdminService
{
    private const long MaxRevision = 9_007_199_254_740_991L;

    public static AdminContext Context(JsonElement body, DevelopmentFixtureOptions fixture)
    {
        _ = new AdminRequest(body);
        if (!AppPolicy.Approved(fixture.DefaultIconUrl, fixture.ApprovedOrigin) ||
            fixture.CapabilityOptions.Any(c => !AppPolicy.CapabilitySyntax().IsMatch(c.Value) ||
                string.IsNullOrWhiteSpace(c.Label) || c.Label.Length > 100) ||
            fixture.CapabilityOptions.Select(c => c.Value).Distinct(StringComparer.Ordinal).Count() != fixture.CapabilityOptions.Length)
            throw new InvalidOperationException("Invalid local admin policy.");
        return new("test-admin", "測試管理員",
            fixture.AdminAccess == "WRITE" ? ["APP_READ", "APP_WRITE"] : ["APP_READ"],
            fixture.CapabilityOptions, fixture.DefaultIconUrl);
    }

    public static AdminList List(JsonElement body, AppRegistry registry, DevelopmentFixtureOptions fixture)
    {
        var request = new AdminRequest(body, "keyword", "status", "page", "pageSize");
        var keyword = request.Text("keyword", 100, optional: true)?.Trim() ?? "";
        var status = request.Status(optional: true);
        var page = (int)request.Integer("page", 1_000_000, 1);
        var pageSize = (int)request.Integer("pageSize", 100, 20);
        var all = registry.List().Where(row => Manageable(row.AppId, fixture) &&
            (status is null || row.Status == status) &&
            (row.AppId.Contains(keyword, StringComparison.OrdinalIgnoreCase) ||
                row.AppName.Contains(keyword, StringComparison.OrdinalIgnoreCase))).ToArray();
        return new(all.Skip((page - 1) * pageSize).Take(pageSize).Select(row => Dto(row, fixture)).ToArray(),
            all.Length, page, pageSize);
    }

    public static AdminApp Detail(JsonElement body, AppRegistry registry, DevelopmentFixtureOptions fixture)
    {
        var id = new AdminRequest(body, "appId").AppId();
        DemandScope(id, fixture);
        return Dto(registry.Find(id) ?? throw new RegistryMissingException(), fixture);
    }

    public static AdminApp Create(JsonElement body, AppRegistry registry, DevelopmentFixtureOptions fixture)
    {
        var request = new AdminRequest(body, "appId", "appName", "iconUrl", "entryUrl", "minBridgeVersion", "requiredCapabilities");
        var row = ReadRecord(request, fixture, creating: true);
        DemandScope(row.AppId, fixture);
        // Preserve duplicate-before-business-policy behavior, final check is transactional.
        if (registry.Find(row.AppId) is not null) throw new RegistryDuplicateException();
        ValidateFields(row, fixture);
        return Dto(registry.Create(row), fixture);
    }

    public static AdminApp Update(JsonElement body, AppRegistry registry, DevelopmentFixtureOptions fixture)
    {
        var request = new AdminRequest(body, "appId", "appName", "iconUrl", "entryUrl", "minBridgeVersion",
            "requiredCapabilities", "expectedRevision");
        var candidate = ReadRecord(request, fixture, creating: false);
        var revision = request.Integer("expectedRevision", MaxRevision);
        DemandScope(candidate.AppId, fixture);
        var result = registry.Change(candidate.AppId, revision, current =>
        {
            var protectedUnchanged = SameUrl(current.EntryUrl, candidate.EntryUrl) &&
                current.MinBridgeVersion == candidate.MinBridgeVersion &&
                current.RequiredCapabilities.SequenceEqual(candidate.RequiredCapabilities);
            if (current.Status == "PUBLISHED" && !protectedUnchanged)
                throw new AdminFault(200, 31008, "Unpublish the application before changing configuration.");
            ValidateFields(candidate, fixture);
            if (protectedUnchanged && current.AppName == candidate.AppName && SameUrl(current.IconUrl, candidate.IconUrl))
                return null;
            return candidate with { Status = current.Status };
        });
        return Dto(result, fixture);
    }

    public static AdminApp SetStatus(JsonElement body, AppRegistry registry, DevelopmentFixtureOptions fixture)
    {
        var request = new AdminRequest(body, "appId", "status", "expectedRevision");
        var id = request.AppId();
        var status = request.Status()!;
        var revision = request.Integer("expectedRevision", MaxRevision);
        DemandScope(id, fixture);
        var result = registry.Change(id, revision, current =>
        {
            // Never require old policy validity to unpublish (including same DRAFT no-op).
            if (status == "PUBLISHED")
            {
                ValidateFields(current, fixture);
                if (!AppPolicy.HasApprovedAudience(id, fixture))
                    throw new AdminFault(200, 31007, "No approved audience.");
            }
            return current.Status == status ? null : current with { Status = status };
        });
        return Dto(result, fixture);
    }

    private static AppRecord ReadRecord(AdminRequest input, DevelopmentFixtureOptions fixture, bool creating) =>
        new(input.AppId(), input.Name(), input.Url("iconUrl", optional: creating) ??
                (AppPolicy.TrySafeUrl(fixture.DefaultIconUrl, out var defaultIcon) ? defaultIcon.AbsoluteUri : fixture.DefaultIconUrl),
            input.Url("entryUrl")!, input.BridgeVersion(), input.Capabilities(), "DRAFT", 1, "");
    private static void ValidateFields(AppRecord row, DevelopmentFixtureOptions fixture)
    {
        if (!AppPolicy.ApprovedUrls(row, fixture)) throw new AdminFault(200, 31006, "URL origin is not approved.");
        if (!AppPolicy.SupportedCapabilities(row.RequiredCapabilities, fixture))
            throw new AdminFault(200, 31009, "Unsupported capability.");
    }
    private static bool SameUrl(string left, string right) =>
        AppPolicy.TrySafeUrl(left, out var x) && AppPolicy.TrySafeUrl(right, out var y) &&
        x.AbsoluteUri == y.AbsoluteUri;
    private static bool Manageable(string id, DevelopmentFixtureOptions fixture) =>
        fixture.AdminManageAppIds.Contains("*", StringComparer.Ordinal) ||
        fixture.AdminManageAppIds.Contains(id, StringComparer.Ordinal);
    private static void DemandScope(string id, DevelopmentFixtureOptions fixture)
    {
        if (!Manageable(id, fixture)) throw new AdminFault(403, 31002, "Permission denied.");
    }
    private static AdminApp Dto(AppRecord app, DevelopmentFixtureOptions fixture) =>
        new(app.AppId, app.AppName, app.IconUrl, app.EntryUrl,
            app.MinBridgeVersion, app.RequiredCapabilities, app.Status, app.Revision,
            AppPolicy.HasApprovedAudience(app.AppId, fixture), app.UpdatedAt);
}
