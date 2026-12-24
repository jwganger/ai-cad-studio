"""Phase 0 inbound source alternatives and archive-open test. No source saves."""
import adsk.core,adsk.fusion,json,traceback
from pathlib import Path
from datetime import datetime
ROOT=Path(__file__).resolve().parents[2]
def run(context):
 app=adsk.core.Application.get();out=ROOT/'work'/('source-alternatives-'+datetime.now().strftime('%Y%m%d-%H%M%S'));out.mkdir()
 records=[];originals=list(app.documents)
 def persist(): (out/'evidence.json').write_text(json.dumps(records,indent=2))
 try:
  cleats=[d for d in originals if d.name=='Milwaukee Packout Cleat']
  if len(cleats)==1:
   files=[f for f in cleats[0].dataFile.parentFolder.dataFiles if f.name=='Milwaukee Packout Base']
   if len(files)==1:
    d=app.documents.open(files[0],False)
    try:
     design=adsk.fusion.Design.cast(d.products.itemByProductType('DesignProductType'));r={'kind':'Packout base acquisition','version':d.dataFile.versionNumber,'modified_before':d.isModified};records.append(r)
     r['archive']=design.exportManager.execute(design.exportManager.createFusionArchiveExportOptions(str(out/'Packout_Base.f3d')))
     r['step']=design.exportManager.execute(design.exportManager.createSTEPExportOptions(str(out/'Packout_Base.step')))
     r['modified_after']=d.isModified;persist()
    finally:d.close(False)
  for d in originals:
   if d.name!='DCB115 Hanger':continue
   design=adsk.fusion.Design.cast(d.products.itemByProductType('DesignProductType'))
   bodies=[b for c in design.allComponents for b in c.bRepBodies if b.faces.count==994]
   if len(bodies)!=1:raise ValueError('DCB main body identity ambiguous')
   scratch=app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
   try:
    sd=adsk.fusion.Design.cast(app.activeProduct);sd.designType=adsk.fusion.DesignTypes.DirectDesignType
    sd.rootComponent.bRepBodies.add(adsk.fusion.TemporaryBRepManager.get().copy(bodies[0]))
    result=sd.exportManager.execute(sd.exportManager.createIGESExportOptions(str(out/'DCB115_source.igs'),sd.rootComponent))
    records.append({'kind':'DCB IGES acquisition','export_success':result,'source_modified':d.isModified});persist()
   finally:scratch.close(False)
  archives=ROOT/'work/fusion-component-evidence/20260916-044508-559413'
  for name in ['Milwaukee_Packout_Cleat','Bosch_Battery_Holder_1']:
   imported=app.importManager.importToNewDocument(app.importManager.createFusionArchiveImportOptions(str(archives/(name+'.f3d'))))
   try:
    design=adsk.fusion.Design.cast(imported.products.itemByProductType('DesignProductType'))
    bodies=[b for c in design.allComponents for b in c.bRepBodies if b.faces.count]
    records.append({'kind':'archive reopen in disposable local document','source':name,'bodies':[{'faces':b.faces.count,'volume_mm3':b.getPhysicalProperties(adsk.fusion.CalculationAccuracy.HighCalculationAccuracy).volume*1000} for b in bodies],'timeline_features':design.timeline.count})
    persist()
   finally:imported.close(False)
  records.append({'kind':'original document status','documents':[{'name':d.name,'modified':d.isModified} for d in originals]});persist()
  app.userInterface.messageBox('Phase 0 source checks complete.\n'+str(out))
 except:
  (out/'error.txt').write_text(traceback.format_exc());persist();app.userInterface.messageBox('Phase 0 source checks stopped; diagnostic saved.\n'+traceback.format_exc())
