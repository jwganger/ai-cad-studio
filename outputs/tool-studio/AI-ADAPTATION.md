# AI accessory adaptation

In an accessory project, choose **Adapt with AI** in the viewer toolbar, optionally describe the desired change, then choose **Design holder automatically**. **Analyze connection first** saves the functional interpretation without editing geometry. The original import can be used directly. Review any other pending proposal first.

## Functional holder design

The default path uses the versioned `sliding-holder-v1` recipe, implemented in `tool_design.py`, `tool_holder_template.py`, and `tool_design_geometry.py`. It supports straight parallel rails, inward retaining lips and a rigid seating stop. Other connections remain explicitly unsupported until a suitable family is implemented.

AI identifies backing, guides, stop, battery interface and release access from supplied face IDs and the working-pair video. The server checks face identity, confidence, guide ordering, and face normals against the proposed coordinate frame. It saves the explanation, parameter reasons, evidence identity and input fingerprint with the project. Uncertainty produces a report instead of invented geometry.

CadQuery generates walls, lips and a stop from named dimensions. Two approaches are compared: replacing individual guide regions (20% material-change limit) and rebuilding their combined fitting region (60% limit). Both retain the existing back and mounting regions and allow at most 0.5 model units of envelope expansion. The AI cannot relax these limits. Mount detection, saved protections, locked CAD faces, connected-solid checks, support probes, seated clearance, sampled insertion, transverse retention and a seating-stop test gate each result. A separate AI visual review follows. One bounded planning repair is allowed when both approaches fail.

The lowest changed-material fraction among passing candidates becomes a proposal. **Keep** stores geometry and placement together; **Reject** retains the baseline. The sidebar shows functional regions, dimension controls and candidate failures. Rebuilding edited dimensions uses the original baseline, validates the input fingerprint and reruns checks. Geometry, evidence, protections or scale changes require a fresh analysis when the fingerprint no longer matches. Snapshot recovery includes the design record.

A passing design also attempts to generate a connected, short cross-section of its rails and backing. The project-scoped `/api/tool_fit_test` endpoint serves a preview and STEP/STL downloads only for the active proposal or kept revision. Physical exports require confirmed battery scale. This coupon tests rail fit only, not the end stop, latch or load capacity. Coupon-generation failure is reported separately from full-model validation.

Run `outputs/tool-studio/check-workflow.ps1` for upload/storage, CAD, recovery, video, selection, movement, mating and functional-holder regression checks. The holder integration tests use actual CAD workers and storage with controlled AI responses; they do not establish the live AI's accuracy on an unseen battery.

## Previous local-edit workflow

**Previous local-edit workflow → Try primitive edits** retains the earlier bounded add/cut approach described below for comparison and compatibility.

The current implementation targets sliding battery holders. It uses the existing metered AI provider and local CadQuery worker; it does not require another CAD application.

## Narrated working-pair video

Use **Upload working-pair video** in Adapt with AI. The original pair (for example DeWalt battery plus DeWalt holder) is explicitly separate evidence from the target battery. Upload triggers transcription and a visual explanation, not a model edit. Studio saves the complete transcript, sampled frames and timestamps, and an explanation distinguishing spoken claims, visible evidence and uncertainty. Chat and adaptation receive bounded excerpts and timestamped pictures. Sampling does not establish continuous motion or exact hidden dimensions.

Successful transcription survives a later interpretation failure. Re-uploading identical video in the same project reuses completed analysis. Timeouts have no automatic paid retry. Silent videos use pictures only and show that limitation. Invalid speech timings are omitted or clipped while the raw transcript remains saved. Seven synthetic-media tests cover these paths, including the real decoder and storage with stubbed AI responses; these are not a claim of live speech-recognition accuracy or successful holder adaptation.

## Execution

1. Read immutable holder and linked battery STEP assets and render views.
2. Identify geometric faces and through-hole candidates. Fit circular loops, verify a through void, and preserve surrounding material through the holder depth.
3. Ask AI for feature roles, local editable/protected regions, an assembled pose, material probes, and up to two bounded add/cut candidates. No generated code is executed.
4. Check connected solid validity, locked faces/features, protected regions, total material change, outer envelope, specified material probes, seated clearance, sampled insertion, and transverse retention.
5. Export and validate STEP/STL; request a separate visual critique of passing candidates.
6. If none passes, allow one planning repair round. Otherwise select the least material change among passing candidates and save a preview.
7. Keep stores both the geometry and assembled pose. Reject retains the imported baseline and prior placement. The decision is included in later planning context.

The checks currently limit total added plus removed material to 20% and envelope expansion to 0.5 model units. The default clearance is 0.3 model units. Unconfirmed battery scale stays explicitly provisional. A candidate may be rejected rather than relaxing these bounds automatically.

## Limits

Insertion is sampled, not a continuous swept-volume proof. Material probes do not establish minimum thickness everywhere. Retention tests one nominated pull direction and does not verify elastic latch behavior, load capacity, print strength, or physical fit. AI feature interpretation and visual critique remain fallible. Human Keep does not mark physical verification.

Provider timeouts stop the job and preserve the model; they are not automatically retried. Existing budget accounting retains uncertain requests. Each job archives its plans, CAD checks, reports and provider receipts.

## Verification (2026-09-25)

- Synthetic CAD tests: valid local relief accepted; protected support and screw region damage, overlap, insufficient clearance and blocked insertion rejected; analytic bore detection and unknown face rejection checked.
- Worker integration with stubbed AI and real CAD: preview generation/export, API progress, Keep/Reject geometry and pose persistence, and provider failure preservation passed.
- Existing browser tab: Adapt with AI opens the controls in the second toolbar row without moving the viewer.
- Real holder/battery CAD analysis exercised. A live provider trial timed out before producing a plan; no successful autonomous adaptation of that pair is claimed by this verification.
