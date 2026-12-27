# Phase 1 local verification (historical)

This records the pre-Admin Native fixture baseline. Current Native/Admin implementation and measured verification: [admin-verification.md](admin-verification.md).

2026-12-27. SDK 10.0.405, Microsoft.AspNetCore.App 10.0.16 (Linux x64).
Release build: 0 warnings, 0 errors.
The 10 live-Kestrel contract tests passed three consecutive times (8.053 s, 9.097 s, 7.851 s).
Contract files were byte-compared with the original v0.1 ZIP; all three match.

## Review checks

| Focus | Result / boundary |
| --- | --- |
| Scope | Only the five selected v0.1 HTTP routes run; remaining documented HTTP routes are not implemented. |
| Contract | HTTP 200 response bodies validated against original OpenAPI. Preserved all original files. |
| Identity | Dev-only one-use exchange, concurrent replay prevented, incorrect verifier/URI and expired token rejected. |
| Version | Numeric version comparison; old app cannot launch; malformed version cannot pass. |
| Authorization | Invalid bearer rejected, app lookup hides unpublished/revoked app, launch rechecks live policy. |
| Device/Bridge | Optional DeviceId supported; unbound device, insufficient bridge version and required capability denied. |
| Web security | Approved HTTPS fixture origin required; entry URL does not carry mock ticket or access token. |
| Request edge | Fixed optional mine body binding, without widening malformed JSON acceptance; empty lists supported. |
| Deployment | Mock refuses Production and unopted Development startup. No local state represented as a production database. |
| Maintainability | One .NET project, three small feature modules, canonical contracts and reproducible CI/test commands, no new microservices. |

Not tested: company SSO, actual iOS app/EVEN SDK, actual Web Plugin, persistence across pods,
company K8s, realtime audio, launch-ticket redemption. This scaffold is not deployable to production.
