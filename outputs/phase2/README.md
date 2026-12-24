# Design Studio — Phase 2

Open **Start Design Studio.ps1**, then use the local workspace at http://127.0.0.1:8767.

1. Name a project. Review the DCB115 working base before accepting it.
2. Click either upper section or **Select both complete upper sections**. Describe the outward thickness in millimetres, then preview.
3. Review one ghost overlay. Approve saves that exact solid; reject leaves the saved design unchanged.
4. Preview and approve the minimum contact coupon. Approve its STL export separately. No action starts printing.
5. Physical results remain **Not run** until you enter actual observations. A passed coupon and your stage approval unlock full-mount test output. Required full-mount results and your final approval unlock production output.

This phase supports the proven DCB115 full-upper outward reinforcement, up to 4 mm cumulative, using a local bounded command interpreter. Unsupported or ambiguous edits ask for clarification. General AI routing and phone capture belong to Phase 3. The source includes an explicitly disclosed repair; neither its fit nor strength is certified.

Saved STEP solids, source bytes, parameters, face-linked display geometry, proposals, decisions and tests use the Phase 1 content-addressed record and backup system. Closing the browser does not lose accepted work or pending proposals. Old production versions remain available.

Developer checks:

```powershell
./work/.venv/Scripts/python.exe outputs/phase2/test_workflow.py
$env:PYTHONPATH = (Resolve-Path outputs/phase1).Path
./work/.venv/Scripts/python.exe -m unittest discover -s outputs/phase1/tests -v
# From outputs/phase2:
npx.cmd tsc --project tsconfig.json
```

All synthetic test approvals/results live under `work/phase2-tests-*` or `work/phase2-browser-test`, separate from the owner's live record. They are never physical test evidence.
