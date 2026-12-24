# Phase 0 build baseline

This is the implementation handoff from feasibility to the application build. DCB115, cleat, battery and Packout assets are regression fixtures. They are not an active product redesign. No further fixture refinement or owner approval of a trial repair is required merely to retain its test results. A repaired fixture must never become an approved library standard automatically.

## Selected implementation

| Concern | Decision |
| --- | --- |
| Host | Existing Windows computer; one local application service |
| Application | Python service with a TypeScript browser client; shared desktop/phone project identity |
| Geometry | CadQuery 2.8.0 / OCP 7.9.3.1.1; pinned tested environment |
| Editable source | Versioned, validated operation records plus immutable source assets and B-rep results |
| Execution | Trusted operation handlers in isolated worker processes; no AI-generated Python execution |
| Selection | Source version/hash, component and region reference; uniquely resolve or reject; never persist a bare face index as identity |
| Preview | Derived tessellation carries triangle-to-source-face mapping; approval binds the exact base and candidate hashes |
| Storage | SQLite outside OneDrive plus content-addressed immutable assets; one writer |
| OneDrive | Portable consistent snapshots, complete dependency manifest and hash verification; live database never synced |
| Snapshot states | Local verified, upload pending, remote verified, failed; incomplete snapshots cannot be restored or expire the last good copy |
| Phone | Same browser client over authenticated HTTPS; initial home-Wi-Fi scope selected by builder; remote transport deferred pending a requirement |

These are engineering selections, not claims that the application is implemented. SQLite, the service, client, storage and worker orchestration are future phase implementation. Source acquisition may use Fusion; application execution must not.

## Required operation contract

Every proposed edit records: schema version, project/base version, source hash and units, semantic target, operation type, amount/direction, bound standard versions, required measurements, candidate hash and validation results. Reject stale bases, ambiguous targets, nonfinite amounts, missing units and unsupported operations before invoking CAD. Unverified source standards can be inspected but cannot silently acquire approved status.

For outward thickening, the engine changes the requested outer region while retaining inside contact geometry. The corrected full-upper DCB115 trial is the positive regression fixture; the earlier band-only interpretation is a target-coverage failure case. A geometrically valid edit of the wrong region must fail acceptance.

## Acceptance evidence mapped to the build

| Evidence | Architecture conclusion | Application work it enables |
| --- | --- | --- |
| Native archives, STEP checks and original hashes | Imports can be preserved and classified without overwriting originals | Phase 1 protected library |
| Cleat additions and deliberate hole-damage rejection | Protected geometry can be compared and violations detected | Phase 1 standards enforcement |
| Corrected DCB115 full-upper edit and round trip | Real editable source can undergo a targeted operation and persist | Phase 2 edit proposals |
| Independent mesh checks and Bambu scale observation | Export needs isolation and validation, not just exporter success | Phase 2 STL delivery |
| Bosch/clasp source checks | Representative additional source geometry is available | Later adaptation regression |
| Packout outer footprint and containment controls | Boundary containment can be tested independently of an invalid source plate | Phase 5 container master checks |

## Completion and later gates

Phase 0 preparation is complete. See PHASE-0-COMPLETION-REPORT.md and phase0-decisions.json for the final dispositions. Source-derived dimensions and protected references are recorded; physical tolerances remain unknown, not approved defaults. Initial phone scope is home Wi-Fi as a builder decision. OneDrive authentication/root/verification strategy is selected; actual connection, quota handling and restore must pass Phase 1.

No more fixture refinement is needed. Failed imports remain quarantined. Do not promote repaired fixtures or unverified manufacturing standards automatically. No physical product or application recovery approval is implied. Phase 1 has not started; stop at this checkpoint.
