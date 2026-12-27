using System.Net.Http.Headers;
using System.Security.Claims;
using System.Text.Encodings.Web;
using Microsoft.AspNetCore.Authentication;
using Microsoft.Extensions.Options;
using TGlasses.Platform.Adapters;

namespace TGlasses.Platform.Modules.Identity;

public sealed class DevelopmentBearerHandler(
    IOptionsMonitor<AuthenticationSchemeOptions> options,
    ILoggerFactory logger,
    UrlEncoder encoder,
    IdentityService identity,
    IOptionsMonitor<DevelopmentFixtureOptions> fixture)
    : AuthenticationHandler<AuthenticationSchemeOptions>(options, logger, encoder)
{
    protected override Task<AuthenticateResult> HandleAuthenticateAsync()
    {
        if (!AuthenticationHeaderValue.TryParse(Request.Headers.Authorization.ToString(), out var header))
            return Task.FromResult(AuthenticateResult.NoResult());

        if (!fixture.CurrentValue.Enabled ||
            !string.Equals(header.Scheme, "Bearer", StringComparison.OrdinalIgnoreCase) ||
            string.IsNullOrEmpty(header.Parameter) ||
            !identity.IsValid(header.Parameter))
            return Task.FromResult(AuthenticateResult.Fail("Invalid development access token."));

        var claims = new[] { new Claim(ClaimTypes.NameIdentifier, "u-01") };
        var principal = new ClaimsPrincipal(new ClaimsIdentity(claims, Scheme.Name));
        return Task.FromResult(AuthenticateResult.Success(new AuthenticationTicket(principal, Scheme.Name)));
    }
}
