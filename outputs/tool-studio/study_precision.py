"""Additional operator-only studies for physical interfaces."""
import math
import cadquery as cq
import shapely as sh


def support(parts,q):
    from study_motion import measure
    body=parts[q['body']]
    z=body.BoundingBox().zmin
    def plane_faces(shape,sign):
        return [f for f in shape.Faces() if f.geomType()=='PLANE'
                and f.normalAt().z*sign>.999999999 and abs(f.Center().z-z)<1e-5]
    bottom=plane_faces(body,-1)
    if not bottom:raise ValueError('No flat bearing face at lowest point')
    areas={}
    vertices=[]
    for key in dict.fromkeys(q['on']):
        obj=parts[key]
        if measure(body,obj)['overlap']>1e-5:raise ValueError('Part intersects '+key)
        top=plane_faces(obj,1)
        if not top:continue
        patches=cq.Compound.makeCompound(top).intersect(cq.Compound.makeCompound(bottom))
        faces=patches.Faces()
        areas[key]=sum(f.Area() for f in faces)
        for f in faces:
            for e in f.outerWire().Edges():
                vertices.extend([p.toTuple()[:2] for p in e.positions([0,1] if e.geomType()=='LINE' else [i/64 for i in range(65)])])
    if not vertices:raise ValueError('No coplanar bearing area')
    hull=sh.MultiPoint(vertices).convex_hull
    if hull.geom_type!='Polygon':raise ValueError('Insufficient support area')
    loads=q.get('loads') or [dict(body=q['body'],weight=1)]
    weights=[]
    for load in loads:
        p=load['point'] if 'point' in load else parts[load['body']].Center().toTuple()
        if len(p)!=3 or load['weight']<=0:raise ValueError('Use positive weights and XYZ load coordinates')
        weights.append((p,load['weight']))
    center=[sum(p[k]*w for p,w in weights)/sum(w for _,w in weights) for k in range(3)]
    cases=[]
    for direction in q.get('directions',[[0,0,-1]]):
        if len(direction)!=3 or math.hypot(*direction)==0:raise ValueError('Invalid load direction')
        if direction[2]>=0:
            cases.append(dict(direction=direction,status='no compressive bearing'))
            continue
        contact=sh.Point([center[k]+(z-center[2])*direction[k]/direction[2] for k in range(2)])
        margin=contact.distance(hull.boundary)*(1 if hull.covers(contact) else -1)
        cases.append(dict(direction=direction,margin_mm=margin,point=list(contact.coords[0]),
                          status='inside' if margin>1e-5 else 'outside' if margin< -1e-5 else 'on edge'))
    return dict(bearing_area=areas,hull=list(hull.exterior.coords),center=center,results=cases,
                scope='Rigid tipping geometry on coplanar contacts. Curved edges sampled. Default load is uniform CAD density. No friction, bending or retention prediction.')


def dimensions(parts,q):
    rows=[]
    for spec in q['measurements']:
        body=parts[spec['body']]
        b=body.BoundingBox()
        k='XYZ'.index(spec['axis'])
        actual=[b.xlen,b.ylen,b.zlen][k]
        expected=spec['nominal_mm']
        if not spec.get('source') or expected<=0 or spec['tolerance_mm']<0:raise ValueError('Invalid dimension provenance or scale')
        rows.append(dict(spec,cad_mm=actual,delta_mm=actual-expected,
                        within_comparison_band=abs(actual-expected)<=spec['tolerance_mm']+1e-6))
    return dict(comparisons=rows,scope='Axis-aligned CAD extents. Matching a nominal size does not establish physical tolerances or contour accuracy.')


def sensitivity(parts,q):
    from study_motion import measure
    import itertools
    target=q.get('gap',0)
    if target<0:raise ValueError('Expected nonnegative gap')
    base=parts[q['moving']]
    tests=[]
    grid=q['translations']
    if len(grid)!=3 or not all(grid) or math.prod(map(len,grid))>125:raise ValueError('Use three XYZ lists and up to 125 poses')
    for delta in itertools.product(*grid):
        obj=base.translate(delta)
        for key in q['fixed']:
            info=measure(parts[key],obj)
            tests.append(dict(offset=delta,fixed=key,violation=info['overlap']>1e-5 or info['gap']+1e-7<target,**info))
    return dict(tested=len(tests),violations=sum(t['violation'] for t in tests),
                worst=max(tests,key=lambda r:(r['overlap'],-r['gap'])),samples=tests,
                scope='Discrete registration errors only. Does not change nominal CAD or simulate shrinkage.')


def surface(parts,q,folder):
    """Make closed smooth or ruled solids from parallel wires. Optionally cut stock."""
    from study_design import save
    rows=q['sections']
    if len(rows)<2 or any(a['z']>=b['z'] for a,b in zip(rows,rows[1:])):raise ValueError('Use ascending Z sections')
    def wire(row):
        z=row['z']
        if 'ellipse' in row:
            x,y=row.get('center',[0,0])
            rx,ry=row['ellipse']
            if min(rx,ry)<=0:raise ValueError('Use positive section radii')
            return cq.Workplane('XY',origin=(x,y,z)).ellipse(rx,ry).val()
        pts=row['points']
        if len(pts)<3 or not sh.Polygon(pts).is_valid or sh.Polygon(pts).area<=0:raise ValueError('Invalid profile')
        return cq.Wire.makePolygon([(x,y,z) for x,y in pts],close=True)
    solid=cq.Solid.makeLoft([wire(row) for row in rows],ruled=q.get('ruled',False))
    if not solid.isValid() or solid.Volume()<=0:raise ValueError('Invalid loft')
    if 'trim' in q:
        box=q['trim']
        if min(box['size'])<=0:raise ValueError('Invalid trim dimensions')
        solid=solid.intersect(cq.Solid.makeBox(*box['size'],cq.Vector(*box['origin'])))
    if 'stock' in q:
        stock=parts[q['stock']]
        new=stock.cut(solid)
        if new.Volume()>=stock.Volume()-1e-6 or len(new.Solids())!=len(stock.Solids()):
            raise ValueError('No cut or split stock')
        solid=new
    if len(solid.Solids())!=1:raise ValueError('Expected a single connected result')
    return dict(step=save(solid,folder/'loft.step'),volume=solid.Volume(),
                scope='Smooth sections can overshoot between stations. Check walls and removal motion independently.')


def nonlinear(q):
    from scipy.optimize import least_squares
    import numpy as np
    keys=list(q['variables'])
    lo,hi=zip(*(q['variables'][k] for k in keys))
    def residual(x):
        d=dict(zip(keys,x))
        def value(v):return d[v] if isinstance(v,str) else float(v)
        def pt(coords):return np.array([value(c) for c in coords])
        error=[]
        for eq in q['equations']:
            mode=eq['kind']
            if mode=='distance':
                if len(eq['a'])!=len(eq['b']) or len(eq['a']) not in (2,3):raise ValueError('Use two 2D or 3D points')
                v=np.linalg.norm(pt(eq['a'])-pt(eq['b']))
            elif mode=='angle':
                a,b=pt(eq['a']),pt(eq['b'])
                if len(a)!=2 or len(b)!=2 or np.linalg.norm(a)*np.linalg.norm(b)<1e-10:raise ValueError('Use nonzero 2D vectors')
                v=math.degrees(math.atan2(a[0]*b[1]-a[1]*b[0],a@b))
                error.append((v-eq['target']+180)%360-180)
                continue
            elif mode=='product':v=math.prod(value(k) for k in eq['factors'])
            elif mode=='linear':v=sum(d[k]*c for k,c in eq['terms'].items())
            else:raise ValueError('Unsupported constraint')
            error.append(v-eq['target'])
        return error
    solutions=[]
    for seed in q['seeds']:
        fit=least_squares(residual,[seed[k] for k in keys],bounds=(lo,hi),max_nfev=500,
                          ftol=1e-13,xtol=1e-13,gtol=1e-13)
        if not fit.success or max(abs(fit.fun))>1e-6:continue
        if np.linalg.matrix_rank(fit.jac,tol=1e-7)<len(keys):raise ValueError('Underconstrained or singular solution')
        if not any(np.max(abs(fit.x-x))<1e-5 for x in solutions):solutions.append(fit.x)
    if not solutions:raise ValueError('No solution found from supplied seeds')
    if len(solutions)>1:raise ValueError('Multiple solutions detected. Narrow the bounds.')
    return dict(dimensions=dict(zip(keys,solutions[0].tolist())),max_error=max(map(abs,residual(solutions[0]))),
                scope='Local solution within bounds. Seeds cannot prove global uniqueness.')


def interface(parts,q,folder):
    """Localize interference volumes and extract paired sections at the worst location."""
    from study_design import save
    from study_motion import measure
    a,b=parts[q['first']],parts[q['second']]
    info=measure(a,b)
    regions=[]
    if info['overlap']>1e-5:
        for obj in sorted(a.intersect(b).Solids(),key=lambda v:-v.Volume()):
            box=obj.BoundingBox()
            regions.append(dict(volume=obj.Volume(),center=obj.Center().toTuple(),bounds=[
                box.xmin,box.ymin,box.zmin,box.xmax,box.ymax,box.zmax]))
    result=dict(measurement=info,regions=regions,scope='Geometric interference, independent of material compliance. Extracts are inspection geometry.')
    if 'size' in q:
        dims=q['size']
        if len(dims)!=3 or min(dims)<=0:raise ValueError('Use positive XYZ inspection dimensions')
        center=q.get('center') or (regions[0]['center'] if regions else [(x+y)/2 for x,y in zip(*info['closest'])])
        origin=[v-d/2 for v,d in zip(center,dims)]
        box=cq.Solid.makeBox(*dims,cq.Vector(*origin))
        result.update(center=center,first=save(a.intersect(box),folder/'first.step'),second=save(b.intersect(box),folder/'second.step'))
    return result

