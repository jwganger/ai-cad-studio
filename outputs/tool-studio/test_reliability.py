import unittest,tempfile,copy,json
from pathlib import Path
from unittest.mock import patch
from tool_store import ReleaseStore,create,save,read,dispatch,Conflict
from tool_reliability import preflight

class ReliabilityTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.s=ReleaseStore(self.root);self.d=create(self.s,{'name':'Recovery fixture'})
 def tearDown(self):self.s.close();self.tmp.cleanup()
 def action(self,action,**extra):
  self.d=dispatch(self.s,{'action':'tool_'+action,'project':self.d['id'],'serial':self.d['serial'],**extra});return self.d
 def test_geometry_pose_settings_recover_together_after_reopen(self):
  self.d.update(current='first',revisions=[{'id':'first'},{'id':'second'}],holder_position={'translation':[1,2,3],'rotation':[0,90,0]},mate={'fixture':True},viewer_settings={'view-angle':'back'},protections=[{'id':'mount'}]);save(self.s,self.d,self.d['serial'])
  baseline=copy.deepcopy(self.d)
  self.d.update(current='second',holder_position={'translation':[8,0,0],'rotation':[0,0,0]},mate=None,viewer_settings={'view-angle':'top'},protections=[]);save(self.s,self.d,self.d['serial'])
  self.s.close();self.s=ReleaseStore(self.root);self.d=read(self.s,self.d['id']);self.action('undo_workspace')
  for k in ['current','holder_position','mate','viewer_settings','protections']:self.assertEqual(self.d[k],baseline[k])
  self.assertEqual(len(self.d['revisions']),2);self.action('redo_workspace');self.assertEqual(self.d['current'],'second');self.assertIsNone(self.d['mate'])
 def test_undo_never_restarts_paid_work_or_removes_sources(self):
  self.action('viewer_settings',settings={'view-angle':'top'})
  self.d['sources']=[{'id':'new-upload'}];self.d['work']={'id':'paid','status':'failed','error':'timeout'};save(self.s,self.d,self.d['serial'])
  self.action('undo_workspace');self.assertEqual(self.d['work']['status'],'failed');self.assertEqual(self.d['sources'][0]['id'],'new-upload')
 def test_running_job_blocks_changes_and_recovery(self):
  self.d['work']={'id':'job','status':'running'};save(self.s,self.d,self.d['serial'])
  with self.assertRaises(Conflict):self.action('undo_workspace')
  with self.assertRaises(Conflict):self.action('viewer_settings',settings={})
 def test_new_edit_clears_redo(self):
  self.action('viewer_settings',settings={'view-angle':'top'});self.action('undo_workspace');self.action('viewer_settings',settings={'view-angle':'back'});self.assertEqual(self.d['redo_states'],[])
 def test_old_workspace_restore_is_project_scoped_and_undoable(self):
  self.action('viewer_settings',settings={'view-angle':'top'});old=self.d['serial']
  self.action('viewer_settings',settings={'view-angle':'back'});self.action('restore_workspace',checkpoint=old)
  self.assertEqual(self.d['viewer_settings']['view-angle'],'top');self.action('undo_workspace');self.assertEqual(self.d['viewer_settings']['view-angle'],'back')
 def test_preflight_detects_missing_file_and_unconfirmed_scale(self):
  h=self.s.put(b'fixture');self.d['sources']=[{'asset':h,'name':'video'}]
  self.assertFalse(preflight(self.s,self.d)['missing_files']);self.s.asset_path(h).unlink()
  p=preflight(self.s,self.d);self.assertEqual(p['missing_files'],['Source: video']);self.assertTrue(p['warnings'])
 def test_failed_connection_is_explicit_without_geometry_change(self):
  import tool_jobs
  with patch('tool_jobs.threading.Thread') as thread:self.action('health')
  args=thread.call_args.kwargs['args'];self.s.close()
  with patch('tool_jobs.provider.available',side_effect=RuntimeError('network')):tool_jobs.worker(*args)
  self.s=ReleaseStore(self.root);self.d=read(self.s,self.d['id'])
  self.assertFalse(self.d['health']['ai_reachable']);self.assertIsNone(self.d['current']);self.assertIn('failed',self.d['work']['outcome']);self.assertIn('finished',self.d['work'])
 def test_restart_marks_interrupted_without_replay(self):
  import tool_api
  self.d['work']={'id':'job','kind':'tool_demo','status':'running'};save(self.s,self.d,self.d['serial']);tool_api.recover(self.s)
  self.assertEqual(read(self.s,self.d['id'])['work']['status'],'interrupted')

if __name__=='__main__':unittest.main()
