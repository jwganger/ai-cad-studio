"""Editable solid features from reviewed photo landmarks and owner scale.

Pixel landmarks retain their source coordinates. Depths hidden in the photos
remain estimates; this construction is not a verified mating interface.
"""
import math
import cadquery as cq
from battery_contours import prism


def side_prism(points, x, width, length, height, calibration):
    left, right, top, bottom = calibration
    vertices = [cq.Vector(x, (right-u)*length/(right-left),
                          (bottom-v)*height/(bottom-top)) for u,v in points]
    wire = cq.Wire.makePolygon(vertices, close=True)
    return cq.Solid.extrudeLinear(wire, [], cq.Vector(width,0,0))


def build(recipe):
    d=recipe['dimensions'];p=recipe['housing_profile'];f=p['features']
    w=d['body_width'];length=d['body_depth'];height=d['body_height']+d['top_height']
    if any(not math.isfinite(v) or not 1<=v<=350 for v in d.values()):
        raise ValueError('Invalid battery dimensions')
    calibration=p['side_calibration_px'];left,right,top,bottom=calibration
    if not all(math.isfinite(v) for v in calibration) or right<=left or bottom<=top:
        raise ValueError('Invalid photo calibration span')
    for name in ['body_outline_px','cowl_outline_px','catch_outline_px']:
        points=p[name]
        if len(points)<3 or len(points)>100 or any(len(q)!=2 or not all(math.isfinite(v) for v in q) or not left<=q[0]<=right or not top<=q[1]<=bottom for q in points):
            raise ValueError('Invalid source outline')
    if any(not math.isfinite(v) or not 0<v<=max(w,length) for v in f.values()):
        raise ValueError('Invalid photo feature dimension')
    def y(u):return (right-u)*length/(right-left)
    def z(v):return (bottom-v)*height/(bottom-top)
    def box(xa,xb,ya,yb,za,zb):
        return cq.Solid.makeBox(xb-xa,yb-ya,zb-za,cq.Vector(xa,ya,za))
    # The broad housing follows the side outline, clipped by its rounded plan.
    body=side_prism(p['body_outline_px'],0,w,length,height,calibration)
    plan=prism(0,0,w,length,0,height,p['plan_corner_mm'])
    body=body.intersect(plan).clean()
    if p.get('shoulder_edge_px'):
        # The photo's dipped line is the outer edge of a bevel, not a dip
        # through the full housing roof. Preserve the inner roof height.
        depth=p['shoulder_bevel_mm'];sections=p['shoulder_edge_px']
        for outer_x,inner_x in [(-.1,depth),(w+.1,w-depth)]:
            wires=[]
            for u,v in sections:
                pts=[cq.Vector(outer_x,y(u),z(v)),cq.Vector(inner_x,y(u),z(440)),cq.Vector(inner_x,y(u),height+1),cq.Vector(outer_x,y(u),height+1)]
                wires.append(cq.Wire.makePolygon(pts,close=True))
            body=body.cut(cq.Solid.makeLoft(wires,ruled=True)).clean()
    # Raised front cowl is visibly wider than the slide deck, with a sloping
    # rear shoulder. Its side profile is traced independently from the housing.
    cw=f['cowl_width_mm'];cx=(w-cw)/2
    cowl=side_prism(p['cowl_outline_px'],cx,cw,length,height,calibration)
    # Front thumb recess and the larger release paddle, not a square cap.
    bw=f['button_width_mm'];bx=(w-bw)/2
    pocket=prism(bx-1,y(172),bw+2,y(59)-y(172),z(423),z(354)-z(423),2)
    cowl=cowl.cut(pocket).clean()
    button=prism(bx,y(168),bw,y(65)-y(168),z(424),z(379)-z(424),2)
    recess=prism(bx+3,y(148),bw-6,y(77)-y(148),z(389),z(366)-z(389),1.5)
    button=button.cut(recess)
    if p.get('multi_view_details'):
        # Six molded thumb ribs, in two groups, visible in the front close-up.
        for xx in [bx+4,bx+bw/2+1.5]:
            for u in [94,113,132]:
                rib=prism(xx,y(u),bw/2-5.5,1.1,z(389)-.15,.7,.45)
                button=button.fuse(rib)
    if p.get('sloped_release_button'):
        # Follow the descending front cowl profile in the side reference.
        # Apply the same slope to the pocket, paddle and its molded grip ribs.
        slope=p['sloped_release_button']['rise_per_mm'];lift=p['sloped_release_button']['rear_lift_mm']
        if not -.8<slope<0 or not 0<=lift<=4:raise ValueError('Invalid release-button slope')
        transform=cq.Matrix([[1,0,0,0],[0,1,0,0],[0,slope,1,lift-slope*y(168)],[0,0,0,1]])
        button=button.transformGeometry(transform).clean()
        cavity=prism(bx-.5,y(169),bw+1,y(63)-y(169),z(424)+.2,12,2).transformGeometry(transform)
        cowl=cowl.cut(cavity).clean();body=body.cut(cavity).clean()
    # Slide geometry is located from the side view; its measured width and
    # provisional measured longitudinal span are preserved independently.
    tw=d['top_width'];tl=d['top_depth'];tx=(w-tw)/2;ty=y(784)
    neck=prism(tx+3,ty,tw-6,tl,z(442),z(385)-z(442),1)
    deck=prism(tx,ty,tw,tl,z(395),z(365)-z(395),1)
    upper=neck.fuse(deck)
    # Five open terminal slots, seen separately in the terminal-end photo.
    slot=f['terminal_slot_width_mm'];pitch=f['terminal_slot_pitch_mm']
    for i in range(5):
        sx=w/2+(i-2)*pitch-slot/2
        upper=upper.cut(box(sx,sx+slot,ty-.2,ty+f['terminal_slot_depth_mm'],z(440),height+1))
    # Lateral lead-in notches and under-deck relief are editable cuts.
    for xa,xb in [(tx-.2,tx+4),(tx+tw-4,tx+tw+.2)]:
        upper=upper.cut(box(xa,xb,ty-.2,ty+8,z(400),height+1))
    if p.get('rail_step_outline_px'):
        for xa in [tx-.1,tx+tw-p['rail_step_depth_mm']]:
            cut=side_prism(p['rail_step_outline_px'],xa,p['rail_step_depth_mm']+.1,length,height,calibration)
            upper=upper.cut(cut).clean()
    # Central raised catch, visibly separate from the front thumb paddle.
    catch=side_prism(p['catch_outline_px'],w/2-f['catch_width_mm']/2,
                     f['catch_width_mm'],length,height,calibration)
    button=button.fuse(catch)
    # Shallow case seam: preserve a connected internal core and red exterior.
    seam_z=z(594);seam_h=z(577)-seam_z
    outer=prism(-.1,-.1,w+.2,length+.2,seam_z,seam_h,p['plan_corner_mm'])
    inner=prism(1.2,1.2,w-2.4,length-2.4,seam_z-.1,seam_h+.2,max(1,p['plan_corner_mm']-1.2))
    seam=body.intersect(outer.cut(inner))
    black=body.cut(seam).fuse(cowl).clean()
    red=button.fuse(seam).clean()
    if p.get('visual_details'):
        # Side panel extent and seam levels come from the same side photograph.
        # Shallow recess depth is a visual modeling choice, not a fit dimension.
        for xa,xb in [(0,1.1),(w-1.1,w)]:
            panel=body.intersect(box(xa,xb,y(860),y(178),z(643),z(530)))
            label=box(xa-.01,xb+.01,y(846),y(427),z(631),z(544))
            panel=panel.cut(label)
            for u in range(218,315,9):
                panel=panel.cut(box(xa-.01,xb+.01,y(u+3),y(u),z(615),z(559)))
            black=black.cut(panel)
            red=red.fuse(panel)
            # Molded feet/ribs below the seam, visible in the side view.
            for start,end in [(175,325),(675,855)]:
                for u in range(start,end,24):
                    cut=box(xa-.01,xb+.01,y(u+4),y(u),-.1,z(665))
                    black=black.cut(cut)
        # Front charge-indicator bezel is part of the visible exterior.
        indicator=box(w*.285,w*.715,length-.7,length+.01,z(637),z(564))
        surround=black.intersect(indicator)
        window=box(w*.30,w*.70,length-.9,length+.1,z(624),z(577))
        surround=surround.cut(window)
        black=black.cut(surround);red=red.fuse(surround)
        black=black.clean();red=red.clean()
    if p.get('multi_view_details'):
        # Owner's underside recording establishes the four corner wells and
        # central label recess. Their depths are visual estimates only.
        for xx in [8,w-8]:
            for yy in [9,length-9]:
                well=cq.Solid.makeCylinder(3.1,4.8,cq.Vector(xx,yy,-.1))
                ring=cq.Solid.makeCylinder(4.2,4.8,cq.Vector(xx,yy,-.1)).cut(well)
                surround=black.intersect(ring)
                black=black.cut(well).cut(surround)
                red=red.fuse(surround)
        label_recess=prism(15,18,w-30,length-36,-.1,1,2)
        black=black.cut(label_recess)
        # Rear center channel observed below the terminal end in reference W6.
        if p.get('rear_groove_and_rib'):
            detail=p['rear_groove_and_rib'];cx=w/2+detail['offset_x_mm'];half=detail['width_mm']/2
            start=detail['rear_margin_mm'];end=ty+detail['under_terminal_mm'];roof=z(440);floor=roof-detail['depth_mm']
            points=[cq.Vector(cx-half,start,roof+.5),cq.Vector(cx-half,start,roof),cq.Vector(cx-half,start+3,floor),cq.Vector(cx-half,end,floor),cq.Vector(cx-half,end,roof+.5)]
            if detail.get('floor_mode')=='level_shoulder_exit':
                # The observed recess has a floor. It intersects the sloping
                # shoulder but never follows that bevel down the rear wall.
                points=[cq.Vector(cx-half,-.2,roof+.5),cq.Vector(cx-half,-.2,floor),cq.Vector(cx-half,end,floor),cq.Vector(cx-half,end,roof+.5)]
            elif detail.get('open_rear_edge'):
                # Follow the descending rear bevel so the cut really exits
                # the edge rather than disappearing above its lower surface.
                points=[cq.Vector(cx-half,-.2,roof+.5),cq.Vector(cx-half,-.2,z(514)-detail['depth_mm']),cq.Vector(cx-half,y(942),z(481)-detail['depth_mm']),cq.Vector(cx-half,y(904),floor),cq.Vector(cx-half,end,floor),cq.Vector(cx-half,end,roof+.5)]
            groove=cq.Solid.extrudeLinear(cq.Wire.makePolygon(points,close=True),[],cq.Vector(2*half,0,0))
            black=black.cut(groove)
            gap=detail.get('rib_gap_mm',1)
            rib=box(cx+half+gap,cx+half+gap+detail['rib_width_mm'],ty-detail['rib_length_mm'],ty+1,roof-.15,roof+detail['rib_height_mm'])
            if detail.get('rib_rounding_mm'):
                top_edges=[e for e in rib.Edges() if abs(e.Center().z-(roof+detail['rib_height_mm']))<1e-5]
                rib=rib.fillet(detail['rib_rounding_mm'],top_edges)
            black=black.fuse(rib).clean()
        else:
            rear=box(w/2-4,w/2+4,-.1,ty+11,z(465),z(437))
            black=black.cut(rear)
        # Top screw well between the catch and terminal bank.
        screw=cq.Solid.makeCylinder(1.4,3,cq.Vector(w/2,y(440),z(365)-2.8))
        counter=cq.Solid.makeCylinder(2.1,.6,cq.Vector(w/2,y(440),z(365)-.4))
        upper=upper.cut(screw.fuse(counter)).clean()
        black=black.clean();red=red.clean()
    shape=black.fuse(upper).fuse(red).clean()
    if not shape.isValid() or len(shape.Solids())!=1:
        raise ValueError('Photo features must produce one connected editable solid')
    return shape,black,upper,red
