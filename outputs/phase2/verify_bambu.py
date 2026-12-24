import zipfile,xml.etree.ElementTree as ET,json,sys
from pathlib import Path
import numpy as np,trimesh
from constants import ROOT
p=ROOT/'work/phase2-bambu-check.3mf';source=ROOT/'work/phase2-browser-jobs/439ba430d45a4882921d888a6996b517/model.stl'
evidence=ROOT/'outputs/phase2/bambu-import-evidence.json'
if len(sys.argv)==4:p,source,evidence=map(Path,sys.argv[1:])
objects=[]
with zipfile.ZipFile(p) as z:
    for name in z.namelist():
        if not name.endswith('.model'):continue
        tree=ET.fromstring(z.read(name));verts=[list(map(float,[v.attrib['x'],v.attrib['y'],v.attrib['z']])) for v in tree.iter() if v.tag.endswith('}vertex')]
        if verts:objects.append({'file':name,'units':tree.attrib.get('unit','millimeter'),'vertices':len(verts),'triangles':sum(1 for v in tree.iter() if v.tag.endswith('}triangle')),'extents_mm':np.ptp(verts,axis=0).tolist()})
m=trimesh.load_mesh(source);error=max(abs(np.array(objects[0]['extents_mm'])-m.extents))
r={'passed':bool(len(objects)==1 and objects[0]['units']=='millimeter' and error<.001 and objects[0]['triangles']==len(m.faces)),'method':'Installed Bambu Studio command-line STL import and 3MF re-export; no slicing, printing or transmission','source_stl':str(source),'bambu_roundtrip':objects,'stl_extents_mm':m.extents.tolist(),'max_extent_error_mm':float(error),'cli_reference':'https://github.com/bambulab/BambuStudio/wiki/Command-Line-Usage'}
evidence.write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2));assert r['passed']
