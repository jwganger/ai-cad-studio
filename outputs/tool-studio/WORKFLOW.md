# Tool creation workflow

The Studio now connects references, existing solid edits, visual review, and measurement scaling.

- Sources: upload images/video/STEP/STL/PDF; attach direct HTTPS image/PDF/STEP links; confirm identity. PDF page selection is explicit. Confirmed images, sampled video frames, selected drawing pages, and processed reference meshes become AI evidence, not just links.
- Build: existing declarative solid generation now receives a rendered visual review and bounded follow-up correction attempts. Cached CAD-only retries do not trigger paid review calls.
- Plan this change: text or the existing voice-note transcript produces an edit description and bounded target. The viewer marks the target with an amber box before execution. Plan geometry is checked before execution; one plan repair is allowed for invalid transformed bounds.
- Build and check: supported STEP edits are boolean add/cut, bounded region translation/nonuniform resizing/rotation, profile slopes, and selected-edge fillets. No generated code is executed. Imported solids work without procedural feature history.
- Check model against references: model views are rendered from the actual generated geometry; the vision reviewer chooses the closest standard direction for each reference, reports visible discrepancies and uncertainty, and stores side-by-side evidence. This is approximate view matching, not calibrated photogrammetry or a dimensional accuracy score.
- Correction loop: at most two edit/review passes per planned correction. Later passes cannot expand the confirmed target. Invalid CAD, changed accepted corrections, or ambiguous targets stop processing. The result remains a keep/reject proposal; it is never automatically approved or printed.
- Scaling stays last: readings from images/video/drawings require contact/span confirmation; one span scales the model uniformly and other confirmed spans detect conflicting proportions. Accepted corrections follow uniform scaling.

Validation: geometric operation tests, target-bound rejection, mocked two-pass orchestration, existing 14 tool workflow tests, PDF page handling, and live battery reference review. Vision judgements are fallible; a successful software test does not establish replica accuracy or physical fit.
