# Reference material search

Added Find Reference Materials under Sources. Searches photos, CAD files, engineering drawings, interface drawings, manuals/exploded diagrams, scans/STLs, and compatible accessory models. Results are saved with project identity in immutable tool-state events; no geometry is changed. Expandable categories include direct web search links and source/model/verification labels. Existing photo discovery and STEP/STL import remain available.

Validation: two automated tests passed (all categories, identity guard, unsafe URLs, unrelated result filtering, provider failure fallback). Browser search completed and results persisted; unrelated Bauer hockey results were rejected. Current live provider returned no exact-model candidates across the seven categories, so the UI correctly reports zero rather than presenting irrelevant results. Existing saved manufacturer photos remain available. Hosted deployment and six authenticated integration checks passed.

Scope: discovery links for drawings/manuals, not automatic PDF-to-CAD conversion. Dimensional authority and physical fit are not inferred from search results.
