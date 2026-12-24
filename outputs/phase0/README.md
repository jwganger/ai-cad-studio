Phase 0 preparation is complete. Read PHASE-0-COMPLETION-REPORT.md and phase0-decisions.json. Previous checkpoint reports are historical. Phase 1 has not started.

# Phase 0 feasibility workspace

Start with PHASE-0-COMPLETION-REPORT.md. Phase 1 has not started. Current instruction is monitor visuals only; no print or printer transmission.

## Latest visual correction

Use DCB115-full-upper-preview.png and full-upper-results.json. These replace the band-only proposal with the full upper retaining sections, 2 mm thicker outward. Save/reopen, no-removal and manifold checks passed.

## Current passing evidence

- repaired-dcb-outward-results.json: explicit repaired-copy DCB115 edit, no removal, exact intended addition, STEP persistence, 3 mm regeneration and watertight STL.
- crescent-sewn-results.json and crescent-difference-results.json: localized, unapproved source repair. Review before baseline adoption.
- cleat-lock-results.json: actual cleat preservation and intentional hole-damage rejection.
- bosch-source-check.json, clasp-source-check.json and packout-plate-source-check.json: real source import/roundtrip/STL checks.
- packout-boundary-results.json: separate outer-footprint extraction, roundtrip and containment. Original slotted plate still fails direct STL; see packout-8435-source-check.json.
- slicer-observation.json: exact internal candidate opened at expected dimensions in Bambu Studio.
- test-results.json: six synthetic regressions; final-preservation-check.json: original/source hashes unchanged.
- source-evidence/: 56 preserved source evidence files, native archives and acquisition scripts. source-evidence-manifest.json contains hashes.
- feasibility-artifact-manifest.json: exact internal trial files and hashes. These are not approved print exports.

## Run from workspace

Use work/.venv/Scripts/python.exe with the chosen script:

1. outputs/phase0/probe.py --out work/probe-final
2. outputs/phase0/crescent_sewn_trial.py
3. outputs/phase0/crescent_difference_check.py
4. outputs/phase0/repaired_dcb_outward_trial.py
5. outputs/phase0/cleat_lock_trial.py
6. outputs/phase0/packout_boundary_trial.py

The real DCB115 trial takes several minutes. Source acquisition scripts require Fusion only for migration. Runtime trials use CadQuery/Open CASCADE independently. Requirements and the exact environment lock are included. Numeric thresholds are experiment tolerances, not manufacturing approval.

## Historical failures

run_checks.py and run-status.json preserve the earlier raw-import route, which fails; do not mistake those for the latest repaired/normalized path. dcb-outward-results.json is the old unrepaired failing trial. repaired-dcb-outward-legacy-meshing-results.json is the cached-tessellation failure. Full-hole reconstruction, generic healing and kernel replacement were rejected. Retained diagnostic files explain these decisions rather than silently overwriting failures with passes.

The current geometry proof is bounded. It does not establish arbitrary imports, browser selection, final strength/fit, application immutable versions, cloud backup or release acceptance. Dependent later-phase gates appear in INPUTS-AND-GATES.md.
