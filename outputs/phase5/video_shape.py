"""Bounded visual shape recipe: one metric anchor, inferred proportions, no generated code."""
import math,json
from provider import schema,validate
N={'type':'number'};T={'type':'string'}
PARAMS=['body_width','body_depth','body_height','top_width','top_depth','top_height']
SCHEMA=schema({'subject':T,'summary':T,'anchor_index':N,'anchor_parameter':{'type':'string','enum':PARAMS},'anchor_explanation':T,
 'ratios':schema({k:N for k in PARAMS}),
 'body_corner_ratio':N,'top_offset_x_ratio':N,'top_offset_y_ratio':N,
 'evidence':{'type':'array','maxItems':6,'items':schema({'parameter':{'type':'string','enum':PARAMS},'frame_seconds':N,'visible_basis':T,'uncertainty_fraction':N})},
 'unknowns':{'type':'array','maxItems':5,'items':T},'question':T})

def prompt(anchors,frames,transcript,request):
    return {'task':'Infer an editable, approximate physical battery shape from MULTIPLE video views. Do not merely extract measurements or demand every dimension. Use ONE reliable spoken/typed span as a metric scale anchor; infer other visible proportions. All ratios are relative to main body width=1. Estimate main housing width/depth/height, upper interface width/depth/height, body corner truncation, upper-interface X/Y offset. X=body transverse width, Y=front-to-back toward latch, Z=bottom-to-top. Choose the measured span with the clearest visible endpoints. Do not confuse upper interface spans with overall body spans. Prefer a visible main-body width reading over obscured interface readings. An uncertain reading can only support a provisional model, never a proven fit. Cite a supplied frame for EVERY dimension and give realistic fractional uncertainty, at least .05 for inferred visible dimensions, at least .20 for hidden dimensions. Do not invent rail grooves, terminal spacing, latch engagement, mounting holes or mating tolerances. Represent the upper interface as an approximate envelope; list unavailable functional details in unknowns. Do not ask for dimensions already visibly inferable. Ask at most ONE targeted question only if a hidden or ambiguous feature materially affects the requested function; otherwise empty question. The source project name is not evidence of the object identity. The output is a reviewable hypothesis, not a photogrammetric scan or physical verification. Return concise descriptions. No code.',
      'request':request,'recorded_spans':anchors,'frame_times':[f['seconds'] for f in frames],'transcript':transcript.get('text','')[:3000]}

def recipe(answer,anchors,frames):
    validate(answer,SCHEMA)
    i=answer['anchor_index']
    if type(i) not in (int,float) or int(i)!=i or not 0<=i<len(anchors):raise ValueError('Visual model cited an unavailable scale measurement')
    anchor=anchors[int(i)];ratios=answer['ratios']
    if abs(ratios['body_width']-1)>1e-6:raise ValueError('Proportions must share the body-width reference')
    for k,v in ratios.items():
        if not math.isfinite(v) or not .03<=v<=5:raise ValueError('Unreliable inferred proportion: '+k)
    scale=anchor['value_mm']/ratios[answer['anchor_parameter']];dims={k:round(v*scale,5) for k,v in ratios.items()}
    if any(not 1<=v<=350 for v in dims.values()):raise ValueError('Estimated geometry is outside the supported battery size range')
    # Preserve the measured value exactly, never an AI-rounded substitute.
    dims[answer['anchor_parameter']]=anchor['value_mm']
    if dims['top_width']>dims['body_width']*1.5 or dims['top_depth']>dims['body_depth']*1.5:raise ValueError('Upper-interface proportions need another view')
    if not 0<=answer['body_corner_ratio']<=.2 or abs(answer['top_offset_x_ratio'])>.5 or abs(answer['top_offset_y_ratio'])>.5:raise ValueError('Unsupported inferred corner or offset')
    times={f['seconds'] for f in frames};seen=set();evidence=[]
    for e in answer['evidence']:
        if e['parameter'] in seen or e['frame_seconds'] not in times or not e['visible_basis'].strip():raise ValueError('Inferred dimension lacks unique video evidence')
        seen.add(e['parameter']);u=e['uncertainty_fraction']
        minimum=0 if e['parameter']==answer['anchor_parameter'] else .05
        if not minimum<=u<=1:raise ValueError('Image-derived uncertainty cannot be suppressed')
        value=dims[e['parameter']];evidence.append({**e,'value_mm':value,'range_mm':[round(value*(1-u),2),round(value*(1+u),2)],'authority':'scale anchor, association requires review' if e['parameter']==answer['anchor_parameter'] else 'inferred from video; not measured'})
    if seen!=set(PARAMS):raise ValueError('Every shape dimension requires a cited view and uncertainty')
    return {'schema':1,'dimensions':dims,'corner_mm':answer['body_corner_ratio']*scale,'top_offset_mm':[answer['top_offset_x_ratio']*scale,answer['top_offset_y_ratio']*scale],'anchor':anchor,'anchor_parameter':answer['anchor_parameter'],'anchor_explanation':answer['anchor_explanation'],'evidence':evidence,'unknowns':answer['unknowns'],'question':answer['question'],'subject':answer['subject'],'summary':answer['summary'],'status':'inferred proposal, not physically verified'}
