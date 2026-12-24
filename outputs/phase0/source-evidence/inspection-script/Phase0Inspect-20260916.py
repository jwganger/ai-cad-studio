"""Local read-only Fusion inspection. No design changes, cloud saves, or uploads."""
import adsk.core
import adsk.fusion
import json
import re
import traceback
from pathlib import Path
from datetime import datetime

DEST = Path(__file__).resolve().parent.parent / 'fusion-component-evidence'

def run(context):
    app = adsk.core.Application.get()
    out = DEST / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    out.mkdir(parents=True, exist_ok=False)
    records = []
    try:
        for doc in list(app.documents):
            if not any(n in doc.name for n in ('DCB115 Hanger', 'Milwaukee Packout Cleat', 'Bosch Battery Holder 1')):
                continue
            design = adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType'))
            if not design:
                continue
            entry = {'document': doc.name, 'modified_before': doc.isModified, 'components': []}
            records.append(entry)
            df = doc.dataFile
            entry['saved_version'] = df.versionNumber if df else None
            archive = out / (re.sub(r'[^A-Za-z0-9_.-]+', '_', doc.name) + '.f3d')
            entry['archive_success'] = design.exportManager.execute(design.exportManager.createFusionArchiveExportOptions(str(archive)))
            if df:
                folder = df.parentFolder
                candidates = []
                for item in folder.dataFiles:
                    if any(word in item.name.lower() for word in ('packout','dcb115','bosch battery')):
                        candidates.append({'name':item.name,'version':item.versionNumber})
                entry['related_folder_candidates'] = candidates
            for i, comp in enumerate(design.allComponents):
                c = {'name': comp.name, 'bodies': []}
                entry['components'].append(c)
                for body in comp.bRepBodies:
                    box = body.preciseBoundingBox
                    props = body.getPhysicalProperties(adsk.fusion.CalculationAccuracy.HighCalculationAccuracy)
                    c['bodies'].append({'name': body.name, 'solid': body.isSolid,
                        'faces': body.faces.count, 'visible': body.isVisible,
                        'revision': body.revisionId, 'volume_mm3': props.volume * 1000,
                        'bounds_mm': [[p.x*10,p.y*10,p.z*10] for p in [box.minPoint,box.maxPoint]]})
                if c['bodies']:
                    name = re.sub(r'[^A-Za-z0-9_.-]+', '_', doc.name + '_' + str(i) + '_' + comp.name)
                    dest = out / (name + '.step')
                    c['step'] = dest.name
                    c['export_success'] = design.exportManager.execute(design.exportManager.createSTEPExportOptions(str(dest), comp))
                    # Component STEP exports can silently omit hidden geometry.
                    # Copy each body into a disposable direct-design document;
                    # do not toggle visibility or edit the source document.
                    c['body_exports'] = []
                    for j, source_body in enumerate(comp.bRepBodies):
                        if not source_body.faces.count:
                            continue
                        scratch = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
                        try:
                            scratch_design = adsk.fusion.Design.cast(app.activeProduct)
                            scratch_design.designType = adsk.fusion.DesignTypes.DirectDesignType
                            temp = adsk.fusion.TemporaryBRepManager.get().copy(source_body)
                            copied = scratch_design.rootComponent.bRepBodies.add(temp)
                            body_dest = out / (name + '_body_' + str(j) + '.step')
                            success = scratch_design.exportManager.execute(scratch_design.exportManager.createSTEPExportOptions(str(body_dest), scratch_design.rootComponent))
                            if 'DCB115' in doc.name and source_body.faces.count > 900:
                                stl = out / (name + '_body_' + str(j) + '_NATIVE_REFERENCE_NOT_FOR_PRINT.stl')
                                opts = scratch_design.exportManager.createSTLExportOptions(copied,str(stl))
                                opts.meshRefinement = adsk.fusion.MeshRefinementSettings.MeshRefinementHigh
                                scratch_design.exportManager.execute(opts)
                            c['body_exports'].append({'body_index':j,'file':body_dest.name,'success':success,'copied_volume_mm3':copied.volume*1000})
                        finally:
                            scratch.close(False)
            entry['modified_after'] = doc.isModified
        (out / 'native-inspection.json').write_text(json.dumps(records, indent=2), encoding='utf-8')
        app.userInterface.messageBox('Phase 0 read-only inspection complete.\n' + str(out))
    except:
        (out / 'error.txt').write_text(traceback.format_exc(), encoding='utf-8')
        (out / 'partial-inspection.json').write_text(json.dumps(records, indent=2), encoding='utf-8')
        app.userInterface.messageBox('Phase 0 inspection stopped. Diagnostic saved in task workspace.\n' + traceback.format_exc())
