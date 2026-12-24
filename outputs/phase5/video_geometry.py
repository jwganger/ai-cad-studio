"""Deterministic editable geometry from a bounded visual recipe."""
import sys,json
from pathlib import Path
import cadquery as cq
from geometry import check,mesh_view,vol,block,bounds

def dewalt_holder(r,shape):
    d=r['dimensions'];g=.8;t=3.;w=78.25;length=82.621664
    cx=d['body_width']/2;cy=d['body_depth']/2+r['top_offset_mm'][1]
    z=d['body_height']+d['top_height']+g;x0=cx-w/2;y0=cy-length/2
    plate=block([x0,y0,z],[x0+w,y0+length,z+t])
    # Nominal reference pattern inferred from four circular STL sections: 65 x 55.
    for x in [cx-32.5,cx+32.5]:
        for y in [cy-27.5,cy+27.5]:plate=plate.cut(cq.Solid.makeCylinder(3,t+2,cq.Vector(x,y,z-1)))
    opening_width=min(40,d['top_width']-10);half=opening_width/2
    points=[(cx-half,cy-24),(cx+half,cy-24),(cx+half,cy+10),(cx,cy+23),(cx-half,cy+10)]
    wire=cq.Wire.makePolygon([cq.Vector(x,y,z-1) for x,y in points],close=True)
    plate=plate.cut(cq.Solid.extrudeLinear(wire,[],cq.Vector(0,0,t+2)))
    # Separate open-ended latch access at the positive-Y end. Clearance proposal,
    # not a reconstruction or claim of latch engagement.
    latch=block([cx-10,cy+10,z-1],[cx+10,y0+length+1,z+t+1]);plate=plate.cut(latch)
    lo=d['body_height']+g;ix=cx+r['top_offset_mm'][0];iw=d['top_width']
    for xa,xb in [(ix-iw/2-g-t,ix-iw/2-g),(ix+iw/2+g,ix+iw/2+g+t)]:
        plate=plate.fuse(block([xa,y0,lo],[xb,y0+length,z+1]))
    holder=plate.clean();collision=vol(holder.intersect(shape))
    # Translation in Y leaves every cross-section inside this conservative prism.
    b=bounds(shape);sweep=block([ix-iw/2,b[1]-length,d['body_height']],[ix+iw/2,b[4]+length,b[5]])
    obstruction=vol(holder.intersect(sweep));latch_remaining=vol(holder.intersect(latch))
    if max(collision,obstruction,latch_remaining)>.001:raise ValueError('Holder blocks the battery, sliding path or latch opening')
    return holder,{'battery_collision_mm3':collision,'removal_collision_mm3':obstruction,'latch_opening_obstruction_mm3':latch_remaining}, {'style':'DeWalt Battery Hanger','reference':r['holder_style'],'mounting_pattern_mm':[65,55],'hole_diameter_mm':6,'plate_mm':[w,length,t],'side_clearance_mm':g,'latch_access_width_mm':20,'retention':'Side guides only; mating lips and latch engagement unresolved. Reference pattern is nominal mesh-derived, not a locked standard.'}

def build(r,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);d=r['dimensions'];w=d['body_width'];l=d['body_depth'];h=d['body_height'];c=min(r['corner_mm'],w*.2,l*.2)
    if c>.01:
        wire=cq.Wire.makePolygon([cq.Vector(x,y,0) for x,y in [(c,0),(w-c,0),(w,c),(w,l-c),(w-c,l),(c,l),(0,l-c),(0,c)]],close=True);body=cq.Solid.extrudeLinear(wire,[],cq.Vector(0,0,h))
    else:body=cq.Solid.makeBox(w,l,h)
    ox,oy=r['top_offset_mm'];x=(w-d['top_width'])/2+ox;y=(l-d['top_depth'])/2+oy
    top=cq.Solid.makeBox(d['top_width'],d['top_depth'],d['top_height']+.1,cq.Vector(x,y,h-.1));shape=body.fuse(top).clean()
    if len(shape.Solids())!=1 or not shape.isValid():raise ValueError('Inferred upper interface does not connect to the housing')
    button=None
    if r.get('housing_profile'):
        from battery_contours import build as contours
        shape,body,top,button=contours(r)
    record=check(shape,out,'model',False);view=mesh_view(shape,record['step_hash']);view['bounds']=record['bounds'];view['inferred']=True;view['feature_regions']={'main housing':mesh_view(body,'housing'),'upper interface envelope':mesh_view(top,'upper')}
    if button is not None:
        view['appearance_regions']=[{'name':'housing','color':0x34373a,'view':mesh_view(body,'housing')},{'name':'upper deck','color':0x26292b,'view':mesh_view(top,'deck')},{'name':'release button (estimated)','color':0xce272f,'view':mesh_view(button,'button')}]
    if r.get('housing_profile',{}).get('visual_details'):
        # Labels are display artwork; solid features remain in STEP/STL.
        total=d['body_height']+d['top_height'];zz=lambda v:(690-v)*total/355;yy=lambda u:(967-u)*l/910
        view['visual_labels']=[{'kind':'bauer_side','corners':[[x,ya,zz(631)],[x,yb,zz(631)],[x,yb,zz(544)],[x,ya,zz(544)]]} for x,ya,yb in [(-.025,yy(427),yy(846)),(w+.025,yy(846),yy(427))]]
        view['visual_labels'].append({'kind':'charge_indicator','corners':[[w*.70,l+.025,zz(624)],[w*.30,l+.025,zz(624)],[w*.30,l+.025,zz(577)],[w*.70,l+.025,zz(577)]]})
    # Cradle is only a proposal. These are disclosed design choices, not asserted
    # measurements or global standards; mating rails and holes are never invented.
    g=.6;t=3.;support=min(h*.35,25);floor=cq.Solid.makeBox(w+2*(g+t),l+2*(g+t),t,cq.Vector(-g-t,-g-t,-t-g))
    outer=cq.Solid.makeBox(w+2*(g+t),l+2*(g+t),support+t,cq.Vector(-g-t,-g-t,-t-g));inner=cq.Solid.makeBox(w+2*g,l+2*g,support+2,cq.Vector(-g,-g,-g));cradle=outer.cut(inner)
    # Lower the front for grasping; keep side and rear support. No hidden latch.
    front=block([-g-t-1,-g-t-1,max(2,support*.30)],[w+g+t+1,g,support+2]);cradle=cradle.cut(front).clean()
    clearance=vol(cradle.intersect(shape));removal=shape.fuse(shape.translate((0,0,support)))
    # Bounding-envelope vertical sweep is conservative for the pictured shape.
    sb=record['bounds'];sweep=block(sb[:3],[sb[3],sb[4],sb[5]+support]);obstruction=vol(cradle.intersect(sweep))
    if clearance>.001 or obstruction>.001:raise ValueError(f'Cradle collides with the inferred battery/removal envelope: {clearance:.6f}/{obstruction:.6f} mm3; bounds={sb}')
    checks={'battery_collision_mm3':clearance,'removal_collision_mm3':obstruction};assumptions={'cradle_clearance_mm':g,'cradle_wall_mm':t,'mounting':'Unspecified: concept cradle has no mounting holes or rail/latch engagement'}
    if r.get('holder_style'):
        cradle,checks,assumptions=dewalt_holder(r,shape)
    cradle_record=check(cradle,out,'cradle',False);view['cradle']=mesh_view(cradle,cradle_record['step_hash'])
    report={'passed':True,'worker':'video-shape-v1','recipe':r,'source':record,'cradle':cradle_record,'checks':checks,'design_assumptions':assumptions,'accuracy':'STL agrees with the inferred CAD; this does not prove agreement with the physical battery','production_ready':False}
    (out/'view.json').write_text(json.dumps(view));(out/'report.json').write_text(json.dumps(report));return report
if __name__=='__main__':
    try:build(json.loads(Path(sys.argv[1]).read_text()),Path(sys.argv[2]))
    except Exception as e:Path(sys.argv[2],'failure.json').write_text(json.dumps({'error':str(e)}));raise
