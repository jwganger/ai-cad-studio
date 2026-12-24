"""Editable, source-referenced exterior contours. No verified mating interfaces."""
import math
import cadquery as cq

def wire(x,y,w,l,z,r):
    poly=cq.Wire.makePolygon([cq.Vector(x,y,z),cq.Vector(x+w,y,z),cq.Vector(x+w,y+l,z),cq.Vector(x,y+l,z)],close=True)
    return poly.fillet2D(r,poly.Vertices())

def prism(x,y,w,l,z,h,r):
    return cq.Solid.extrudeLinear(wire(x,y,w,l,z,r),[],cq.Vector(0,0,h))

def build(r):
    if r.get('housing_profile',{}).get('kind')=='photo_landmark_case':
        from photo_battery import build as photo_build
        return photo_build(r)
    d=r['dimensions'];w=d['body_width'];l=d['body_depth'];h=d['body_height'];tw=d['top_width'];tl=d['top_depth'];th=d['top_height'];p=r['housing_profile']
    if p.get('kind')!='rounded_tapered_case':raise ValueError('Unsupported contour profile')
    if any(not math.isfinite(v) or not 1<=v<=350 for v in d.values()):raise ValueError('Invalid battery dimensions')
    levels=p['sections']
    if len(levels)<2 or len(levels)>8 or levels[0]['z']!=0 or levels[-1]['z']!=1:raise ValueError('Full-height exterior sections are required')
    wires=[];last=-1
    for s in levels:
        z=s['z'];ix=s['inset_x'];iy=s['inset_y'];rad=s['radius']
        if not all(type(v) in (float,int) and math.isfinite(v) for v in [z,ix,iy,rad]) or not last<z<=1 or not 0<=ix<=.15 or not 0<=iy<=.15 or not .01<=rad<=.2:raise ValueError('Invalid exterior cross section')
        last=z;wires.append(wire(w*ix,l*iy,w*(1-2*ix),l*(1-2*iy),h*z,w*rad))
    body=cq.Solid.makeLoft(wires,ruled=True)
    ox,oy=r['top_offset_mm'];x=(w-tw)/2+ox;y=(l-tl)/2+oy
    # Broad lower neck, thin overhanging slide deck and a visible front release
    # form. Proportions are disclosed visual estimates, not mating dimensions.
    neck=prism(x+tw*.07,y,tw*.86,tl,h-.1,th*.53+.1,min(2,tw*.03))
    deck=prism(x,y,tw,tl,h+th*.48,th*.30,min(2,tw*.03))
    # Recesses visible at the terminal end, represented as a conservative open
    # pocket. Contacts and exact terminal pitches are deliberately unresolved.
    pocket=prism(x+tw*.16,y-.2,tw*.68,tl*.13,h+th*.61,th*.2,min(1,tw*.015))
    top=neck.fuse(deck).cut(pocket).clean()
    button=prism(x+tw*.15,y+tl*.73,tw*.7,tl*.23,h+th*.48,th*.40,min(2,tw*.03))
    tab=prism(x+tw*.30,y+tl*.70,tw*.40,tl*.045,h+th*.70,th*.30,min(.5,tw*.006))
    button=button.fuse(tab).clean();top=top.cut(button).clean()
    shape=body.fuse(top).fuse(button).clean()
    if not shape.isValid() or len(shape.Solids())!=1:raise ValueError('Exterior contours must form one connected solid')
    return shape,body,top,button
