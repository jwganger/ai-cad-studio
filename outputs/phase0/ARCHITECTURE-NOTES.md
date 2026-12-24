# Phase 0 architecture decision record

Updated September 16, 2026. Phase 0 preparation complete. Final decisions in phase0-decisions.json and BACKUP-AND-ACCESS.md supersede provisional access/account choices below. No physical product or cloud-backup acceptance is implied.

## Editable source and execution

Use versioned declarative operations interpreted by trusted Python with CadQuery 2.8.0 / Open CASCADE (OCP 7.9.3.1.1). The proof currently uses trusted Python recipes, not a completed declarative interpreter. Pin CasADi 3.7.2: it resolves the reproduced native shutdown conflict.

Keep native archives, immutable import blobs, units/transforms, semantic components/regions, protected standard version bindings and evaluated B-rep geometry. STEP is interchange geometry; STL is derived output. Neither substitutes for an operation record. Fusion supplies migration exports only; it is not a runtime dependency. Do not execute arbitrary imported or AI-generated Python.

Selection tokens must include source version/hash, component and semantic region. Resolve uniquely against that version, refuse ambiguous or merged targets, invalidate stale previews after regeneration. Synthetic face association and the real DCB115 region recipe pass; arbitrary browser picking and topology changes are not yet proved.

## Import and repair evidence

Raw import is not universally reliable. Hidden component export can report success while producing no geometry. Export a disposable body copy, independently check solid count and native measurements, and preserve feature-history archives separately.

NURBS normalization resolves tested identical-copy and STEP comparisons. Use analytic operations where stable and normalize comparisons when necessary; full normalized booleans can be slow. Sampled surface correspondence is bounded evidence, not a global error bound.

DCB115 needs an explicit tiny crescent closure on a copy: 0.0638021885 mm³ added, none removed. The repaired 2 mm outward edit and 3 mm regeneration pass, including STEP persistence and manifold STL. Fixture adoption into a production library remains unapproved; not required to retain regression evidence. Full test takes about 222 seconds on this host.

Cleat envelope locks survive two trial additions and detect deliberate hole damage. Bosch holder, DCB115 clasp and Packout base plate pass bounded import/roundtrip/STL checks. The 48-22-8435 slotted plate remains non-manifold, but its separately extracted outside footprint passes manifold, roundtrip and containment checks. Never describe that boundary artifact as a repaired plate or verified container interior.

## Tessellation

Export each candidate through its own saved/reloaded solid, clear cached tessellation, mesh in isolation and validate solid state afterward. Sharing baseline/proposal triangulation caused a reproducible failure. Independent checks require manifold topology, winding, dimensions and appropriate local fidelity; exporter success and total volume alone are insufficient.

Bambu Studio opened the internal DCB115 STL at 118 × 161 × 50.3395 mm without scaling/repair. Current P1P nozzle setting is 0.6 mm. No slicing, printing or settings changes. Physical fit/tolerances and local surface error acceptance remain separate.

## Data and OneDrive strategy — design only

One local service is sole writer to a transactional database and immutable assets. Publish transaction-consistent snapshots to a dedicated OneDrive application root. Include sources, versions, standards, tests, captures, exports, schemas and hashes. Validate every dependency in staging before a completion marker; never mark a partial upload as recoverable.

Distinguish local saved, sync pending, cloud verified and sync error. Local folder existence does not prove cloud durability. Remote verification must read back the manifest and assets, followed by a clean isolated restore before claiming recovery. Selected integration: interactive delegated desktop client using the OneDrive app-folder root; see BACKUP-AND-ACCESS.md. Account quota and live connection remain Phase 1 checks; no cloud pass is claimed.

Daily independent snapshots, 30-day retention, catch-up after downtime, and preserve the last good backup on failure. No destructive edit-history pruning until the ambiguous cap is resolved. A 10-second countdown authorizes backup only, not restore or the underlying operation. Implement crash/quota/conflict/partial-snapshot recovery in Phase 1. No active database or credentials in synced snapshots.

## Phone

The iPhone was confirmed. Initial scope is home Wi-Fi, selected as a reversible builder default, not a user-confirmed answer. Use authenticated HTTPS with a trusted certificate and host-side credentials. Do not assume arbitrary LAN HTTP supports camera capture or expose a public port by default. Host must be running. Browser/capture testing belongs to the staged phone work; do not promise access before transport is decided.

## Host

Observed Windows 11 Home, Ryzen 5 7520U (4 cores/8 threads), approximately 15.24 GiB visible RAM and about 795 GiB free C: space. Use isolated geometry workers with progress, cancellation, timeouts and version-keyed caching. Do not promise interactive regeneration for the full catalog.

## Product evidence and boundary

The requirement confirms charger alone or charger plus battery; friction fit plus rear clasp. Current work is visuals only. No printing or transmission. Original designs and catalog stay untouched; trial files are unapproved. Physical acceptance cannot be inferred from a plausible render or a valid solid.
