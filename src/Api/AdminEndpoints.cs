using System.Net;
using System.Text.Json;
using Microsoft.AspNetCore.Http.Features;
using Microsoft.Extensions.Options;
using TGlasses.Platform.Adapters;
using TGlasses.Platform.Modules.Admin;
using TGlasses.Platform.Modules.Apps;

namespace TGlasses.Platform.Api;

public static class AdminEndpoints
{
    public static void MapAdminEndpoints(this WebApplication app)
    {
        Map(app, "/api/admin/v1/context", false, (body, _, fixture) => AdminService.Context(body, fixture));
        Map(app, "/api/admin-app/v1/list", false, AdminService.List);
        Map(app, "/api/admin-app/v1/detail", false, AdminService.Detail);
        Map(app, "/api/admin-app/v1/create", true, AdminService.Create);
        Map(app, "/api/admin-app/v1/update", true, AdminService.Update);
        Map(app, "/api/admin-app/v1/setStatus", true, AdminService.SetStatus);
    }

    private static void Map<T>(WebApplication app, string path, bool write,
        Func<JsonElement, AppRegistry, DevelopmentFixtureOptions, T> operation)
    {
        // Explicit local Development SSO substitute; never accept request-provided actor,
        // permissions, or the unrelated Native bearer as proof of admin identity.
        // Production is blocked at Program startup; this adapter is not company SSO.
        app.MapPost(path, async (HttpContext context, AppRegistry registry,
            IOptionsMonitor<DevelopmentFixtureOptions> options, ILoggerFactory logger) =>
        {
            context.Response.Headers.CacheControl = "no-store";
            var fixture = options.CurrentValue;
            if (!fixture.Enabled || !fixture.AdminEnabled || !LocalAdminRequest(context))
                return ApiResult.Fail(31001, "Authentication required.", 401);
            if (fixture.AdminAccess is not ("READ" or "WRITE") || (write && fixture.AdminAccess != "WRITE"))
                return ApiResult.Fail(31002, "Permission denied.", 403);
            try
            {
                var sizeLimit = context.Features.Get<IHttpMaxRequestBodySizeFeature>();
                if (sizeLimit is { IsReadOnly: false }) sizeLimit.MaxRequestBodySize = 65_536;
                if (!context.Request.HasJsonContentType() || context.Request.ContentLength > 65_536)
                    throw new AdminFault(400, 31000, "Invalid request parameters.");
                using var document = await JsonDocument.ParseAsync(context.Request.Body,
                    cancellationToken: context.RequestAborted);
                var result = operation(document.RootElement, registry, fixture);
                if (write && result is AdminApp record)
                    logger.CreateLogger("AdminAudit").LogInformation(
                        "Accepted development admin write: actor={Actor} operation={Operation} appId={AppId} revision={Revision}",
                        "test-admin", path, record.AppId, record.Revision);
                return ApiResult.Ok(result);
            }
            catch (AdminFault error) { return ApiResult.Fail(error.Code, error.Message, error.Status); }
            catch (BadHttpRequestException) { return ApiResult.Fail(31000, "Invalid request parameters.", 400); }
            catch (JsonException) { return ApiResult.Fail(31000, "Invalid request parameters.", 400); }
            catch (RegistryMissingException) { return ApiResult.Fail(31003, "Application not found.", 404); }
            catch (RegistryDuplicateException) { return ApiResult.Fail(31004, "Application ID already exists.", 409); }
            catch (RegistryRevisionException) { return ApiResult.Fail(31005, "Application changed. Reload and try again.", 409); }
            catch (OperationCanceledException) when (context.RequestAborted.IsCancellationRequested) { throw; }
            catch (Exception error)
            {
                logger.CreateLogger("AdminApi").LogError(error, "Admin operation failed");
                return ApiResult.Fail(31999, "Unexpected server error.", 500);
            }
        }).AllowAnonymous(); // bypass the *Native* bearer fallback, then enforce Admin gate above
    }

    private static bool LocalAdminRequest(HttpContext context)
    {
        var address = context.Connection.RemoteIpAddress;
        if (address is null || !IPAddress.IsLoopback(address.IsIPv4MappedToIPv6 ? address.MapToIPv4() : address))
            return false;
        // No cross-origin trust. A loopback Vite proxy can forward its local origin;
        // requests with browser Origin must stay local. Production CSRF is still pending.
        var origin = context.Request.Headers.Origin;
        return origin.Count == 0 ||
            (origin.Count == 1 && Uri.TryCreate(origin[0], UriKind.Absolute, out var uri) &&
                uri.IsLoopback && uri.Scheme is "http" or "https");
    }
}
