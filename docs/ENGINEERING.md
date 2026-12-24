# Studio engineering and operations

## What the system does

The shop needs a repeatable way to get from a physical tool to an editable mating part. A silhouette can look correct while missing a critical rib, button, battery contact or cable exit. The owner defines the interface, manufacturing constraints and approval decisions. Codex implements and checks the directed workflow. A saved design, a computational check, a printed prototype and an approved production revision are distinct milestones.

| Scope | Implementation and boundary |
| --- | --- |
| Manual CAD | Sketches, feature history, dimension links, previews, rollback and STEP/STL exports are exercised. An imported mesh does not recover its original parametric tree. |
| Replication | Device profiles, images, video alignment, caliper proposals and measured scaling support reconstruction. Occluded surfaces and unsupported edits still require review. |
| Product families | Charger mount, battery holder, case study, insert and reducer workflows exist. Compatibility with an arbitrary tool or hose is unproven. General woodworking uses manual modeling. |
| Preparation | Sliced preview and support checks are separate from engineering approval. Production slicing depends on the shop's Bambu Studio installation and profile. The independent slicer experiment is outside this candidate. |

## Execution map

The browser loads local Three.js assets from phase 2. Phase 3 app.py serves the desktop and routes requests through Tool Studio, the family API, release API and the original phase 2 dispatcher. The shared store lineage is phase 1 records and content-addressed assets, phase 2 design revisions, phase 3 captures and resolutions, phase 4 families and phase 5 releases. Phase 0 retains environment and reference preparation records. Device Master provides device evidence. Earlier phases remain dependencies. Work contains a small tracked set of QA inputs and local mutable state. Never publish the whole folder.

The database is record.sqlite. Versioned assets are checked separately. Evidence associations, project events, proposals, jobs, superseded observations, resolutions and backup runs survive restarts. Provider reservations use a separate local spending ledger. Geometry runs through CadQuery and OCCT. Tool Studio dispatches manual edits, tessellation and checks, with slicing isolated from design revision decisions. The optional hosted relay forwards a constrained set of requests through a local bridge. It never needs direct public access to the desktop port.

## Evidence and dimensions

1. Name a physical region and dimension. Preserve the original reading, capture, units and time. Confirm the caliper contacts and the intended datum with the owner.
2. Typed confirmations and reviewed spoken physical readings take precedence. An unconfirmed spoken reading or disagreeing manual readings block changes until the owner explicitly selects a physical reading with a reason. The original observations remain. New evidence invalidates a stale resolution. Rounding for conflict comparison preserves the existing six-decimal convention. It is separate from product tolerance.
3. Visual, inferred and web observations remain estimates. Frame references, visible contacts and uncertainty questions are checked. Quote one simple reading at a time. For legacy unmarked readings the convention is mm. Explicit cm and inch expressions require conversion. Compound and ambiguous expressions need review. A numeric confidence probability is unavailable. Visible and uncertain are review categories.
4. The scale_mm helper uses a measured reference in the same plane. Perspective, parallax, lens distortion and obscured contacts can invalidate a ratio. Never calibrate another depth plane from the same scale without evidence.
5. The authenticated measurement_review action accepts project, version and specifications containing dimension, region, target_mm and tolerance_mm. Use the stored dimension name and region exactly. It reports missing, review, estimate, within tolerance or outside tolerance. It cannot release a model. A new measurement or owner resolution is scoped to one feature. Verify downstream changes on a disposable revision.

## Fit and manufacturing

Confirm datums and axes, select two valid solids, inspect static clearance and bearing, then check the complete insertion and removal distances. The solver computes OCCT distances and overlap at each requested position. A narrow interval strictly between endpoints can add a sample when the moving bounding box would otherwise pass through unchecked. A swept box is conservative. Sparse sampling can miss small features, rotations, deflection and hand access. Inspect individual paths for mounting surfaces, connectors, buttons, latches, cords, fasteners and electrical contacts.

Keep existing base interfaces, hardware and two-hole cleats. Preserve access to indicators, controls and battery travel. For case inserts preserve case geometry, mounting limits, retention, lid and latch clearance. Verify assembly by hand, including removal and carry orientation. Respect each job's PETG or TPU requirements. Do not substitute materials or change approved clearances automatically.

For a **trusted local** STL whose intended envelope is exactly 60 by 40 by 18 mm, an illustrative check is

~~~powershell
& $python outputs/tool-studio/print_review.py .\demo.stl --xyz 60 40 18 --tolerance 0.01
~~~

STL is unitless. Choose the actual drawing bounds and tolerance. The checker expects one connected body. It checks edges, degenerate and duplicate faces, normals, shell count, dimensions and manifold reconstruction. Its bounded VTK scan looks for nonadjacent triangle intersections. Pairs sharing vertices are outside that scan. Incomplete scans return nonzero. Inspect internal cavities with sections. Never infer the absence of internal voids from watertightness alone.

The print_review.review Python helper takes a mesh, explicit Process limits, measured observations and allowed materials. Build bounds, bed contact and downward area are geometry-derived. Supply minimum wall, smallest feature, hardware gap, bridge length and flags for cross-layer loading, abrupt or sharp transitions and assembly interference. Unprovided checks stay unknown. Consider rerouting loads, ribs, gussets, fillets, chamfers or reorientation. Inspect the actual slice and print a coupon under separate approval. These checks cannot predict structural strength, support volume, fatigue, retention or dimensional shrinkage.

## Test and evaluate

Use the README setup. The focused quality gate runs pip check, tracked-file review, Ruff, mypy, coverage, an offline replay and a benchmark. Coverage must reach 85% across the explicitly listed critical modules. The application-wide suite runs separately. verify.py builds temporary copies from tracked paths. It lists proprietary fixture dependencies explicitly. Its browser mode seeds a reducer, starts a loopback server twice, checks the retained project, runs Chrome regressions and checks database integrity and foreign keys. Synthetic tests exercise pairing on loopback. Keep live services and the actual operator database out of QA. Run only trusted branch code on disposable runners.

The dataset in tests/observations.json separates expected answers, evidence and deliberately fallible mock output. Record the prompt version, model identifier, raw output, consent, feature truth, abstentions, relevant frame, review outcome, latency and ledger cost for any future authorized real evaluation. Keep private recordings out of Git. Calculate absolute errors only on comparable mm pairs. Report missing observations and false approvals separately. Compare repeated trials on a fixed held-out set. Cost per completion includes failed attempts. The offline harness has no live inference or release authority. It measures review rules, not real model competence.

The benchmark uses one, eight and 32 hole families, filleting, tessellation, STEP and STL round trips, SQLite writes, a six-megapixel thumbnail and a two-second synthetic video. Run on the same PC and record other activity. Tessellation is a rendering proxy. Interactive frame rate, GPU behavior and long-session memory need separate profiling.

## Image diagnostics

Inspect the image_security field of /api/health for the math import block, decoder mode and most recent patch status. The daily monitor writes work/diagnostics/pillow-status.json. A pending or unavailable check provides no assurance about the installed version. See [security guidance](../SECURITY.md) before enabling network checks. Run verify.py to exercise the image regression suite without a live patch download.

## Operations and recovery

DESIGN_PORT selects the HTTP port. DESIGN_DATA selects the local database folder. DESIGN_DISABLE_DAILY=1 suppresses daily work for demonstrations. Leave DESIGN_LAN_IP unset for desktop-only operation. Pairing requires a selected private IPv4 address, local certificate enrollment and owner action. Do not expose the desktop on the Internet. Credentials remain local under Windows protection. A configured cloud bridge takes precedence over phone LAN startup.

For relay development, run npm.cmd ci --ignore-scripts --prefix outputs/phase3/cloud and npm.cmd --prefix outputs/phase3/cloud run build. Use the local .env.example as a list of required names. Supply real settings only through an authorized private environment. Avoid hosted tests during development. A missing setting, stale pricing or unavailable provider should lead to configuration review. Manual CAD remains available. Keep the existing spending ceiling and never automatically retry a request with unknown billing status.

Check /api/health on loopback. It reports a small kernel probe, database readability, recorded backup and interrupted jobs, disk and process memory, credential presence and budget summary. A ready response does not verify remote service availability, database integrity or cloud recovery. Slow and failed requests write bounded JSON events to diagnostics/operations.log beside the data directory. The file rotates at 1 MB with three retained generations. No raw request values enter that log. For a stalled edit inspect history and active jobs before retrying. For capture interruptions resume at the confirmed offset. For an offline bridge use the desktop. Avoid repeated writes if the disk is full.

For a candidate promotion, compare the private source with the original snapshot using tests/release_check.py and a separate private root argument. Review all differences. Back up the database and asset tree together with the existing verified snapshot tools. Restore into a new empty location, compare manifests, open a synthetic project and check approvals. Keep credentials and the ledger separate. Never start a second production worker. Pin the prior source and environment. If validation fails, stop the candidate, revert the reviewed code and environment, and retain both data copies for review. This candidate has no schema migration. A future migration needs a verified pre-migration copy and explicit rollback rehearsal.

Windows CI is verification only. Deployment requires the owner and a separate private change review. For public release use a clean tracked checkout and inspect the entire commit range, including binary assets. Preserve all-rights-reserved status. Package metadata identifies permissive licenses for CadQuery, its OCP wrapper, VTK, Trimesh, Shapely and Manifold. CasADi carries LGPL terms. Review native OCCT, GEOS, FFmpeg build options and notices separately before distributing binaries. Existing package-level license fields do not grant rights to the shop application.

## Configuration reference

The root .env.example is a variable inventory. Python reads the process environment. DESIGN_JOBS and DESIGN_EXPORTS select the phase 2 job and export directories. DESIGN_STUDIO_URL provides the hosted phone link. STUDIO_DISABLE_SOLID_CACHE=1 bypasses cached solids. INVENTORY_API_URL and DASHBOARD_API_TOKEN belong only to the authorized shop integration. Leave them unset for demonstrations. Windows supplies APPDATA and LOCALAPPDATA. The QA harness controls PYTHONPATH and PYTHONUTF8, clears OPENAI_API_KEY and can use QA_LIB for isolated test libraries. A fresh environment needs no QA_LIB.

Hosted settings are DATABASE_URL for PostgreSQL, NEXTAUTH_URL for the HTTPS origin, NEXTAUTH_SECRET for sessions, BRIDGE_TOKEN for the bridge, RELAY_KEY for protected relay content and INVENTORY_DASHBOARD_URL for the identity service. Keep secrets separate and validate them privately. Authenticated calls share a bounded per-worker bucket for each account, initially 512 requests with eight restored per second. The existing database queue check is separate. The bucket resets on worker replacement. It does not provide distributed abuse prevention or a hosting cost guarantee.
