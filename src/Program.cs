using System.Net;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authorization;
using TGlasses.Platform.Adapters;
using TGlasses.Platform.Api;
using TGlasses.Platform.Modules.Apps;
using TGlasses.Platform.Modules.Identity;

var builder = WebApplication.CreateBuilder(args);

// No purported company SSO, storage, or production auth exists in Phase 1.
if (!builder.Environment.IsDevelopment() ||
    !builder.Configuration.GetValue<bool>("DevelopmentFixture:Enabled"))
{
    throw new InvalidOperationException(
        "Phase 1 is an opt-in Development fixture only. Production identity is not implemented.");
}

builder.Services.Configure<DevelopmentFixtureOptions>(
    builder.Configuration.GetSection("DevelopmentFixture"));
builder.Services.AddSingleton(TimeProvider.System);
builder.Services.AddSingleton<IdentityService>();
builder.Services.AddSingleton<AppRegistry>();

builder.Services
    .AddAuthentication("DevelopmentBearer")
    .AddScheme<AuthenticationSchemeOptions, DevelopmentBearerHandler>(
        "DevelopmentBearer", _ => { });
builder.Services.AddAuthorization(options =>
    options.FallbackPolicy = new AuthorizationPolicyBuilder()
        .RequireAuthenticatedUser()
        .Build());

var app = builder.Build();
// Initialize and validate local storage before accepting requests.
_ = app.Services.GetRequiredService<AppRegistry>();
// Development mock credentials are meaningful only on the isolated loopback host.
// Enforce this at runtime even if someone supplies a wildcard listen URL.
app.Use(async (context, next) =>
{
    var ip = context.Connection.RemoteIpAddress;
    if (ip is null || !IPAddress.IsLoopback(ip.IsIPv4MappedToIPv6 ? ip.MapToIPv4() : ip))
    {
        if (context.Request.Path.StartsWithSegments("/api/admin") ||
            context.Request.Path.StartsWithSegments("/api/admin-app"))
            await ApiResult.Fail(31001, "Authentication required.", 401).ExecuteAsync(context);
        else
            context.Response.StatusCode = StatusCodes.Status403Forbidden;
        return;
    }
    await next();
});
app.UseAuthentication();
app.UseAuthorization();
app.MapPhaseOneEndpoints();
app.MapAdminEndpoints();
app.Run();
