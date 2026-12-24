"""Project-scoped tool reads. Arbitrary asset hashes are never accepted."""
import json
from tool_store import *
import sqlite3
from functools import lru_cache
@lru_cache(maxsize=4)
def cad_corners(step,include_edges=True):
    from OCP.STEPControl import STEPControl_Reader
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_VERTEX
    from OCP.TopoDS import TopoDS
    from OCP.BRep import BRep_Tool
    import tempfile,os
    with tempfile.NamedTemporaryFile(suffix='.step',delete=False) as f:
        f.write(step);name=f.name
    try:
        reader=STEPControl_Reader()
        if int(reader.ReadFile(name))!=1:raise ValueError('Unable to read CAD corners')
        reader.TransferRoots();ex=TopExp_Explorer(reader.OneShape(),TopAbs_VERTEX);points={}
        while ex.More():
            p=BRep_Tool.Pnt_s(TopoDS.Vertex_s(ex.Current()));v=[p.X(),p.Y(),p.Z()]
            points.setdefault(tuple(round(x,7) for x in v),v);ex.Next()
        result={'corners':[{'id':str(i),'point':v} for i,v in enumerate(points.values())]}
        if include_edges:
            from edge_topology import edges,chain_records
            result['edges']=chain_records(reader.OneShape())
            from manual_geometry import face_descriptor,planar_surface_frame
            from OCP.TopAbs import TopAbs_FACE
            faces=TopExp_Explorer(reader.OneShape(),TopAbs_FACE);mapping={};frames={}
            while faces.More():
                face=TopoDS.Face_s(faces.Current());mapping[face_descriptor(face)]=list(edges(face));frames[face_descriptor(face)]=planar_surface_frame(face);faces.Next()
            result['face_edges']=mapping;result['surface_frames']=frames
        return result
    finally:os.unlink(name)


@lru_cache(maxsize=4)
def history_topology(base,operations):
    # Rebuild the original recipe, not its STEP export: STEP conversion can
    # approximate spline faces and change topology hashes. Never alter assets.
    import subprocess,sys,tempfile
    with tempfile.TemporaryDirectory(prefix='studio-face-topology-') as tmp:
        root=Path(tmp);recipe={'operations':json.loads(operations)}
        if base:
            (root/'base.step').write_bytes(base);recipe['base_step']=str(root/'base.step')
        (root/'recipe.json').write_text(json.dumps(recipe),encoding='utf-8')
        result=subprocess.run([sys.executable,str(Path(__file__).with_name('command_preview.py')),str(root/'recipe.json'),str(root/'view.json')],capture_output=True,timeout=60,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode:raise IntegrityError('Could not recover face selection topology from the original design history')
        view=json.loads((root/'view.json').read_text(encoding='utf-8'))
        from face_topology import index_faces
        return {'faces':index_faces(view['faces']),'edge_rows':view['edges'],'edges':{(e.get('body'),e['id']):e.get('tangent_chain_ids',[e['id']]) for e in view['edges']}}


def history_face_edges(base,operations):
    return history_topology(base,operations)['faces']


class Reader(ReleaseStore):
    def __init__(self,root):
        self.root=Path(root).resolve();self.blobs=self.root/'assets'
        self.db=sqlite3.connect((self.root/'record.sqlite').as_uri()+'?mode=ro',uri=True)
        self.db.row_factory=sqlite3.Row;self.db.execute('BEGIN')
    def close(self):self.db.close()

def get(s,path,q):
    if path=='/api/tools':return all_tools(s),'application/json'
    d=read(s,q['project'][0])
    if path=='/api/tool':
        from tool_reliability import preflight,jobs,recovery_points
        # Correct inherited reports in older open previews without writing history.
        preview = (d.get('proposal') or {}).get('revision')
        base = current(d)
        if preview and base and preview.get('edit_report') == base.get('edit_report') and preview.get('edit_report'):
            from design_review import refresh_report
            refresh_report(s, d, base, preview)
        d['preflight']=preflight(s,d);d['recent_jobs']=jobs(s,d);d['recovery_points']=recovery_points(s,d)
        row=s.db.execute("SELECT payload FROM events WHERE project_id=? AND kind='tool_progress' ORDER BY rowid DESC LIMIT 1",(d['id'],)).fetchone()
        if row and d.get('work'):
            progress=json.loads(row[0])
            if progress.get('job')==d['work']['id'] and d['work']['status'] in ['queued','running']:d['work']['phase']=progress['message']
        if (d.get('work') or {}).get('kind') in ['tool_adapt','tool_holder_design']:
            row=s.db.execute("SELECT payload FROM events WHERE project_id=? AND kind='adapt_progress' ORDER BY rowid DESC LIMIT 1",(d['id'],)).fetchone()
            if row:
                progress=json.loads(row[0])
                if progress.get('job')==d['work']['id']:d['work']['phase']=progress['message']
        d['missing']=readiness(d);d['upload_version']=s.project(d['id'])['head'];return d,'application/json'
    if path=='/api/tool_fit_test':
        design=d.get('holder_design') or {};test=design.get('fit_test')
        active=[d.get('current'),((d.get('proposal') or {}).get('revision') or {}).get('id')]
        if not test or test['revision'] not in active or design.get('status') not in ['preview','kept']:raise IntegrityError('No fit-test section matches the current design')
        if design.get('target_revision')!=d.get('target_tool',{}).get('revision'):raise IntegrityError('The linked battery changed; rebuild the fit-test section')
        file=q.get('file',['view.json'])[0]
        if file not in ['view.json','preview.jpg','model.step','model.stl']:raise IntegrityError('Unsupported fit-test format')
        if file in ['model.step','model.stl'] and not (design.get('scale_confirmed') and d.get('target_tool',{}).get('scale_confirmed')):raise IntegrityError('Confirm the battery scale before exporting a physical fit test')
        raw=s.asset(test['assets'][file])
        return (json.loads(raw) if file=='view.json' else raw),{'view.json':'application/json','preview.jpg':'image/jpeg','model.step':'application/step','model.stl':'model/stl'}[file]
    if path=='/api/tool_source':
        if q.get('format')==['demo']:
            demo=d.get('demonstration')
            if not demo or demo['source']!=q['source'][0]:raise IntegrityError('Video explanation is not ready')
            return s.asset(demo['sheet']),'image/jpeg'
        if q.get('format')==['comparison']:
            match=next((m for m in d.get('visual_review',{}).get('pairs',[]) if m['source_id']==q['source'][0]),None)
            if not match:raise IntegrityError('Comparison not available')
            return s.asset(match['asset']),'image/jpeg'
        src=source_for(d,q['source'][0])
        if src['mime']=='application/pdf' and q.get('format')!=['original']:
            from tool_documents import pages
            return pages(s.asset(src['asset']),src.get('pdf_page',1))[0],'image/jpeg'
        if q.get('format')==['view']:
            if not src.get('mesh_view_asset'):raise IntegrityError('Reference mesh has not been processed')
            return json.loads(s.asset(src['mesh_view_asset'])),'application/json'
        if src['mime'].startswith('image/') and q.get('format')!=['original']:
            from tool_jobs import normalize
            raw,_=normalize(s.asset(src['asset']));return raw,'image/jpeg'
        return s.asset(src['asset']),src['mime']
    if path=='/api/tool_view' and q.get('revision')==['target']:
        target=d.get('target_tool')
        if not target:raise IntegrityError('No linked tool')
        return json.loads(s.asset(target['assets']['view.json'])),'application/json'
    if path=='/api/tool_view' and q.get('revision')==['working']:
        work=d.get('work') or {}
        if work.get('status')!='running' or work.get('base')!=d.get('current') or not work.get('visual_preview'):raise IntegrityError('No current working preview')
        return json.loads(s.asset(work['visual_preview'])),'application/json'
    revision=q.get('revision',['current'])[0]
    rev=d['proposal']['revision'] if revision=='preview' and d['proposal'] else current(d) if revision=='current' else next((x for x in d['revisions'] if x['id']==revision),None)
    if not rev:raise IntegrityError('Unknown tool revision')
    if path=='/api/tool_view':
        view=json.loads(s.asset(rev['assets']['view.json']))
        if not rev.get('manual'):view.update(cad_corners(s.asset(rev['assets']['model.step'])))
        elif 'corners' not in view:view['corners']=cad_corners(s.asset(rev['assets']['model.step']),False)['corners']
        if rev.get('manual') and any('tangent_chain_ids' not in e for e in view.get('edges',[])):
            history=rev['manual'];base=history.get('base_asset');topology=history_topology(s.asset(base) if base else None,json.dumps(history['operations'],sort_keys=True))
            from edge_selection import recover_chains
            recover_chains(view.get('edges',[]),topology['edge_rows'])
        if any('curve_type' not in e for e in view.get('edges',[])):
            # STEP geometry supplies exact circle centers for older saved revisions.
            exact=cad_corners(s.asset(rev['assets']['model.step']))['edges']
            view['circle_centers']=[e['circle'] for e in exact if e.get('circle')]
        if any('edge_ids' not in f or 'surface_frame' not in f for f in view.get('faces',[])):
            history=rev.get('manual')
            if history:
                base=history.get('base_asset');mapping=history_face_edges(s.asset(base) if base else None,json.dumps(history['operations'],sort_keys=True))
                for face in view.get('faces',[]):
                    from face_topology import recover_face
                    recovered=recover_face(face,mapping)
                    if recovered:face.update(recovered)
            else:
                topology=cad_corners(s.asset(rev['assets']['model.step']));mapping=topology['face_edges']
                for face in view.get('faces',[]):
                    if face['id'] in mapping:face['edge_ids']=mapping[face['id']];face['surface_frame']=topology['surface_frames'].get(face['id'])
        return view,'application/json'
    filename=q.get('file',['model.step'])[0]
    if filename not in ['model.step','model.stl','report.json']:raise IntegrityError('Unknown export')
    body=q.get('body',[None])[0]
    assets=rev['assets'] if body is None else rev.get('body_assets',{}).get(body)
    if not assets or filename not in assets:raise IntegrityError('Body export is not available for this revision')
    return s.asset(assets[filename]),{'model.step':'application/step','model.stl':'model/stl','report.json':'application/json'}[filename]

def recover(s):
    # Called once at service startup. Never replay an uncertain paid request.
    for item in all_tools(s):
        d=read(s,item['id'])
        if d.get('work') and d['work']['status'] in ['queued','running']:
            d['work'].update(status='interrupted',finished=now(),error='Processing stopped with the service. Saved sources and previous revisions are intact. Review before trying again.')
            save(s,d,d['serial'])
