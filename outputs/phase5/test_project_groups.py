import sys,json,sqlite3,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[0]))
from project_groups import group_jobs,collapse_projects
class GroupingTests(unittest.TestCase):
 def job(self,i,parent=None,status='ready'):
  return dict(id=i,created=i,request=json.dumps({'parent_job':parent,'name':'Same name','capture':'same-video'}),status=status,result=json.dumps({'project':i}))
 def test_explicit_lineage_only(self):
  g=group_jobs([self.job('a'),self.job('b','a'),self.job('c','a'),self.job('d')]);self.assertEqual(set(g),{'a','d'});self.assertEqual([j['id'] for j in g['a']],['c','b','a'])
 def test_shared_cycle_and_missing_parent(self):
  jobs=[self.job('a','d'),self.job('d','c'),self.job('c','d'),self.job('x','missing'),self.job('y','x')]
  self.assertEqual({k:[j['id'] for j in items] for k,items in group_jobs(jobs).items()},{'c':['d','c','a'],'x':['y','x']})
 def test_nested_revisions_and_cycles(self):
  self.assertEqual(len(group_jobs([self.job('a'),self.job('b','a'),self.job('c','b')])),1)
  self.assertEqual(len(group_jobs([self.job('a','b'),self.job('b','a')])),1)
 def test_latest_ready_and_stable_identity(self):
  jobs=[self.job('a'),self.job('b','a'),self.job('c','b','failed')]
  p=[dict(id=i,name=i,pending=1,href='/video?job='+i) for i in ['a','b']]
  original=json.dumps(p);out=collapse_projects(p,jobs)
  self.assertEqual(len(out),1);self.assertEqual(out[0]['id'],'a');self.assertEqual(out[0]['href'],'/video?job=b');self.assertEqual(out[0]['pending'],2);self.assertEqual(len(out[0]['attempts']),2);self.assertEqual(json.dumps(p),original)
 def test_live_grouping_preserves_records(self):
  import home_api
  import tempfile
  from release_store import ReleaseStore
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
  root=Path(tmp.name)/'store'
  store=ReleaseStore(root)
  try:
   for i in range(4):
    key=str(i)
    store.db.execute("INSERT INTO projects VALUES(?,?,?,?,?,?)",(key,('Bauer synthetic ' if i<3 else 'Separate synthetic ')+key,key,0,key,key))
    source=json.dumps(dict(kind='video_shape',parent_job=str(i-1) if i in [1,2] else None))
    result=json.dumps(dict(project=key,proposal=key))
    store.db.execute("INSERT INTO p5_jobs VALUES(?,?,NULL,?,'ready',?,NULL,?)",(key,key,source,result,key))
  finally:store.close()
  db=sqlite3.connect(root/'record.sqlite')
  before=list(db.iterdump());out=home_api.snapshot(root);after=list(db.iterdump());db.close()
  self.assertEqual(before,after);self.assertEqual(len(out['projects']),2)
  b=next(p for p in out['projects'] if p['name'].startswith('Bauer'));self.assertGreaterEqual(len(b['attempts']),3);self.assertEqual(b['href'],b['attempts'][0]['href'])
if __name__=='__main__':unittest.main()
