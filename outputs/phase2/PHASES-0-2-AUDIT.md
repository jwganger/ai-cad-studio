# Phases 0–2: requirements and recovery audit

## Result

**Both requested checks are complete. The Phase 0–2 software exit gates pass. Ready to start Phase 3 when requested.** No printing or printer transmission occurred. Physical tests are deferred until the whole build is complete, as directed; they remain mandatory before a physical product is promoted for production.

This audit uses the handoff’s **Section 16 phase definitions and exit gates**. It does not equate finishing Phase 2 with implementing every requirement of the final V1 product.

## 1. Latest cloud backup

Downloaded `20260916T223825Z-0501dd5294cf44fbb5d18553ea64a020.zip` through the signed-in OneDrive website, independently of the local synced folder. The 239,743,746-byte download matched SHA-256 `948a5c9602730d6f1ee1af60c57ac676b4972d94526ebd1dba52952d55ff3473`.

Extracted and restored it into a new local store. Verified the manifest, SQLite integrity, content-addressed assets, all 675 library records and every compared design table, including Phase 2 proposals, decisions, stages, test results, promotions, exports and jobs. No production approval was present or fabricated. Backup-run bookkeeping is intentionally excluded from design-table equality because verification itself updates that bookkeeping. The live store was not replaced.

The recovery evidence is private and excluded from this portfolio.

## 2. Requirements checked against implementation and evidence

| Phase / requirement | Evidence and result |
| --- | --- |
| 0: Inventory representative assets, computer and printer | Preserved catalog inventory, source manifests, printer constraints and test expectations are recorded. Original source hashes remain valid. |
| 0: Document standards without inventing physical values | Source-derived standards register identifies dimensions/provenance and explicitly leaves unconfirmed tolerances and physical approval unresolved. |
| 0: Prove editable import/edit architecture | Real DCB115 full-upper outward edit, STEP round trip, imported battery/clasp sources, cleat lock/negative control and Packout boundary evidence remain valid. All 17 preservation checks pass. |
| 0: Decide phone and snapshot architecture | Home-Wi-Fi iPhone scope and host-running assumption recorded; live SQLite kept outside OneDrive; immutable snapshots used. Phase 1 superseded the initial Graph transport choice with the existing OneDrive desktop connection. |
| 1: Preserve originals, parent branches and immutable versions | Store triggers, source hashes, parent links, stale-write rejection and rollback tests pass. Library originals are not edited by the charger workflow. |
| 1: Standards, overrides and historical bindings | Explicit standard versions, owner confirmation, project-only overrides and no silent migration are covered by regression tests. Later geometry adaptation must continue to enforce these bindings. |
| 1: Library and pending review | Catalog remains archived with pending review; imports do not automatically redesign or declare files physically proven. |
| 1: Milestones, running logs and pins | Manual milestones, immutable version retention and editable annotations pass. Routine saves do not create milestone numbers. |
| 1: Backup, restore and visible failure behavior | All 32 Phase 1 tests pass, including failed/incomplete snapshots, retention, leases and backup-only countdown. Daily task remains installed. Independent cloud recovery now includes Phase 2 records. |
| 2 / UX01–UX06: Model, selection and visual approval | Real editable solid rendered; direct face and semantic-region selection checked; System directs preserves the camera; one ghost overlay; exact candidate approval and unchanged geometry after rejection. Unsupported edits stop for clarification. |
| 2 / UX07–UX09: Ambiguity, jobs and resume | Ambiguous/unsupported requests fail closed; progress and cancellation retain accepted work; pending proposal survives restart; resume checklist and reminder mute verified. |
| 2 / VAL01–VAL03: Validation for the concrete edit | Valid single solid, protected-material preservation, addition allowance, round-trip difference, mesh checks, millimetre dimensions and build envelope verified. Known upper-transition weakness is flagged with a previewable reinforcement. Physical uncertainty remains explicit. |
| 2 / TEST01–TEST03: Minimum fit-stage output | Contact coupon comes from the exact saved design, has its own approval and export, and does not replace the full mount. Stage advancement remains explicit. |
| 2 / TEST04–TEST05: Feedback in the bounded workflow | Version/stage-specific pass/fail/not-run observations and notes are stored. Region-linked full-model feedback and the bounded reinforcement proposal are available. General AI interpretation of feedback and phone media belong to Phase 3. No physical pass was supplied. |
| 2 / VER01–VER04: Geometry and history retention | Editable STEP, original inputs, operation parameters, display mapping and STL retained by certificate dependencies; previous versions, notes, milestones, pins and rollback preserved. |
| 2 / EXP01–EXP04: Exact approved STL delivery | Named, separately approved STL; no silent different-file overwrite; units/settings/source/hash retained. Full edited mount and **actual approved exported fit coupon** both passed installed Bambu Studio import and geometry round-trip checks. |
| 2 / VAL04–VAL05: Production gate and prior proven version | Unrun/failed required results and absent owner approval block release. Exact-version checks, repeat approvals and retained prior production records pass. Newly found fit-result ordering gate is fixed and tested. |

## Gaps found and closed

1. **Cloud proof was missing for the latest archive.** Independent download and clean restore now pass.
2. **Bambu evidence covered the full mount but not the actual approved coupon export.** The exact exported coupon now passes: one mesh, 88,300 triangles, approximately 35.086174 × 29.696236 × 15.656475 mm, with less than 0.000001 mm extent difference after Bambu import/re-export. Export hash and stage/version record were cross-checked. No printing or slicing occurred.
3. **An old successful coupon could mask a newer failed coupon at stage advancement.** Advancement now uses the latest result across the version’s coupons. A newer failure or unrun result blocks advancement; a later failure also blocks production export. Prior promotion records remain intact. Two regression tests were added.

Validation after fixes: **32 Phase 1 tests + 10 Phase 2 tests passed**, all 17 Phase 0 preservation checks passed, cloud recovery passed, both Bambu imports passed. The corrected service was restarted on the existing local workspace without active jobs or alteration of accepted designs.

## Explicit boundaries before Phase 3

- Physical fit, strength, clasp durability and real device/control/cord access remain **deferred by owner**, not passed or silently waived. No action is needed from the owner now.
- The current CAD proof is the specified DCB115 workflow. It is not a claim of arbitrary CAD editing, universally reliable imports or all final V1 workflows.
- Broad manufacturing analysis in VAL02/RULE02–RULE06—such as general minimum-feature/overhang analysis, measured whole-device keep-clear volumes and validated orientation/load assumptions—is not certified by the bounded geometric checks. Measurement acquisition and richer proposal interpretation come in Phase 3; broader product geometry and final hardening remain later-phase work. Preserve these requirements in the final V1 acceptance checklist. No universal physical thresholds were invented to make an early phase appear complete.
- Adaptation, feature blending, variants and product families remain Phase 4. Packout inserts, splitting and final hardening remain Phase 5.
- Existing OneDrive sync handles transport. Each future snapshot must still earn its own remote-verification status; this proof applies to the archive identified above.

**No failed Phase 0–2 software exit gate remains. Phase 3 has not started.**
