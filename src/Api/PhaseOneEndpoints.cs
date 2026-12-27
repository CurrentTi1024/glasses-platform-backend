using System.Text.Json;
using Microsoft.AspNetCore.Http.Features;
using Microsoft.Extensions.Options;
using TGlasses.Platform.Adapters;
using TGlasses.Platform.Modules.Apps;
using TGlasses.Platform.Modules.Identity;
using TGlasses.Platform.Modules.Startup;

namespace TGlasses.Platform.Api;

public static class PhaseOneEndpoints
{
    public static void MapPhaseOneEndpoints(this WebApplication app)
    {
        app.MapPost("/api/auth/v1/exchange",
            (ExchangeRequest request, IdentityService identity,
                IOptionsMonitor<DevelopmentFixtureOptions> options) =>
            {
                var fixture = options.CurrentValue;
                if (!fixture.Enabled) return ApiResult.Unavailable();
                var response = identity.Exchange(request, fixture);
                return response is null ? ApiResult.Fail(10001, "授權碼無效") :
                    ApiResult.Ok(response);
            }).AllowAnonymous();

        app.MapPost("/api/version/v1/check",
            (VersionRequest request, IOptionsMonitor<DevelopmentFixtureOptions> options) =>
            {
                var version = StartupPolicy.Parse(request.AppVersion);
                if (version is null) return ApiResult.Fail(11002, "版本格式無效");
                var response = StartupPolicy.CheckVersion(version, options.CurrentValue);
                return response is null ? ApiResult.Unavailable() : ApiResult.Ok(response);
            });

        app.MapPost("/api/config/v1/bootstrap",
            (BootstrapRequest request, IOptionsMonitor<DevelopmentFixtureOptions> options, AppRegistry registry) =>
            {
                if (StartupPolicy.Parse(request.AppVersion) is null ||
                    StartupPolicy.Parse(request.BridgeVersion) is null)
                    return ApiResult.Fail(11001, "配置暫不可用");
                var fixture = options.CurrentValue;
                return ApiResult.Ok(new BootstrapResponse(
                    registry.List().Where(row => AppPolicy.Visible(row, fixture)).Select(row => row.AppId).ToArray(),
                    fixture.AllowedCapabilities, fixture.BoundDeviceIds));
            });

        app.MapPost("/api/app/v1/mine",
            async (IOptionsMonitor<DevelopmentFixtureOptions> options, HttpRequest request, AppRegistry registry) =>
            {
                // The body is optional in the original OpenAPI. The empty-body case must
                // not be treated as malformed JSON by the framework's required-body binder.
                if (request.HttpContext.Features.Get<IHttpRequestBodyDetectionFeature>()?.CanHaveBody == true)
                {
                    if (!request.HasJsonContentType()) return Results.StatusCode(415);
                    try
                    {
                        var body = await request.ReadFromJsonAsync<JsonElement>(
                            cancellationToken: request.HttpContext.RequestAborted);
                        if (body.ValueKind != JsonValueKind.Object) return Results.BadRequest();
                    }
                    catch (JsonException)
                    {
                        return Results.BadRequest();
                    }
                }
                var fixture = options.CurrentValue;
                return ApiResult.Ok(new MineResponse(registry.List()
                    .Where(row => AppPolicy.Visible(row, fixture) && fixture.JoinedAppIds.Contains(row.AppId, StringComparer.Ordinal))
                    .Select(AppRegistry.Summary).ToArray()));
            });

        // Existing Native v0.1 path; now required for Admin publication acceptance.
        app.MapPost("/api/app/v1/catalog",
            (BootstrapRequest request, IOptionsMonitor<DevelopmentFixtureOptions> options, AppRegistry registry) =>
            {
                if (StartupPolicy.Parse(request.AppVersion) is null ||
                    StartupPolicy.Parse(request.BridgeVersion) is null)
                    return ApiResult.Fail(30001, "應用目錄暫不可用");
                var fixture = options.CurrentValue;
                return ApiResult.Ok(new MineResponse(registry.List()
                    .Where(row => AppPolicy.Visible(row, fixture)).Select(AppRegistry.Summary).ToArray()));
            });

        app.MapPost("/api/app/v1/launch",
            (LaunchRequest request, IOptionsMonitor<DevelopmentFixtureOptions> options, AppRegistry registry) =>
            {
                var fixture = options.CurrentValue;
                var row = request.AppId is null ? null : registry.Find(request.AppId);
                if (row is null || !AppPolicy.AllowedByPolicy(row, fixture) ||
                    (request.DeviceId is not null && !fixture.BoundDeviceIds.Contains(request.DeviceId, StringComparer.Ordinal)))
                    return Results.StatusCode(StatusCodes.Status403Forbidden);
                if (!AppPolicy.LaunchCompatible(request, row, fixture))
                    return ApiResult.Fail(30004, "版本或能力不符");

                // Static fixture only: an opaque placeholder, never included in entryUrl.
                // A real plugin must not trust it until the redemption contract is agreed.
                return ApiResult.Ok(AppRegistry.Launch(row));
            });
    }
}
