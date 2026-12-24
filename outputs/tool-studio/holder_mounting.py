"""Measured mounting reference for sliding battery holders (imported CAD units interpreted as mm)."""

SOURCE_STEP = '2cf4c62ad4bcd5ab52ffd751f08adc83dab07d952a3f6b5b0e8c2d42438c9e41'

def holder_interface_rule():
    return {
        'reference': 'Owner-confirmed working physical DeWalt battery and original hanger.',
        'holder_style_preferences': {
            'reference': 'Owner-approved Bauer holder preview with straight slopes above the rail tops. Use these proportions as a visual reference and size the next holder for its own battery.',
            'orientation': 'In the upright print orientation the battery enters from above. Extend the mounting plate toward the lower end of the battery and carry the lower screw pair with it.',
            'base': 'Give the holder a continuous full-width flat foot. Build thickness on the battery-facing side, supporting the rails and stops from below. Bring the lower front face flush across and up to the tops of both stops.',
            'shoulders': 'Keep the shoulders flat below the rail-top line. Use a small matching bevel at each upper front rail corner and a straight slope above the line into the thinner back plate. Preserve the inner guide lips.',
            'opening': 'Where strength, screw seats and guides permit, save filament with a flat-bottomed opening that narrows to a peak at the top in print orientation.',
            'fit_check': 'Recheck the target battery slide path, seating, latch and release clearance after shaping the exterior.'
        },
        'guides': 'Rails guide insertion and retaining lips support the battery on a wall or under a shelf.',
        'seat': 'Locate the stop and latch pocket from the seated target battery. The projecting latch drops into the deeper part of the stepped recess and blocks reverse sliding.',
        'release': 'Allow automatic engagement on insertion or insertion with the thumb button held and released. Provide thumb access and clearance for withdrawal with the latch retracted.',
        'transfer': 'Use the reference for function. Derive rail spacing, stop, latch location and pocket dimensions from the target interface. Flag missing target dimensions.',
        'verification': 'Review insertion, seated capture, and released withdrawal separately. A clear slide or a retaining lip alone cannot establish latch engagement. Mark unverified latch travel and strength explicitly.'
    }


def mounting_rule():
    return {
        'source': 'Original DeWalt battery hanger, measured from the imported mesh',
        'units': 'mm', 'count': 4, 'through_diameter': 6.0,
        'total_depth': 20.75, 'straight_depth': 14.75,
        'head_seat': 'tapered', 'head_opening_diameter': 9.7, 'head_seat_depth': 6.0,
        'source_center_spacing': [65.0, 55.0],
        'new_holder_spacing': 'variable',
        'placement': 'Choose hole centers for the new mounting footprint. Leave material around each seat and keep clear of the slide path. The source pitch is a measurement only.',
        'use': 'Keep the measured bore diameter, seat diameter and seat depth fixed for new holders using this screw. '
               'For other plate thicknesses run the shank through the plate and retain a supported head seat. '
               'Keep existing mounting patterns and hardware requirements when adapting another holder. '
               'Spacing and total depth describe the source. Physical fastener fit is unverified.'
    }

def mounting_protections(revision):
    """Protect measured hole walls and seats in the original holder coordinate frame."""
    if revision.get('assets', {}).get('model.step') != SOURCE_STEP:
        return []
    margin = mounting_rule()['head_opening_diameter'] / 2 + 1.0
    return [[x-margin,13.6182,z-margin,x+margin,34.3684,z+margin]
            for x in (-56.44,8.56) for z in (-17.538,37.462)]
