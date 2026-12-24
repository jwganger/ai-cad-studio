"""Revision-scoped CAD edge IDs shared by picking and fillet generation."""
import hashlib,json
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopoDS import TopoDS
from OCP.BRepAdaptor import BRepAdaptor_Curve

def edges(shape):
    ex=TopExp_Explorer(shape,TopAbs_EDGE);found={}
    while ex.More():
        edge=TopoDS.Edge_s(ex.Current());curve=BRepAdaptor_Curve(edge)
        start,end=curve.FirstParameter(),curve.LastParameter()
        points=[]
        for i in range(25):
            p=curve.Value(start+(end-start)*i/24);points.append([round(p.X(),6),round(p.Y(),6),round(p.Z(),6)])
        ordered=min(points,list(reversed(points)))
        key=hashlib.sha256(json.dumps(ordered,separators=(',',':')).encode()).hexdigest()[:24]
        if key in found and not found[key][0].IsSame(edge):raise ValueError('Coincident CAD edges need an unambiguous selection')
        row={'id':key,'points':points,'curve_type':str(curve.GetType()).split('.')[-1]}
        from OCP.GeomAbs import GeomAbs_Circle
        if curve.GetType()==GeomAbs_Circle:
            circle=curve.Circle();center=circle.Location();axis=circle.Axis().Direction()
            row['circle']={'center':[center.X(),center.Y(),center.Z()],'normal':[axis.X(),axis.Y(),axis.Z()],'radius':circle.Radius()}
        found.setdefault(key,(edge,row))
        ex.Next()
    return found


def _edge_lookup(available):
    by_hash={}
    for key,(candidate,_) in available.items():
        by_hash.setdefault(hash(candidate),[]).append((key,candidate))
    def identity(edge):
        return next(key for key,candidate in by_hash[hash(edge)] if candidate.IsSame(edge))
    return identity


def chain_records(shape):
    """Use the same kernel contours as Fillet; never infer chains from tessellation."""
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    from OCP.TopAbs import TopAbs_FORWARD
    available=edges(shape);builder=BRepFilletAPI_MakeFillet(shape)
    from OCP.gp import gp_VectorWithNullMagnitude
    for edge,row in available.values():
        if all(p == row['points'][0] for p in row['points'][1:]):
            continue
        try:
            if not builder.Contour(edge):builder.Add(edge)
        except gp_VectorWithNullMagnitude:
            # An imported edge can lack an endpoint tangent. Keep it individually pickable.
            continue
    identity = _edge_lookup(available)
    chains={}
    for index in range(1,builder.NbContours()+1):
        keys=[identity(builder.Edge(index,j)) for j in range(1,builder.NbEdges(index)+1)]
        for key in keys:chains[key]=keys
    return [{**row,'tangent_chain_ids':chains.get(key,[key])} for key,(_,row) in available.items()]


def selection_chain_ids(shape,keys,available):
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    from OCP.TopAbs import TopAbs_FORWARD
    builder=BRepFilletAPI_MakeFillet(shape)
    for key in keys:
        if key not in available:raise ValueError('Selected edges changed. Reselect edges on the current body.')
        edge=available[key][0]
        if not builder.Contour(edge):builder.Add(edge)
    identity = _edge_lookup(available)
    resolved=set(keys)
    for index in range(1,builder.NbContours()+1):
        resolved.update(identity(builder.Edge(index,j)) for j in range(1,builder.NbEdges(index)+1))
    return resolved
