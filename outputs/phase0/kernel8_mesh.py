from OCP.STEPControl import STEPControl_Reader
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.StlAPI import StlAPI_Writer
import OCP,json
from pathlib import Path
r=STEPControl_Reader();r.ReadFile('work/dcb-outward-trial/UNAPPROVED_DCB115_outward_2mm.step');r.TransferRoots();s=r.OneShape()
before=BRepCheck_Analyzer(s).IsValid()
m=BRepMesh_IncrementalMesh(s,.02,False,.1,False)
w=StlAPI_Writer();w.ASCIIMode=False;success=w.Write(s,'work/dcb-outward-trial/kernel8_INTERNAL_ONLY.stl')
record={'kernel':OCP.__version__,'valid_before':before,'valid_after_meshing':BRepCheck_Analyzer(s).IsValid(),'mesher_status':m.GetStatusFlags(),'export_returned_success':success}
Path('outputs/phase0/kernel8-mesh-results.json').write_text(json.dumps(record,indent=2));print(record)
