# Visible CAD face selection

All canonical CAD faces are raycast targets, including flat faces on the housing and small raised features. Appearance meshes and labels do not intercept selection. The nearest canonical face provides the existing correction/protection descriptor. A separate amber, depth-tested overlay makes the selected face visible over the appearance model. New selections replace the overlay; changing revisions clears it. Selection survives state refreshes in the feature chooser. Preview faces can be highlighted; measurement picking requires the current model.

Validation: JavaScript syntax check passed. Browser clicks independently highlighted the battery top plate, side face, and small raised top feature. Geometry and saved revisions were not modified.

Ctrl-click (or Command-click) toggles individual faces in a highlighted set. Normal click replaces the set. Browser validation confirmed 1 -> 2 -> 1 selections with Ctrl-click and single-selection reset. This changes highlighting; existing correction/protection actions still use the active face.
