"""Ground spoken values in visible caliper contacts, never in prompt examples."""
from evidence_units import grounded
PROMPT_VERSION="contacts-2"
from provider import schema,MEASURE_SCHEMA,validate

SCHEMA=schema({**MEASURE_SCHEMA['properties'],'subject':{'type':'string'},'measurements':{'type':'array','maxItems':12,'items':schema({
    **MEASURE_SCHEMA['properties']['measurements']['items']['properties'],
    'frame_seconds':{'type':'number'},
    'contacts':{'type':'string'},
    'certainty':{'type':'string','enum':['visible','uncertain']}
})}})

def prompt(transcript,frames,kind):
    return {'prompt_version':PROMPT_VERSION,'task': 'Quote one complete reading with units. Convert inches and cm to mm. ' 'Inspect the attached video frames to identify WHAT each caliper reading measures. '
        'Use jaw contact locations, part orientation and frame timing to propose a short physical region and dimension. '
        'Do not require the speaker to name a feature that is visible. Describe both measured endpoints in contacts, '
        'and cite the supporting frame_seconds from frame_times. Speech segments may span silence; compare all nearby frames. '
        'Return exactly one observation per spoken reading, selecting the clearest stable frame, not a second observation for a transitional moving-caliper frame. '
        'Describe axes relative to the physical part, not screen left/right. Identify upper interfaces separately from the main body. '
        'Identify the physical object in subject using visible evidence; the project name is not proof of object identity. '
        'A battery interface, latch or terminal platform is not the entire battery. Name the measured span by its actual endpoints. '
        'Never call a span overall length or overall width unless both jaws demonstrably contact the outermost ends of the whole object on that axis. '
        'When contact faces are hidden, retain the best feature proposal but mark uncertain instead of overstating precision. '
        'The exact spoken value outranks any display reading. Never derive precise millimetres from pixels. '
        'Use certainty visible only when the contacts establish the measured feature; otherwise use uncertain, explain '
        'what is hidden and ask one targeted question about that specific observation. Do not merge different locations '
        'just because their values are similar. Use concise region and dimension names of at most 100 characters. '
        'For audio-only evidence use frame_seconds -1 and uncertain unless the speech identifies the feature. '
        'intent must be an exact excerpt of an explicit requested modification in the transcript, or empty. '
        'Measurement readings alone are not edit requests. question is empty when no clarification is needed. '
        'All associations are proposals for owner review, not approved CAD dimensions.',
        'capture_kind':kind,'segments':transcript.get('segments',[]),
        'frame_times':[f['seconds'] for f in frames]}

def check(answer,transcript,frames,duration):
    validate(answer,SCHEMA)
    segments=transcript.get('segments',[])
    text=' '.join(s['text'] for s in segments)
    if answer['intent'] and answer['intent'].lower() not in text.lower():
        raise ValueError('Edit request is not grounded in the recording')
    if any(m['certainty']=='uncertain' for m in answer['measurements']) and not answer['question'].strip():
        raise ValueError('Uncertain contact evidence requires a targeted clarification')
    times={f['seconds'] for f in frames}
    seen=set()
    for m in answer['measurements']:
        if m['source']=='visual' and not frames:raise ValueError('Visual reading needs a frame')
        if not 0<=m['seconds']<=duration:raise ValueError('Invalid measurement timestamp')
        if not 0<m['value_mm']<=10000:raise ValueError('Invalid measurement value')
        if any(not m[k].strip() or len(m[k])>100 for k in ['dimension','region']):raise ValueError('Invalid feature description')
        if frames and m['frame_seconds'] not in times:raise ValueError('Measurement cites a missing video frame')
        if not frames and m['frame_seconds']!=-1:raise ValueError('Audio evidence cannot cite a video frame')
        if m['certainty']=='visible' and (not frames or not m['contacts'].strip()):raise ValueError('Visible association needs contact evidence')
        if m['source']=='spoken':
            quote=m['quotation'].strip()
            matching=[s for s in segments if quote and quote.lower() in s['text'].lower() and s['start']-2<=m['seconds']<=s['end']+2]
            if not matching:raise ValueError('Spoken measurement has no matching transcript evidence')
            key=(matching[0]['start'],m['value_mm'],quote.lower())
            if key in seen:raise ValueError('One spoken reading was assigned to multiple observations')
            seen.add(key)
            if not any(grounded(seg['text'],quote,m['value_mm']) for seg in matching):raise ValueError('Spoken value does not match its quotation')
            if frames and not any(s['start']-2<=m['frame_seconds']<=s['end']+2 for s in matching):raise ValueError('Frame is outside the spoken observation')
