"""Offline design candidates. No writes to Studio or Print Command."""
import json,math,sys,re,subprocess,hashlib
from pathlib import Path
from zipfile import ZipFile
import cadquery as cq
from studio_study import ROOT
import shapely as sh
from shapely import affinity
import numpy as np


def save(shape,file):
    if not shape.isValid() or not shape.Solids():raise ValueError("Invalid CAD output")
    cq.exporters.export(shape,str(file))
    rebuilt=cq.importers.importStep(str(file)).val()
    if not rebuilt.isValid() or len(rebuilt.Solids())!=len(shape.Solids()) or not math.isclose(rebuilt.Volume(),shape.Volume(),rel_tol=1e-5):
        raise ValueError('STEP round trip failed')
    return str(file)


def slices(shape,axes,folder):
    # Rotate selected up direction into world +Z. Slicer arranges without auto-orientation.
    turns={'+Z':((1,0,0),0),'-Z':((1,0,0),180),'+X':((0,1,0),-90),'-X':((0,1,0),90),
           '+Y':((1,0,0),90),'-Y':((1,0,0),-90)}
    engine=ROOT/'studio-slicer/slice.py'
    profile=engine.with_name('shop-profile.json')
    rows=[]
    if len(shape.Solids())!=1:raise ValueError('Compare one printable solid at a time')
    for name in dict.fromkeys(axes):
        axis,angle=turns[name]
        obj=shape.rotate((0,0,0),axis,angle) if angle else shape
        path=folder/(name+'.stl')
        obj.exportStl(str(path),tolerance=.03,angularTolerance=.12,relative=False)
        output=folder/(name+'.gcode.3mf')
        row=dict(up=name)
        rows.append(row)
        try:
            job=subprocess.run([sys.executable,str(engine),str(path),'-o',str(output)],
                               timeout=160,capture_output=True,text=True,errors='replace')
            if job.returncode:raise ValueError(job.stderr[-500:] or 'Slicer failed')
            with ZipFile(output) as archive:
                with archive.open('Metadata/plate_1.gcode') as stream:
                    header=stream.read(32768).decode(errors='replace')
            grams=float(re.search(r'total filament weight \[g\]\s*:\s*([\d.]+)',header)[1])
            duration=re.search(r'total estimated time:\s*([^\r\n]+)',header)[1]
            seconds=sum(int(v)*dict(h=3600,m=60,s=1)[unit] for v,unit in re.findall(r'(\d+)\s*([hms])',duration))
            if grams<=0 or not seconds:raise ValueError('Missing time or weight')
            row.update(grams=grams,seconds=seconds,output=str(output),messages=job.stdout.splitlines()[1:])
        except (ValueError,TypeError,KeyError,subprocess.TimeoutExpired) as exc:row['error']=str(exc)
    for r in rows:
        if 'error' not in r:
            r['pareto']=not any('error' not in s and s['grams']<=r['grams'] and s['seconds']<=r['seconds']
                and (s['grams'],s['seconds'])!=(r['grams'],r['seconds']) for s in rows)
    return dict(orientations=rows,profile_sha256=hashlib.sha256(profile.read_bytes()).hexdigest(),
                warning='Comparison only. No painted supports. Review slicer warnings, layer strength and supports before printing.')


def evaluate(parts,q,out,i):
    folder=out/str(i)
    folder.mkdir()
    kind=q['type']
    if kind in ('dimensions','sensitivity'):
        from study_precision import dimensions,sensitivity
        return (dimensions if kind=='dimensions' else sensitivity)(parts,q)
    if kind=='interface':
        from study_precision import interface
        return interface(parts,q,folder)
    if kind=='escape':
        from study_motion import escape
        return escape(parts,q)
    if kind=='support':
        from study_precision import support
        return support(parts,q)
    if kind=='slice':return slices(parts[q['body']],q['axes'],folder)
    if kind=='layout':return assembly_layout(parts,q,folder)
    if kind=='profile':return profile(parts[q['body']],folder)
    if kind=='surface':
        from study_precision import surface
        return surface(parts,q,folder)
    if kind=='constraints':
        if 'seeds' in q:
            from study_precision import nonlinear
            return nonlinear(q)
        return constraints(q)
    if kind=='coupons':return coupons(q,folder)
    if kind=='flex':
        if 'observations' in q:
            import csv,io
            data=Path(q['observations']).read_bytes()
            if hashlib.sha256(data).hexdigest()!=q['sha256']:raise ValueError('Observation log changed')
            rows=list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))
            for row in rows:
                if row['result'] not in ['pass','partial','fail']:raise ValueError('Incomplete coupon observations')
                for field in ('length','width','thickness','root_radius','temperature_C','hours','force','deflection'):
                    row[field]=float(row[field])
                    if not math.isfinite(row[field]):raise ValueError('Nonfinite coupon measurement')
            q=dict(q,coupons=rows)
        return flex(q)
    if kind=='section':return section(parts[q['body']],q,folder)
    if kind=='variants':return variants(parts,q,folder)
    raise ValueError('Unknown check '+kind)


def section(body,q,folder):
    axis='XYZ'.index(q['axis'])
    b=body.BoundingBox()
    lo,hi=[getattr(b,q['axis'].lower()+end) for end in ('min','max')]
    z=q['at']
    if not lo<z<hi:raise ValueError('Cut must cross body bounds')
    lengths=[b.xlen+4,b.ylen+4,b.zlen+4]
    start=[b.xmin-2,b.ymin-2,b.zmin-2]
    if q.get('keep','lower')=='lower':lengths[axis]=z-lo+2
    else:start[axis]=z
    cap=body.intersect(cq.Solid.makeBox(*lengths,cq.Vector(*start)))
    faces=[f for f in cap.Faces() if f.geomType()=='PLANE' and abs(f.Center().toTuple()[axis]-z)<1e-5 and abs(f.normalAt().toTuple()[axis])>.999999]
    if not faces:raise ValueError('No material at section')
    return dict(area=sum(f.Area() for f in faces),regions=len(faces),holes=sum(len(f.innerWires()) for f in faces),
                step=save(cap,folder/'capped.step'))


def variants(parts,q,folder):
    from manual_geometry import extrude_face
    from study_motion import measure
    body=parts[q['body']]
    rows=[]
    for i,mm in enumerate(q['offsets']):
        op=dict(face=q['face'],distance=mm,mode='auto')
        row=dict(mm=mm)
        rows.append(row)
        try:
            new=cq.Shape.cast(extrude_face(body.wrapped,op)[0])
            if len(new.Solids())!=len(body.Solids()):raise ValueError('Solid count changed')
            checks={key:measure(new,parts[key]) for key in q.get('obstacles',[])}
            row.update(checks=checks,delta_volume=new.Volume()-body.Volume())
            if any(r['gap']+1e-7<q.get('gap',0) or r['overlap']>1e-5 for r in checks.values()):
                raise ValueError('Obstacle or minimum gap violation')
            row.update(step=save(new,folder/f'variant-{i}.step'),preview=dict(command='offset',mm=mm,
                       reference=dict(kind='face',id=q['face'],body=q['body'])))
        except Exception as exc:row['rejected']=str(exc)
    return dict(choices=rows,scope='Solid validity and specified obstacles only. Recheck after preview.')


def flex(q):
    # Compare against coupon measurements for this process only.
    rows=[]
    if q['hours']<=0 or q['root_radius']<0:raise ValueError('Invalid duration or root radius')
    for test in q['coupons']:
        if any(test[k]!=q[k] for k in ('orientation','temperature_C','material','process')):continue
        if test.get('result') in ('fail','partial'):
            raise ValueError('Review failed or partial coupon for this process before estimating retention')
        if test.get('result')!='pass' or not test.get('source'):continue
        if test['hours']<q['hours'] or test['root_radius']>q['root_radius']:continue
        l,w,h,f,d=[test[k] for k in ('length','width','thickness','force','deflection')]
        if min(l,w,h,f,d)<=0 or d>l/10 or l/h<8:continue
        rows.append((4*f*l**3/(w*h**3*d),6*f*l/(w*h*h)))
    if q['material']!='PETG' or not rows:raise ValueError('Need matching PETG sustained-load coupons')
    l,w,h,f,s=[q[k] for k in ('length','width','thickness','force','factor')]
    if min(l,w,h,f)<=0 or s<1:raise ValueError('Invalid dimensions, force or factor')
    E=min(v[0] for v in rows)
    limit=min(v[1] for v in rows)/s
    delta=4*f*l**3/(E*w*h**3)
    return dict(matching=len(rows),effective_modulus=E,stress_screen=limit,stress=6*f*l/(w*h*h),
                deflection=delta,minimum_thickness=math.sqrt(6*f*l/(w*limit)),
                outside_beam_range=delta>l/10 or l/h<8,
                warning='Screen only. Requires successful sustained coupon tests. Does not rate impact, fatigue or inverted retention.')


def footprint(obj):
    vertices,triangles=obj.tessellate(.03,.08)
    pts=np.array([v.toTuple()[:2] for v in vertices])
    triangles=sh.polygons(pts[np.array(triangles)])
    poly=sh.union_all(triangles[sh.area(triangles)>1e-10],grid_size=.001)
    if poly.is_empty:raise ValueError('Empty footprint')
    return poly


def prism(poly,z,height):
    if poly.geom_type!='Polygon':raise ValueError('Use one connected pocket at a time')
    wire=cq.Wire.makePolygon([(x,y,z) for x,y in list(poly.exterior.coords)[:-1]],close=True)
    return cq.Solid.extrudeLinear(wire,[],(0,0,height))


def layouts(blank,item,q,blocked):
    gap,wall,floor,z,step=[q[k] for k in ('gap','wall','floor','seat_z','pitch')]
    if min(wall,floor,step)<=0 or gap<0:raise ValueError('Invalid pocket dimensions')
    b=blank.BoundingBox()
    if z-floor<b.zmin-1e-5 or z>=b.zmax:raise ValueError('No floor or no pocket depth')
    source=footprint(item)
    allowed=footprint(blank)
    if 'region' in q:allowed=allowed.intersection(sh.Polygon(q['region']))
    for item2 in blocked:allowed=allowed.difference(footprint(item2))
    allowed=allowed.buffer(-wall)
    if allowed.is_empty:return []
    x0,y0,x1,y1=allowed.bounds
    sh.prepare(allowed)
    pool=[]
    if (x1-x0)*(y1-y0)/step**2*len(q['angles'])>50000:raise ValueError('Use a coarser search pitch or smaller region')
    for angle in q['angles']:
        rotated=affinity.rotate(source,angle,origin=(0,0))
        outline=rotated.buffer(gap+.05).simplify(.015,preserve_topology=True)
        if outline.geom_type!='Polygon':continue
        outline=sh.Polygon(outline.exterior)
        a,b,c,d=outline.bounds
        for x in np.arange(x0,x1-(c-a)+.000001,step):
            for y in np.arange(y0,y1-(d-b)+.000001,step):
                shift=(float(x-a),float(y-b))
                cut=affinity.translate(outline,*shift)
                if not allowed.covers(cut):continue
                free=allowed.difference(cut.buffer(wall))
                usable=max((p.area for p in sh.get_parts(free.buffer(-q.get('usable_radius',wall)))),default=0)
                pool.append((usable,angle,shift,cut))
    return sorted(pool,key=lambda r:-r[0])


def layout(parts,q,folder):
    from study_motion import measure
    blank,item=parts[q['blank']],parts[q['item']]
    obstacles=[parts[k] for k in q.get('keep_out',[])]
    options=layouts(blank,item,q,obstacles)
    z=q['seat_z']
    depth=blank.BoundingBox().zmax-z
    results=[]
    skipped=[]
    for score,angle,shift,poly in options[:q.get('attempts',15)]:
        try:
            # The entire pocket plus its wall and floor must lie in the stock.
            stock=prism(poly.buffer(q['wall']),z-q['floor'],depth+q['floor']-.001)
            missing=stock.cut(blank)
            if sum(abs(s.Volume()) for s in missing.Solids())>1e-4:raise ValueError('Insufficient solid stock for wall or floor')
            cutter=prism(poly,z,depth+1)
            new=blank.cut(cutter)
            if len(new.Solids())!=len(blank.Solids()) or new.Volume()>=blank.Volume():raise ValueError('Invalid cut')
            placed=item.rotate((0,0,0),(0,0,1),angle).translate((*shift,z-item.BoundingBox().zmin))
            if placed.BoundingBox().zmax>q['lid_z']:raise ValueError('Lid height exceeded')
            fit=measure(new,placed)
            if fit['overlap']>1e-5:raise ValueError('Seated overlap')
            # Exact vertical side check against the full-height pocket boundary.
            sleeve=prism(poly,z-1,placed.BoundingBox().zlen+depth+3)
            sides=[f for f in sleeve.Faces() if abs(f.normalAt().z)<.01]
            if placed.cut(sleeve).Solids():raise ValueError('Projected item outside sleeve')
            side=placed.distance(cq.Compound.makeCompound(sides))
            if side+1e-5<q['gap']:raise ValueError('Insufficient side gap')
            k=len(results)
            results.append(dict(step=save(new,folder/f'layout-{k}.step'),angle=angle,translation=[*shift,z-item.BoundingBox().zmin],
                                profile=list(poly.exterior.coords),side_gap=side,usable_core_area=score,
                                lid_gap=q['lid_z']-placed.BoundingBox().zmax,fit=fit))
            if len(results)>=q.get('count',3):break
        except Exception as exc:skipped.append(str(exc))
    return dict(candidates=results,placements=len(options),rejected=skipped,
        scope='Vertical extraction from solid stock. Projected keep-outs, flat lid plane and estimated usable area. No retention claim.')


def profile(obj,folder):
    outline=footprint(obj)
    file=folder/'footprint.geojson'
    file.write_text(sh.to_geojson(outline))
    return dict(step=save(obj,folder/'reference.step'),footprint=str(file),area=outline.area,
                scope='STEP body and tessellated XY projection in millimetres')


def assembly_layout(parts,q,folder):
    if not q.get('items'):return layout(parts,q,folder)
    states=[(parts[q['blank']],[],[],float('inf'))]
    width=q.get('count',3)
    if not 1<=width<=8:raise ValueError('Use 1 to 8 alternatives')
    failed=[]
    for index,item in enumerate(q['items']):
        following=[]
        for j,(blank,previous,occupied,score) in enumerate(states):
            sub=folder/f'pass-{index}-{j}'
            sub.mkdir()
            scene=dict(parts)
            scene[q['blank']]=blank
            keys=[]
            for n,shape in enumerate(occupied):
                key=f'__occupied_{n}'
                scene[key]=shape
                keys.append(key)
            params={**q,**item,'keep_out':q.get('keep_out',[])+item.get('keep_out',[])+keys}
            try:batch=layout(scene,params,sub)
            except ValueError as exc:
                failed.append(str(exc))
                continue
            failed.extend(batch['rejected'])
            for row in batch['candidates']:
                row['item']=item['item']
                shape=cq.importers.importStep(row['step']).val()
                region=prism(sh.Polygon(row['profile']),params['seat_z'],1)
                following.append((shape,previous+[row],occupied+[region],row['usable_core_area']))
        states=sorted(following,key=lambda s:-s[3])[:width]
        if not states:break
    return dict(alternatives=[dict(step=steps[-1]['step'],operations=steps,usable_core_area=area)
                 for _,steps,_,area in states],rejected=failed,
                 scope='Ordered search with bounded alternatives. Vertical extraction and projected keep-outs. No retention claim.')


def constraints(q):
    # Linear dimensional chains. Refuse ambiguous or contradictory systems.
    from scipy.optimize import lsq_linear
    keys=list(q['variables'])
    lo,hi=zip(*(q['variables'][k] for k in keys))
    A=[]
    b=[]
    for row in q['equations']:
        if set(row['terms'])-set(keys):raise ValueError('Unknown dimension')
        A.append([row['terms'].get(k,0) for k in keys])
        b.append(row['mm'])
    if np.linalg.matrix_rank(A)<len(keys):raise ValueError('Underconstrained dimensions')
    result=lsq_linear(A,b,bounds=(lo,hi),tol=1e-13)
    if not result.success or max(abs(result.fun))>1e-6:raise ValueError('Contradictory dimensions or limits')
    return dict(dimensions=dict(zip(keys,result.x.tolist())),max_error=float(max(abs(result.fun))))


def coupons(q,folder):
    """Separate root-filleted test bars. No inferred physical results."""
    l,w,c,base,r=[q[k] for k in ('length','width','clamp','base_height','root_radius')]
    if min(l,w,c,base,r)<=0 or r>=l:raise ValueError('Invalid coupon dimensions')
    files=[]
    for i,t in enumerate(q['thicknesses']):
        if not 0<t<base-r:raise ValueError('Insufficient height for root fillet')
        support=cq.Solid.makeBox(c,w,base)
        arm=cq.Solid.makeBox(l,w,t,cq.Vector(c,0,0))
        solid=support.fuse(arm).clean().Solids()[0]
        root=[e for e in solid.Edges() if math.dist(e.Center().toTuple(),(c,w/2,t))<1e-6]
        if len(root)!=1:raise ValueError('Root edge ambiguous')
        bar=solid.fillet(r,root)
        files.append(dict(thickness=t,step=save(bar,folder/f'coupon-{i}.step')))
    import csv
    log=folder/'observations.csv'
    with log.open('w',newline='') as stream:
        keys=['source','material','length','width','thickness','root_radius','orientation','process','temperature_C','hours','force','deflection','result']
        writer=csv.DictWriter(stream,fieldnames=keys)
        writer.writeheader()
        for row in files:
            writer.writerow(dict(source=hashlib.sha256(Path(row['step']).read_bytes()).hexdigest(),material='PETG',
                                 length=l,width=w,thickness=row['thickness'],root_radius=r))
    return dict(coupons=files,log=str(log),material='PETG',scope='Load line at free end. Record print direction, process, temperature, force, deflection, duration and failure separately.')

