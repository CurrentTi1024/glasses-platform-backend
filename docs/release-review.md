# Platform v0.1 — cross-repository review

Scope: `glasses-platform-backend` and `glasses-platform-frontend` only. Development integration, not company production SSO.

| Iteration | Findings | Corrections |
| --- | --- | --- |
| 1 | Valid app ID `new` collided with create route; unsaved form could publish old settings; URL query value containing `?` could hide a sensitive query key. | Distinct detail route, dirty guard; inspect real query, fragment and canonical URI length; synthetic seed shape validation. |
| 2 | Normalized no-op save could leave dirty form; cancel during pending write; development mock URL policy differed from real backend. | Reset form on successful save regardless of revision, disable cancel while busy; explicit mock origin, sensitive query and length checks. |
| 3 | Verify corrected code, repository boundaries, frozen contract, dependencies, public-content scan, documentation and mock canonical URL behavior. | Backend/Native source spec and admin YAML/Mock verified byte-identical; record exact supported subset; use canonical equivalent URL comparison and local-only fixtures. |

## Verified integration

- Backend Release build 0 warnings / 0 errors; 20 live HTTP/SQLite tests pass.
- Root ran real Vite dev proxy to Kestrel, not frontend mock: 9 Admin calls using OpenAPI response validation, Native catalog/mine/launch observed the same persisted registry; duplicate ID and stale revision rejected; name update visible and unpublished app launch denied.
- Original Native contract remains byte-identical, Admin schema and mock remain byte-identical; no real company identifiers or known secret patterns found in source scan.
- Frontend lint, TypeScript, 13/13 Vitest tests and build passed; full npm audit 0 known vulnerabilities. Two actual Chromium→Vite→Kestrel runs passed workflow, dirty/no-op handling, mobile width and zero page errors. Optional real browser smoke procedure: see `glasses-platform-frontend/docs/verification.md`.

## Not production sign-off

Company SSO credentials and gateway transport, real management audience, enterprise storage, K8s deployment, iOS and business plugins are intentionally not implemented/verified; Development mode is explicitly opt-in and loopback-only. See tests/admin-verification.md.
