import re
from pathlib import PureWindowsPath

def file_folder(row,manifest):
 path,reason=matching_folder(row['source_name'],manifest)
 if path is not None:return path,reason
 parts=list(PureWindowsPath(row['provenance']).parts)
 old=[p.casefold() for p in parts[:-1]]
 if 'milwaukee deep packout' in old:return ['Milwaukee','Milwaukee Packout','Milwaukee 48-22-8432 Deep'],'Original Packout source folder'
 if 'milwaukee packout' in old:return ['Milwaukee','Milwaukee Packout'],'Original Packout source folder'
 if 'dewalt charger hangers' in old:return ['Dewalt'],'Original shared charger-parts folder'
 return ['Unfiled']+(['Kristel'] if 'kristel' in old else []),reason

def normalized_name(name):
 text=name.casefold().replace('_',' ')
 text=re.sub(r'\.(?:stl|stp|step|3mf|f3d|f3z)\b','',text)
 text=re.sub(r'\b(?:basic|hf|v\d+)\b','',text)
 return ' '.join(text.split())

def matching_folder(name,manifest):
 """Use Fusion's actual paths; uncertain names remain explicitly unfiled."""
 key=normalized_name(name)
 designs=manifest.get('designs',[])
 exact=[r['folder'] for r in designs if normalized_name(r['name'])==key]
 if exact:
  if len({tuple(p) for p in exact})==1:return exact[0],'Fusion design name'
  branded=[p for p in exact if p and key.startswith(normalized_name(p[0])+' ')]
  if len(branded)==1:return branded[0],'Fusion name and brand'
  longest=max(exact,key=len)
  if all(longest[:len(p)]==p for p in exact):return longest,'Most specific matching Fusion folder'
 # Accessory bodies and print variants belong beside their parent design.
 prefixes=[r for r in designs if key.startswith(normalized_name(r['name'])+' ')]
 if prefixes:
  longest=max(len(normalized_name(r['name'])) for r in prefixes)
  paths={tuple(r['folder']) for r in prefixes if len(normalized_name(r['name']))==longest}
  if len(paths)==1:return list(next(iter(paths))),'Fusion design family'
 families=[
  (r'^bosch battery holder\b',['Bosch','Bosch Battery Holders']),
  (r'^bosch adapter 2\.25\b',['Bosch','Bosch ROS 2.25 Adapter']),
  (r'^dcb107\b',['Dewalt','DCB107 Hanger']),
  (r'^dcb112\b',['Dewalt','DCB112 Hanger']),
  (r'^dcb115\b',['Dewalt','DCB115 Hanger']),
  (r'^dcb1104\b',['Dewalt','DCB1104 Hanger']),
  (r'^dewalt pool inflat',['Dewalt','Dewalt Pool Inflater']),
  (r'^(?:milwaukee 48-22-8432|m12 battery holder packout|dewalt po deep)\b',['Milwaukee','Milwaukee Packout','Milwaukee 48-22-8432 Deep']),
  (r'^(?:milwaukee 48-22-8435|milwaukee packout|packout base)\b',['Milwaukee','Milwaukee Packout']),
  (r'^ridgid (?:ros|sander)\b',['Ridgid Sander']),
  (r'^ridgid (?:charger|battery)\b',['Ridgid Batter Charger and Accessories']),
  (r'^(?:\d+[/-]\d+ |\d+ )?spacers?\b',['Shop Accessories']),
  (r'^makita\b',['Makita ROS']),
  (r'^m12\b',['Milwaukee']),
  (r'^cpap\b',[]),
 ]
 for pattern,path in families:
  if re.search(pattern,key) and path in manifest['folders']:return path,'Matching Fusion product family'
 # A brand may occur later as compatibility information; only use leading names.
 for path in sorted((p for p in manifest['folders'] if len(p)==1),key=lambda p:-len(p[0])):
  prefix=normalized_name(path[0])
  if key==prefix or key.startswith(prefix+' '):return path,'Matching Fusion folder name'
 return None,'No confident Fusion folder match'
