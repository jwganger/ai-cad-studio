from pathlib import Path
import sys,tempfile
from zipfile import ZipFile
import json
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'studio-slicer'),str(root/'outputs/tool-studio')]
from painted_support import make_project,verify
import slice as engine
from studio_slice import preview_layers
from shapely.affinity import translate
import struct
def write_overhang(file):
    # Extrude an L-shaped cross section along Y, with a roof 12 mm above the bed.
    points=[(0,0),(4,0),(4,12),(20,12),(20,15),(0,15)]
    outlines=[[(x,y,z) for x,z in points] for y in [0,12]]
    near,far=outlines
    triangles=[]
    for ids in [(0,1,2),(0,2,5),(2,3,4),(2,4,5)]:
        triangles.append([near[i] for i in ids])
        triangles.append([far[i] for i in reversed(ids)])
    for i in range(len(near)):
        j=(i+1)%len(near)
        triangles.extend([(near[i],far[i],far[j]),(near[i],far[j],near[j])])
    with file.open('wb') as out:
        out.write(bytes(80)+struct.pack('<I',len(triangles)))
        for tri in triangles:
            out.write(struct.pack('<12fH',0,0,0,*(x for v in tri for x in v),0))

with tempfile.TemporaryDirectory() as t:
 d=Path(t);src=d/'cantilever.stl';write_overhang(src)
 p=engine.prepare_stl(src,d,[140,120])
 for marks in ([[16,5,12,.2]],[[3.8,5,12,2.5]]):
  try: make_project(p,src,marks,d/'paint.3mf')
  except ValueError as e:print('Rejected:',e)
  else:raise AssertionError('invalid mark accepted')
 regions=make_project(p,src,[[16,5,12,2.5],[15.7,5.1,12,2.5],[10,5,12,1.6]],d/'paint.3mf')
 engine.run_engine(d,'--slice',1,'--export-3mf','plate.gcode.3mf',d/'paint.3mf')
 file=d/'plate.gcode.3mf';ids=verify(file,regions);assert len(ids)==2
 with ZipFile(file) as z: meta=preview_layers(z.read('Metadata/plate_1.gcode').decode(),d,set(ids))
 assert 'Painted support' in json.loads((d/'1.json').read_text())
 name=next(iter(regions));region,*spec=regions[name];regions[name]=(translate(region,1,0),*spec)
 try:verify(file,regions)
 except ValueError as e:print('Rejected displaced path:',e)
 else:raise AssertionError('uncontained path accepted')
 print('Verified two marks and first-layer support preview',len(meta['heights']),'layers')

# A second pad below one of the brush marks creates both a shelf-backed and
# a plate-backed support in the same slice. Verify actual preview line ownership.
with tempfile.TemporaryDirectory() as t:
 d=Path(t);src=d/'shelf.stl';write_overhang(src)
 raw=src.read_bytes();facets=[]
 lo=[14,2,0];hi=[19,10,3]
 verts=[(x,y,z) for z in (lo[2],hi[2]) for y in (lo[1],hi[1]) for x in (lo[0],hi[0])]
 for face in [(0,2,3,1),(4,5,7,6),(0,1,5,4),(2,6,7,3),(0,4,6,2),(1,3,7,5)]:
  for indices in (face[:3],(face[0],face[2],face[3])):
   facets.append(struct.pack('<12fH',0,0,0,*(v for i in indices for v in verts[i]),0))
 src.write_bytes(raw[:80]+struct.pack('<I',struct.unpack_from('<I',raw,80)[0]+len(facets))+raw[84:]+b''.join(facets))
 project=engine.prepare_stl(src,d)
 regions=make_project(project,src,[[16,5,12,2.5],[10,5,12,1.6]],d/'paint.3mf')
 engine.run_engine(d,'--slice',1,'--export-3mf','plate.gcode.3mf',d/'paint.3mf')
 marked=[];ids=verify(d/'plate.gcode.3mf',regions,marked)
 assert len(marked)>0 and len(ids)==1 and sorted(round(v[3],2) for v in regions.values())==[0,3.3]
 with ZipFile(d/'plate.gcode.3mf') as archive:
  lines=archive.read('Metadata/plate_1.gcode').decode().splitlines()
 height=0;row_heights=[];flagged=set(marked)
 for i,line in enumerate(lines):
  if line.startswith('; Z_HEIGHT:'):height=float(line.split(':')[1])
  if i in flagged:row_heights.append(height)
 assert 3.3<min(row_heights)<=3.9 and max(row_heights)>11
 print('Verified mixed shelf and plate support extrusions')
