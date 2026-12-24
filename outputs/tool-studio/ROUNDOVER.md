# Edge selection and roundover

Select Edges in the viewer, click CAD boundary lines, Ctrl-click to add edges, and click selected edges to remove them. Build & Correct includes a radius field and Preview roundover. The current revision stays unchanged until Keep change; Reject change discards the proposal.

Edge identities come from the editable STEP topology and are scoped to the selected revision. Radius uses model coordinates, with the UI identifying unconfirmed scale. The isolated CAD worker applies a fillet only to the selected edges of their owning solids. Invalid radii, missing edges, invalid solids, and changes to protected faces are rejected. Procedural feature locks currently block publishing a fillet preview because their feature history cannot be carried into the resulting imported solid without ambiguity. Face locks are supported.

The resulting revision contains editable STEP geometry, validated STL, a view, validation report, and a saved fillet recipe. Its solid becomes the base for subsequent edits; the original feature history remains in previous immutable revisions. No AI call is needed.

Checks passed: single and multiple-edge solid fillets; volume change; stale edge rejection; excessive-radius rejection; protected-face rejection; STEP round-trip; dimensional/manifold STL validation; complete preview asset generation. A real 0.5-unit battery edge preview completed. Rejecting it left the original head d7bdf0e2a5224169a47d5d20088bfd3d unchanged. Browser selection and preview/Reject workflow verified. Local and hosted controls deployed.

Edge-picking repair: use Three.js ray/line intersections with a screen-sized click tolerance and a separate visible-surface check. Hover feedback is white, selection amber, and selection mode survives reloads. Browser verified angled top-plate edge selection, repeated-click deselection, and a second front edge. CAD generation is unchanged.
