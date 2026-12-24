"""Read local Packout archive into a disposable document; export body copies."""
import adsk.core,adsk.fusion,json,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def run(context):
 app=adsk.core.Application.get();out=ROOT/'work/packout-body-evidence';out.mkdir(exist_ok=True);rows=[];doc=None
 try:
  archive=ROOT/'work/source-alternatives-20260916-045120/Packout_Base.f3d'
  doc=app.importManager.importToNewDocument(app.importManager.createFusionArchiveImportOptions(str(archive)))
  design=adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType'))
  for i,c in enumerate(design.allComponents):
   for j,b in enumerate(c.bRepBodies):
    if not b.faces.count:continue
    box=b.preciseBoundingBox;r={'component':c.name,'body':b.name,'faces':b.faces.count,'volume_mm3':b.volume*1000,'bounds_mm':[[p.x*10,p.y*10,p.z*10] for p in [box.minPoint,box.maxPoint]]};rows.append(r)
    scratch=app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
     sd=adsk.fusion.Design.cast(app.activeProduct);sd.designType=adsk.fusion.DesignTypes.DirectDesignType;sd.rootComponent.bRepBodies.add(adsk.fusion.TemporaryBRepManager.get().copy(b))
     target=out/('Packout_Base_'+str(i)+'_'+str(j)+'.step');r['file']=target.name;r['export_success']=sd.exportManager.execute(sd.exportManager.createSTEPExportOptions(str(target),sd.rootComponent))
    finally:scratch.close(False)
  (out/'native-inspection.json').write_text(json.dumps(rows,indent=2));app.userInterface.messageBox('Packout body copies acquired without saving or replacing source files.')
 except:
  (out/'error.txt').write_text(traceback.format_exc());app.userInterface.messageBox('Inspection stopped.\n'+traceback.format_exc())
 finally:
  if doc:doc.close(False)
