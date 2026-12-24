"""Owner-approved engraving rules shared by Studio design planners and reviewers."""

ENGRAVING_STANDARD = {
    'scope': 'Every finished product designed in Studio',
    'operation': 'engrave',
    'depth_mm': 0.65,
    'maker_mark': 'AI CAD Studio',
    'compatibility_label': {
        'prefix': 'For',
        'prefix_smaller_than_brand': True,
        'prefix_rotation_degrees': 20,
        'brand_rotation_degrees': 0,
        'brand_source': 'The target tool the finished product fits. Ignore the donor holder brand. If the target brand is unknown, ask before lettering.',
    },
    'placement': 'Use visible exterior surfaces with clearance from mating features, fasteners and thin walls. Preserve equivalent existing engraving. Check both marks before calling the product finished.',
}
