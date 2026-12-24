"""Phase 0 surface-representation trial. Never replaces an archived source.

This samples mapped trimmed faces in both directions and exercises reload
Booleans. Samples are evidence, not a certified global Hausdorff bound.
"""
import hashlib,json,time
from pathlib import Path
import cadquery as cq
from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert
from OCP.BRepAdaptor import BRepAdaptor_Surface

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'work/normalized-trial'
OUT.mkdir(exist_ok=True)
REPORT=Path(__file__).resolve().parent/'normalization-results.json'
SOURCES=[ROOT/'work/fusion-exports/Milwaukee Packout Cleat.step',
         ROOT/'work/real-samples/Dewalt Foldable Hose Hanger Bracket.step',
         ROOT/'work/fusion-exports/DCB115 Hanger.step']
EPS=1e-5 # strict numerical experiment limit in mm; no physical fit claim

def sampled_surface_distance(source,target):
    a=BRepAdaptor_Surface(source.wrapped)
    distances=[]
    for uf in (0.15,0.5,0.85):
        for vf in (0.15,0.5,0.85):
            u=a.FirstUParameter()*(1-uf)+a.LastUParameter()*uf
            v=a.FirstVParameter()*(1-vf)+a.LastVParameter()*vf
            p=a.Value(u,v)
            vertex=cq.Vertex.makeVertex(*p.Coord())
            if source.distance(vertex)<1e-7:
                distances.append(target.distance(vertex))
    # Trim boundary evidence even for narrow faces missed by the UV grid.
    for vertex in source.Vertices():
        distances.append(target.distance(vertex))
    return distances

def normalize(shape):
    converter=BRepBuilderAPI_NurbsConvert(shape.wrapped,True)
    return cq.Shape.cast(converter.Shape()),converter

def compare(a,b):
    ab,ba=a.cut(b),b.cut(a)
    return {'valid':ab.isValid() and ba.isValid(),
            'volume_mm3':abs(ab.Volume(1e-10))+abs(ba.Volume(1e-10)),
            'solids':len(ab.Solids())+len(ba.Solids())}

def run():
    rows=[]
    for path in SOURCES:
        started=time.perf_counter();before=hashlib.sha256(path.read_bytes()).hexdigest()
        source=cq.importers.importStep(str(path)).val()
        normal,converter=normalize(source)
        row={'source':str(path.relative_to(ROOT)),'source_sha256':before,
             'source_valid':source.isValid(),'normalized_valid':normal.isValid(),
             'source_faces':len(source.Faces()),'normalized_faces':len(normal.Faces()),
             'source_volume_mm3':source.Volume(1e-10),'normalized_volume_mm3':normal.Volume(1e-10)}
        distances=[];counts=[]
        for i,face in enumerate(source.Faces()):
            mapped=cq.Shape.cast(converter.ModifiedShape(face.wrapped))
            assert mapped.ShapeType()=='Face'
            samples=sampled_surface_distance(face,mapped)+sampled_surface_distance(mapped,face)
            counts.append(len(samples));distances.extend(samples)
        row.update(sample_count=len(distances),minimum_samples_per_face=min(counts),
                   maximum_sampled_surface_distance_mm=max(distances))
        output=OUT/path.name
        cq.exporters.export(normal,str(output))
        reload=cq.importers.importStep(str(output)).val()
        row['roundtrip']=compare(normal,reload)
        row['independent_normalization']=compare(normal,normalize(cq.importers.importStep(str(path)).val())[0])
        row['source_unchanged']=hashlib.sha256(path.read_bytes()).hexdigest()==before
        row['passed']=all([normal.isValid(),reload.isValid(),len(normal.Solids())==1,
            row['source_faces']==row['normalized_faces'],min(counts)>0,max(distances)<EPS,
            row['roundtrip']['valid'],row['roundtrip']['volume_mm3']<EPS,
            row['independent_normalization']['valid'],row['independent_normalization']['volume_mm3']<EPS,
            row['source_unchanged']])
        row['elapsed_seconds']=time.perf_counter()-started
        rows.append(row);print(json.dumps(row),flush=True)
        REPORT.write_text(json.dumps({'rows':rows,'complete':False},indent=2))
    REPORT.write_text(json.dumps({'rows':rows,'complete':True,'passed':all(r['passed'] for r in rows),
      'limitations':'Sampled surface distances are not a global proof; native-source and physical tolerances remain unresolved. This trial does not approve any product revision.'},indent=2))
    return all(r['passed'] for r in rows)

if __name__=='__main__':
    raise SystemExit(0 if run() else 1)
