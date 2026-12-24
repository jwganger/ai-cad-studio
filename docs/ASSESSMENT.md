# Local assessment | 2026-12-24

## Decision

The publication candidate remains local. The separate Python dependency job is expected to fail until the open Pillow finding is resolved. The public snapshot started at dad4824c450903bcb97c90b36840f07ac1af36c5. The working installation is kept separate. Its baseline layout check passed and 33 projects were listed. No production database, live CAD deployment, product design, printer configuration or license was changed. Git commits use a local development identity because the checkout lacked an author identity.

## Independent baseline and applicability

Both December 21 reports were reviewed. CodeClanker reported 22/100, with quality 28, testing 18, security 8, maintainability 26, monitoring 5, performance 18, architecture 30, deployment 35 and efficiency 30. [RepoGrade](https://www.repo-grade.com/report/jwganger/ai-cad-studio) reported 55/F, documentation 54, engineering 38 and health 100. The link-only report is kept outside the portfolio. Targets remain 81 and 90. No reassessment has occurred.

| Finding | Local evidence and action |
| --- | --- |
| Runtime dependencies | npm confirmed affected Next, sharp, semver and source-map-js packages in the optional relay. Updated versions are 16.5.3, 0.35.6, 7.8.6 and 1.3.0 respectively. All three npm locks audited clean. Advisory counts vary by scanner. |
| Missing CI, setup and demo | Windows validation, separate dependency job, fresh environment instructions, release checks, contribution guidance and issue templates added. Existing screenshot series retained. Hosted badges await a real run. |
| Hardcoded port | False attribution. The regression runner checks an isolated server on 8879 and mentions 8767 in a warning. The desktop already honors DESIGN_PORT. The hosted relay is a separate Next app. A general public bind or mandatory container conflicts with desktop security. |
| Metering and performance | Phase 3 already enforces a monthly reservation ledger and stale-price gate. The separate relay already checked queue capacity. Added a bounded per-account worker throttle and local benchmark. There is no guaranteed distributed rate limit or storage quota. |
| Observability and error handling | Added local health and rotating category logs, stricter request handling, and anonymous worker failure signals. Legacy prints, broad exception handlers and the long editor module still warrant incremental review. Static counts were not used as defect totals. |
| Configuration and ownership | Direct environment reads span modules. The slicer alone did not account for all reported variables. Documented both environments. Preserved fictional examples and owner rights. No public demo host or open-source grant. |

The original Python environment passed pip check but lacked Shapely. Audit of the reconstructed runtime reported 64 advisories in five packages. Updated aiohttp, certifi, msgpack, multidict and Pillow. The combined pinned development and runtime audit still flags CVE-2026-137940. See SECURITY.md. The CI audit remains blocking. Uncertain secret findings require manual review. The tracked-file pattern scan excludes no tracked path, but is neither a full history scan nor a privacy guarantee.

## Publication review

A fresh local clone from a Git bundle at 4476ac7 exercised the sanitized source on Windows. The documentation work that follows changes no executable files. No hosted workflow, public push or external grading run occurred.

- All 334 portable Python tests passed. The earlier subset of 319 gained 15 image tests, raising portable Phase 3 from 36 to 51. The runner listed 42 private cases separately. The standalone painted support checks passed.
- Clean dependency installation, Python package consistency, focused lint, formatting and type checks passed. All 16 focused tests passed with 90% combined coverage across the seven modules listed below.
- The TypeScript build reproduced the tracked web output. The Next production build, eight JavaScript tests and all three npm audits passed.
- All 17 editor regressions passed, including five native checks. Startup to a verified project took 4.984 and 4.656 seconds across a restart.
- The Python audit reported one finding on Pillow 13.0.0. [Security guidance](../SECURITY.md) covers import blocking, upload validation, isolated decoding, patch monitoring and regression tests. A trial of the installed version exercised the wheel check. No patched version was listed.
- The publication scan covered 433 tracked files. A separate local review checked historical names, commit metadata and reachable blobs for restricted assets, credentials and private addresses. Additional matches were an invalid URL test, private network range definitions and a LAN test. The four unchanged screenshots show a blank workspace and sample geometry. No private release material was identified. Pattern matching cannot establish its absence.

## Earlier verification ledger

The baseline TypeScript build lacked its project configuration. Building the original source also omitted family and release routing. Both paths and the generated output were reconciled. The optional cloud build succeeded before and after updates. The original nine broad areas included the following Python discovery results.

| Suite | Initial snapshot | Earlier run with local fixtures | Portable subset |
| --- | --- | ---: | ---: |
| Phase 1 | 32 passed | 32 | 32 |
| Phase 2 | setup error | 10 | 0 |
| Phase 3 | 43 run, 11 errors | 54 | 36 |
| Phase 4 | 42 passed | 42 | 42 |
| Phase 5 | 57 run, 3 errors | 71 | 58 |
| Device Master | 25 passed | 25 | 25 |
| Tool Studio | 105 run, 10 errors | 127 | 126 |
| **Passing total** | | **361** | **319** |

Counts overlap. The portable runner lists the 42 private fixture cases explicitly. The full run used disposable copies of approved local test inputs. Setup, import-time execution, real data reads and simulated provider configuration accounted for multiple initial errors. The private Tool Studio suite caught an inserted intermediate sample changing a side-contact result. All 127 passed after limiting supplemental probes to interior intervals.

- 16 focused Python tests passed. Combined statement and branch coverage was 90% across diagnostics, evidence units, visual measurements, fit review, print review, offline evaluation and release checking. The gate is 85%. No whole-application coverage claim.
- 17/17 regression scripts passed, including five native checks also exercised separately. Chrome checks exposed intermittent refused module requests and a sketch anchor outside reliable reach. Increased the loopback accept queue and made snap checks relative to an in-view anchor with explicit point counts. Startup through verified project took 5.532 and 5.247 seconds. SQLite integrity and foreign key checks passed after restart.
- Eight JavaScript tests passed. TypeScript, Next production build, pinned Windows installation, pip check, focused Ruff formatting and linting, and mypy on five files passed locally. No hosted CI run yet. The painted support script passed as a standalone command. No printer job was initiated.
- Disposable snapshots exercised exact record and asset recovery, missing and corrupt assets, interrupted writes, rollback journal recovery, lock contention, retention and explicit restore confirmation. Legacy approval tests remain in place. This does not establish a full replacement-machine recovery of the candidate.

## Quantitative engineering evidence

A 60 × 40 × 18 mm synthetic angle had one wall increased from 3 to 5 mm. The added volume matched 1,680 mm³. Two 5 mm holes remained on 40 mm centers. Reopened STEP volume matched to five decimal places. STL checks required bounds within 0.01 mm, hole vertex radial error below 0.001 mm and volume difference below 0.01%. These are fixture assertions only. A 1 mm obstruction between endpoints was detected in both directions. The CLI flagged a deliberate 1 mm size mismatch. Mesh tests covered inverted, duplicate, disconnected and intersecting triangles. Printed clearances, internal void intent, flex, load and arbitrary insertion paths remain unverified.

Mock replay used ten cases, seven comparable values, six correct feature labels, 4.429 mm mean absolute error and 27 mm maximum error. Deliberate errors are part of this dataset. Review caught 1/1 conflict and 6/6 missing or unusable evidence cases with 0/7 unsafe proposals. Ten deterministic replays matched. Replay cannot approve fit. Actual false approval rate, model repeatability and cost per completed AI operation are unknown. No paid request was made.

## Timing sample

Windows timings in milliseconds. Project grouping used three-run medians validated against an equivalent reference walk. All other entries are one local run. They vary with contention and cold caches.

| Chain length | Original | Cached |
| ---: | ---: | ---: |
| 25 | 0.176 | 0.083 |
| 150 | 11.504 | 0.843 |
| 500 | 384.873 | 2.156 |

| Holes | Create | Fillet | Tessellate | STEP save / load | STL save / load | Validate |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 48.9 | 26.6 | 57.1 | 15.9 / 19.2 | 8.8 / 4.1 | 6.8 |
| 8 | 32.8 | 32.3 | 187.4 | 12.0 / 28.4 | 56.7 / 11.0 | 15.2 |
| 32 | 78.2 | 69.7 | 1248.0 | 51.4 / 107.8 | 551.6 / 55.2 | 61.5 |

All three models regenerated and passed the fixture checks. The large mesh had 16,780 triangles. SQLite commit/read for 500 synthetic rows was 10.415/0.782 ms. Thumbnail processing took 71.755 ms and silent video extraction 263.788 ms. The benchmark used 4.844 process CPU seconds over 5.064 wall seconds and ended at 425 MiB resident. No sustained load, GPU throughput or memory leak conclusion follows from these measurements.

## Promotion and traceability

The release comparison covered 46 changed application paths before the historical documentation cleanup. After line-ending normalization, 45 matched the working installation. The public app.py keeps the dashboard URL configurable to exclude the private address. Do not replace an installed application with the portfolio. Freeze the candidate, review every diff and credential boundary, recheck the open advisory, repeat isolated validation, verify a separate restore and obtain deployment approval. Publication is a separate decision. After approval verify the exact remote revision before requesting independent rescans and comparing categories.

Commits include 08e41ff baseline, 8c2294e relay dependencies, 98bc559 TypeScript, 704eb46 fixture isolation, 7a3fe26 measurements, bfaee7e diagnostics, 1fd3e4e disposable verification, ee14861 geometry, 619baab evaluation, 6eb07e performance, 4b3311a browser and endpoint fixes, 134defe CI, 0c59e4a mesh intersections, a414b8b operating guidance and a7bd4b7 relay throttling. Use git log --oneline dad4824..HEAD and git diff --name-status dad4824 HEAD for the complete current inventory.

## Changed paths

- .env.example
- .github/ISSUE_TEMPLATE/engineering.md
- .github/ISSUE_TEMPLATE/regression.md
- .github/pull_request_template.md
- .github/workflows/verify.yml
- .gitignore
- CHANGELOG.md
- CONTRIBUTING.md
- README.md
- SECURITY.md
- docs/ASSESSMENT.md
- docs/ENGINEERING.md
- docs/EXECUTIVE.md
- outputs/device-master/photo_profiles.py
- outputs/device-master/references.py
- outputs/phase1/README.md
- outputs/phase2/PHASES-0-2-AUDIT.md
- outputs/phase2/client/main.ts
- outputs/phase2/tsconfig.json
- outputs/phase2/web/main.js
- outputs/phase3/app.py
- outputs/phase3/cloud/config.test.mjs
- outputs/phase3/cloud/lib/access.js
- outputs/phase3/cloud/lib/auth.js
- outputs/phase3/cloud/lib/config.mjs
- outputs/phase3/cloud/lib/crypto.js
- outputs/phase3/cloud/lib/quota.mjs
- outputs/phase3/cloud/package-lock.json
- outputs/phase3/cloud/package.json
- outputs/phase3/cloud/pages/api/auth/[...nextauth].js
- outputs/phase3/cloud/pages/api/bridge.js
- outputs/phase3/cloud/pages/api/view.js
- outputs/phase3/cloud/quota.test.mjs
- outputs/phase3/diagnostics.py
- outputs/phase3/evidence_units.py
- outputs/phase3/image_trial.py
- outputs/phase3/image_watch.py
- outputs/phase3/jobs.py
- outputs/phase3/phase3_store.py
- outputs/phase3/safe_images.py
- outputs/phase3/test_image_safety.py
- outputs/phase3/test_integration.py
- outputs/phase3/test_phase3.py
- outputs/phase3/visual_measurements.py
- outputs/phase5/project_groups.py
- outputs/phase5/test_project_groups.py
- outputs/tool-studio/fit_review.py
- outputs/tool-studio/print_review.py
- outputs/tool-studio/product_library.py
- outputs/tool-studio/qa/regression/test-right-angle-snaps.cjs
- outputs/tool-studio/studio_checks.py
- outputs/tool-studio/test_adapt_flow.py
- outputs/tool-studio/test_demo.py
- outputs/tool-studio/test_holder_design.py
- outputs/tool-studio/test_references.py
- outputs/tool-studio/test_tools.py
- outputs/tool-studio/tool_demo.py
- outputs/tool-studio/tool_jobs.py
- outputs/tool-studio/tool_reliability.py
- outputs/tool-studio/tool_visual.py
- outputs/tool-studio/web/tool.js
- pyproject.toml
- quality.ps1
- requirements-dev.txt
- requirements.txt
- tests/benchmark.py
- tests/evaluate.py
- tests/observations.json
- tests/portable.py
- tests/release_check.py
- tests/seed.py
- tests/test_diagnostics.py
- tests/test_evaluate.py
- tests/test_evidence.py
- tests/test_geometry.py
- tests/test_release.py
- verify.py
