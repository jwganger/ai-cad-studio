"""Read-only home dashboard; no geometry, approval, or capture mutations."""
import sqlite3,json
from project_groups import collapse_projects
from urllib.parse import quote

def snapshot(root):
 db=sqlite3.connect((root/'record.sqlite').resolve().as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
 try:
  db.execute('BEGIN')
  rows=[dict(r) for r in db.execute('SELECT p.*,COALESCE((SELECT MAX(created) FROM events e WHERE e.project_id=p.id),p.created) AS updated FROM projects p LEFT JOIN library l ON l.project_id=p.id WHERE l.id IS NULL ORDER BY updated DESC,p.created DESC')]
  video={}
  for r in db.execute("SELECT id,result,created FROM p5_jobs WHERE status='ready' AND json_extract(request,'$.kind')='video_shape' ORDER BY created DESC"):
   d=json.loads(r['result']);video.setdefault(d['project'],{'job':r['id'],'proposal':d['proposal']})
  family={r[0] for r in db.execute('SELECT project_id FROM p4_projects')};release={r[0] for r in db.execute('SELECT project_id FROM p5_projects')}
  pending={}
  for r in db.execute('SELECT p.project_id,COUNT(*) n FROM p2_proposals p LEFT JOIN p2_decisions d ON d.proposal_id=p.id LEFT JOIN p4_discarded x ON x.option_id=p.id WHERE d.proposal_id IS NULL AND x.option_id IS NULL GROUP BY p.project_id'):pending[r[0]]=r[1]
  devices=[];seen=set()
  for r in db.execute("SELECT project_id,payload,created FROM events WHERE kind='device_reference_bundle' ORDER BY created DESC"):
   d=json.loads(r['payload']);key=d['identity_key']
   if key in seen:continue
   seen.add(key);devices.append({'id':r['project_id'],'name':d['identity']['manufacturer']+' '+d['identity']['model'],'type':'Device references','status':'Not verified','updated':r['created'],'detail':str(len(d['images']))+' reference images','href':'/devices?project='+r['project_id']})
  projects=[]
  for r in rows:
   if not r['head']:continue
   pid=r['id'];v=video.get(pid);kind='Video design' if v else 'Product family' if pid in family else 'Insert / release' if pid in release else 'Project'
   href='/video?job='+v['job'] if v else '/families?project='+pid if pid in family else '/release?project='+pid if pid in release else '/phone?project='+pid
   projects.append({'id':pid,'name':r['name'],'type':kind,'updated':r['updated'],'href':href,'pending':pending.get(pid,0),'status':'Review needed' if pending.get(pid) else 'Saved project','detail':'Previous versions retained'})
  jobs=[dict(j) for j in db.execute("SELECT * FROM p5_jobs WHERE json_extract(request,'$.kind')='video_shape'")]
  projects=collapse_projects(projects,jobs)
  tools={}
  for row in db.execute("SELECT project_id,payload FROM events WHERE kind='tool_state' ORDER BY rowid DESC"):
   tools.setdefault(row['project_id'],json.loads(row['payload']))
  for p in projects:
   if p['id'] in tools:
    tool=tools[p['id']];p.update(name=tool['identity']['name'],type='Tool',href='/tool?project='+p['id'],pending=int(bool(tool['proposal'])),status='Completed tool' if tool['status']=='completed' else 'Tool in progress',detail='Shape first · measurements last')
  recordings=[{'id':r['id'],'name':r['name'],'type':'Recording','status':'Saved recording','updated':r['created'],'detail':r['project_name'],'href':('/api/recording?preview=1&id=' if r['mime'].startswith('image/') else '/play?id=')+r['id']} for r in db.execute('SELECT c.id,c.created,u.name,u.mime,p.name project_name FROM p3_captures c JOIN p3_uploads u ON u.id=c.id JOIN projects p ON p.id=c.project_id LEFT JOIN p3_detach d ON d.capture_id=c.id WHERE d.capture_id IS NULL ORDER BY c.created DESC')]
  library=[{'id':r['id'],'name':r['source_name'],'type':'Library','status':r['source_format'].upper(),'detail':r['classification'],'href':'/phone?panel=library&q='+quote(r['source_name'])} for r in db.execute('SELECT id,source_name,source_format,classification FROM library ORDER BY source_name')]
  backup=db.execute('SELECT finished,status FROM backup_runs ORDER BY started DESC LIMIT 1').fetchone()
  return {'projects':projects,'devices':devices,'recordings':recordings,'library':library,'pending':sum(p['pending'] for p in projects),'backup':dict(backup) if backup else None}
 finally:db.close()
