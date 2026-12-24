"""Recover immutable view face references without guessing by center of mass."""
import collections,hashlib,json

def descriptor_key(value):
 if isinstance(value,dict):return tuple(sorted((k,descriptor_key(v)) for k,v in value.items()))
 if isinstance(value,list):return tuple(descriptor_key(v) for v in value)
 return value

def boundary_key(face):
 # Internal triangulation may change while the CAD boundary remains identical.
 # Compare every boundary segment at the same precision used for edge picking.
 points=[tuple(round(v,6) or 0.0 for v in point) for point in face['positions']]
 counts=collections.Counter()
 for a,b,c in face['triangles']:
  for i,j in ((a,b),(b,c),(c,a)):counts[tuple(sorted((points[i],points[j])))]+=1
 boundary=sorted(edge for edge,count in counts.items() if count==1)
 if not boundary:return None
 payload=[face['descriptor']['kind'],[v or 0.0 for v in face['descriptor']['bounds']],boundary]
 return hashlib.sha256(json.dumps(payload,separators=(',',':')).encode()).hexdigest()

def index_faces(faces):
 exact={};boundary={}
 for face in faces:
  row={'edge_ids':face['edge_ids'],'selection_descriptor':face['descriptor'],'surface_frame':face.get('surface_frame')}
  exact.setdefault((face.get('body'),descriptor_key(face['descriptor'])),[]).append(row)
  key=boundary_key(face)
  if key:boundary.setdefault((face.get('body'),key),[]).append(row)
 return exact,boundary

def recover_face(face,index):
 exact,boundary=index
 matches=exact.get((face.get('body'),descriptor_key(face['descriptor'])),[])
 if not matches:
  key=boundary_key(face)
  matches=boundary.get((face.get('body'),key),[]) if key else []
 # Coincident or otherwise ambiguous references require a new selection.
 return matches[0] if len(matches)==1 else None
