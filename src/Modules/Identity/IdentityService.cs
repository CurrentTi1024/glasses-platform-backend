using System.Security.Cryptography;
using System.Text;
using TGlasses.Platform.Adapters;

namespace TGlasses.Platform.Modules.Identity;

public sealed record ExchangeRequest(string? AuthCode, string? CodeVerifier, string? RedirectUri);
public sealed record ExchangeResponse(string AccessToken, string RefreshToken, int ExpiresIn);

// One synthetic identity, one authorization-code use per process. Restart to issue the
// fixture again. This deliberately is not a real OAuth provider or a reusable token store.
public sealed class IdentityService(TimeProvider clock)
{
    private readonly object _gate = new();
    private bool _codeUsed;
    private string? _accessToken;
    private DateTimeOffset _expiresAt;

    public ExchangeResponse? Exchange(ExchangeRequest request, DevelopmentFixtureOptions fixture)
    {
        if (!fixture.Enabled || fixture.TokenExpiresIn is < 1 or > 3600 ||
            string.IsNullOrEmpty(fixture.AuthCode) || string.IsNullOrEmpty(fixture.CodeVerifier) ||
            string.IsNullOrEmpty(fixture.RedirectUri) ||
            !Matches(request.AuthCode, fixture.AuthCode) ||
            !Matches(request.CodeVerifier, fixture.CodeVerifier) ||
            !string.Equals(request.RedirectUri, fixture.RedirectUri, StringComparison.Ordinal))
        {
            return null;
        }

        lock (_gate)
        {
            if (_codeUsed) return null;
            _codeUsed = true;
            var accessToken = RandomNumberGenerator.GetHexString(64);
            _accessToken = accessToken;
            _expiresAt = clock.GetUtcNow().AddSeconds(fixture.TokenExpiresIn);
            // Returned only to conform to v0.1; /refresh is deliberately out of scope.
            return new(accessToken, RandomNumberGenerator.GetHexString(64), fixture.TokenExpiresIn);
        }
    }

    public bool IsValid(string token)
    {
        lock (_gate)
        {
            return _accessToken is not null &&
                clock.GetUtcNow() < _expiresAt &&
                Matches(token, _accessToken);
        }
    }

    private static bool Matches(string? supplied, string expected) =>
        supplied is not null &&
        CryptographicOperations.FixedTimeEquals(
            Encoding.UTF8.GetBytes(supplied), Encoding.UTF8.GetBytes(expected));
}
