import copy,json,sqlite3,tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from design_system.store import Store,IntegrityError,Conflict,model_for
from design_system.backup import Backups,restore_to_new,restore_live,inspect_snapshot,BackupCountdown

class Remote:
    """Fault-injecting test double, never evidence of OneDrive access."""
    def __init__(self):self.data={};self.fail=False;self.corrupt=False
    def put(self,key,data):
        if self.fail:raise OSError('quota exceeded')
        self.data[key]=data
    def get(self,key):return self.data[key]+(b'!' if self.corrupt else b'')
    def delete_snapshot(self,sid):
        if self.fail:raise OSError('provider unavailable')
        self.data={k:v for k,v in self.data.items() if not k.startswith('Backups/'+sid+'/')}

class Foundation(unittest.TestCase):
    def test_store_lease_blocks_overlapping_restore_or_backup(self):
        from design_system.lease import Lease
        with self.assertRaises(Conflict):Lease(self.store.root,timeout=.1)
        self.store.close();lease=Lease(self.root/'live',timeout=.1);lease.close();self.store=Store(self.root/'live')
    def test_invented_valid_stl_and_cross_project_head_are_rejected(self):
        model=model_for(self.asset);model['last_valid_stl']=self.asset
        with self.assertRaises(IntegrityError):self.store.checkpoint(self.project,self.v1,model)
        other=self.store.branch(self.v1,'Independent')
        with self.assertRaises(sqlite3.IntegrityError):self.store.db.execute('UPDATE projects SET head=? WHERE id=?',(self.v1,other))
    def test_unknown_units_cannot_silently_bind_mm_standard(self):
        head=self.store.checkpoint(self.project,self.v1,model_for(self.asset,'unknown'))
        sid=self.standard()
        with self.assertRaises(IntegrityError):self.store.bind_standard(self.project,'body',sid,head,owner_confirmed=True)
        self.assertEqual(self.store.project(self.project)['head'],head)
    def test_windows_credential_cache_roundtrip(self):
        from design_system.connection import protected
        import os
        if os.name!='nt':self.skipTest('Windows only')
        data=b'harmless credential protection test fixture'
        encrypted=protected(data);self.assertNotEqual(encrypted,data);self.assertEqual(protected(encrypted,True),data)
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.store=Store(self.root/'live');self.backups=Backups(self.store,self.root/'backups')
        self.asset=self.store.put(b'preserved geometry fixture');self.project=self.store.create_project('Charger')
        self.v1=self.store.checkpoint(self.project,None,model_for(self.asset),'Initial')
    def tearDown(self):
        try:self.store.close()
        except Exception:pass
        self.tmp.cleanup()
    def standard(self,asset=None,previous=None):
        sid=self.store.standard_candidate('cleat','mount',asset or self.asset,{'spacing':29.5},'test fixture, not a real owner standard',previous)
        self.store.confirm_standard(sid,'Explicit test confirmation',True);return sid
    def test_import_original_is_byte_exact_and_immutable(self):
        p=self.root/'sample.stl';p.write_bytes(b'source mesh');result=self.store.import_file(p)
        baseline=self.store.project(result['project_id']);before=p.read_bytes()
        with self.assertRaises(IntegrityError):self.store.checkpoint(baseline['id'],baseline['head'],model_for(self.asset))
        self.assertEqual(before,p.read_bytes());self.assertEqual(self.store.list_library()[0]['review_status'],'pending')
        self.assertEqual(result,self.store.import_file(p));self.assertEqual(self.store.list_library()[0]['classification'],'mesh_reference')
        with self.assertRaises(IntegrityError):self.store.review(result['id'],'auto')
    def test_branch_isolation_stale_write_and_reopen(self):
        branch=self.store.branch(self.v1,'Variant');v=self.store.project(branch)['head'];h=self.store.put(b'new body')
        self.store.checkpoint(branch,v,model_for(h));self.assertEqual(self.store.project(self.project)['head'],self.v1)
        with self.assertRaises(Conflict):self.store.checkpoint(branch,v,model_for(h))
        self.store.close();self.store=Store(self.root/'live');self.assertEqual(self.store.asset(self.asset),b'preserved geometry fixture');self.store.verify()
    def test_direct_mutation_cannot_overwrite_versions_or_standard(self):
        sid=self.standard()
        for sql,args in [('UPDATE versions SET model=? WHERE id=?',('{}',self.v1)),('DELETE FROM versions WHERE id=?',(self.v1,)),('UPDATE standards SET definition=? WHERE id=?',('{}',sid))]:
            with self.assertRaises(sqlite3.IntegrityError):self.store.db.execute(sql,args)
    def test_standard_drift_missing_component_scale_and_invented_pass_rejected(self):
        sid=self.standard();head=self.store.bind_standard(self.project,'body',sid,self.v1,owner_confirmed=True)
        model=self.store.version(head)['model'];other=self.store.put(b'altered holes')
        mutations=[]
        m=copy.deepcopy(model);m['components'][0]['asset']=other;mutations.append(m)
        m=copy.deepcopy(model);m['components']=[];mutations.append(m)
        m=copy.deepcopy(model);m['components'][0]['transform'][0]=2;mutations.append(m)
        m=copy.deepcopy(model);m['geometry_status']='validated';mutations.append(m)
        for m in mutations:
            with self.assertRaises(IntegrityError):self.store.checkpoint(self.project,head,m)
        self.assertEqual(self.store.project(self.project)['head'],head)
    def test_standard_revision_does_not_migrate_history_and_old_branch_works(self):
        sid=self.standard();v2=self.store.bind_standard(self.project,'body',sid,self.v1,owner_confirmed=True)
        other=self.store.put(b'new global geometry');sid2=self.standard(other,sid)
        self.assertEqual(self.store.version(v2)['model']['components'][0]['standard_version'],sid)
        self.store.bind_standard(self.project,'body',sid2,v2,owner_confirmed=True)
        oldbranch=self.store.branch(v2,'Old standard');v=self.store.version(self.store.project(oldbranch)['head'])
        self.assertEqual(v['model']['components'][0]['asset'],self.asset)
        self.store.rollback(self.project,v2,True);self.assertEqual(self.store.project(self.project)['head'],v2)
    def test_project_override_does_not_change_global_standard(self):
        sid=self.standard();h=self.store.put(b'longer approved project-only fixture')
        definition=json.loads(self.store.search_standards()[0]['definition']);original=copy.deepcopy(definition);definition['geometry_asset']=h
        head=self.store.bind_standard(self.project,'body',sid,self.v1,definition,'Longer hardware for this project only',True)
        self.assertEqual(json.loads(self.store.search_standards()[0]['definition']),original)
        branch=self.store.branch(head,'Keep override');self.assertEqual(self.store.version(self.store.project(branch)['head'])['model']['components'][0]['asset'],h)
    def test_milestones_only_explicit_log_edits_preserve_original_and_rename_ids(self):
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM milestones').fetchone()[0],0)
        self.store.milestone(self.project,'Fit reference');self.store.pin(self.v1)
        event=self.store.history(self.project)[0];self.store.annotate_log(event['id'],'Corrected note');self.assertEqual(self.store.history(self.project)[0],event)
        self.store.rename(self.project,'New name');self.assertEqual(self.store.project(self.project)['folder_name'],'Charger')
        with self.assertRaises(IntegrityError):self.store.rename(self.project,'Another',True)
    def test_missing_and_corrupt_assets_fail_closed(self):
        self.store.asset_path(self.asset).write_bytes(b'corrupt')
        with self.assertRaises(IntegrityError):self.store.verify()
        with self.assertRaises(IntegrityError):self.backups.create()
        self.assertEqual(self.backups.status()[0]['status'],'failed')
    def test_snapshot_restores_all_records_and_assets_after_source_changes(self):
        sid=self.standard();v=self.store.bind_standard(self.project,'body',sid,self.v1,owner_confirmed=True);self.store.milestone(self.project,'Locked');self.store.pin(v)
        snapshot=self.backups.create();self.store.rename(self.project,'Later name')
        target=self.root/'restored';restore_to_new(snapshot,target,True);restored=Store(target)
        try:
            self.assertEqual(restored.project(self.project)['name'],'Charger');self.assertEqual(restored.project(self.project)['head'],v)
            self.assertEqual(restored.asset(self.asset),b'preserved geometry fixture');self.assertTrue(restored.verify());self.assertEqual(len(restored.search_standards()),1)
        finally:restored.close()
        with self.assertRaises(IntegrityError):restore_to_new(snapshot,target,True)
    def test_restore_requires_confirmation_and_live_restore_keeps_safety(self):
        snap=self.backups.create()
        with self.assertRaises(IntegrityError):restore_to_new(snap,self.root/'no')
        self.store.rename(self.project,'Later accepted work');r=restore_live(self.store,self.backups,snap,True)
        self.store=Store(r['root']);self.assertEqual(self.store.project(self.project)['name'],'Charger')
        previous=Store(r['previous_store'])
        try:self.assertEqual(previous.project(self.project)['name'],'Later accepted work')
        finally:previous.close()
        inspect_snapshot(r['safety_snapshot'])
    def test_interrupted_snapshot_cannot_be_restored_and_prior_survives(self):
        good=self.backups.create()
        for point in ('after_database','before_complete'):
            def fail(stage):
                if stage==point:raise OSError('simulated interruption')
            with self.assertRaises(OSError):self.backups.create(fail)
        inspect_snapshot(good)
        for staging in self.backups.root.glob('.staging-*'):
            with self.assertRaises(IntegrityError):inspect_snapshot(staging)
    def test_corrupt_snapshot_never_changes_live_store(self):
        snap=self.backups.create();(snap/'System/record.sqlite').write_bytes(b'corrupt')
        with self.assertRaises(IntegrityError):restore_live(self.store,self.backups,snap,True)
        self.assertEqual(self.store.project(self.project)['head'],self.v1);self.store.verify()
    def test_missing_dependency_even_with_rehashed_manifest_is_rejected(self):
        from design_system.store import canonical,digest
        snap=self.backups.create();m=json.loads((snap/'manifest.json').read_text());m['files'].pop('Assets/'+self.asset[:2]+'/'+self.asset)
        raw=canonical(m).encode();(snap/'manifest.json').write_bytes(raw);(snap/'COMPLETE').write_text(digest(raw))
        with self.assertRaises(IntegrityError):inspect_snapshot(snap)
    def test_remote_readback_and_errors_are_truthful(self):
        snap=self.backups.create();remote=Remote();remote.fail=True
        with self.assertRaises(OSError):self.backups.publish(snap,remote)
        self.assertEqual(self.backups.status()[0]['status'],'sync_error');remote.fail=False;remote.corrupt=True
        with self.assertRaises(IntegrityError):self.backups.publish(snap,remote)
        remote.corrupt=False;self.backups.publish(snap,remote);self.assertEqual(self.backups.status()[0]['status'],'remote_verified')
        fetched=self.backups.fetch_remote(snap.name,remote,self.root/'download');restore_to_new(fetched,self.root/'cloud-test-restore',True)
    def test_daily_catchup_retention_and_countdown_do_not_authorize_edits(self):
        self.assertTrue(self.backups.due());clock=[0];timer=BackupCountdown(self.backups,lambda:clock[0]);timer.start();clock[0]=9;self.assertIsNone(timer.tick());clock[0]=10;self.assertIsNotNone(timer.tick());self.assertIsNone(timer.tick())
        self.assertFalse(self.backups.due());self.assertTrue(self.backups.due(datetime.now(timezone.utc)+timedelta(days=2)))
        self.assertEqual(self.store.project(self.project)['head'],self.v1);self.assertEqual(self.backups.retention_candidates(),[])
    def test_restore_crash_journal_recovers_original_before_empty_store_creation(self):
        import os
        previous=self.root/'pre-restore-test';self.store.close();os.rename(self.root/'live',previous)
        (self.root/'.restore-live.json').write_text(json.dumps({'root':str(self.root/'live'),'previous':str(previous),'candidate':str(self.root/'restore-candidate-test'),'confirmed':True}))
        self.store=Store(self.root/'live');self.assertEqual(self.store.project(self.project)['head'],self.v1)
    def test_retention_requires_new_verified_backup_and_preserves_latest(self):
        remote=Remote();old=self.backups.create();self.backups.publish(old,remote)
        date=(datetime.now(timezone.utc)-timedelta(days=45)).isoformat()
        self.store.db.execute('UPDATE backup_runs SET finished=? WHERE id=?',(date,old.name))
        new=self.backups.create();self.assertEqual(self.backups.prune(remote),[]);self.assertTrue(old.exists())
        self.backups.publish(new,remote);self.assertEqual(self.backups.prune(remote),[old.name]);self.assertTrue(new.exists());inspect_snapshot(new)
    def test_local_onedrive_folder_cannot_claim_remote_success(self):
        from design_system.onedrive import SyncFolder
        snap=self.backups.create()
        with self.assertRaises(IntegrityError):self.backups.publish(snap,SyncFolder(self.root/'sync'))
        self.assertEqual(self.backups.status()[0]['status'],'sync_error')
    def test_candidate_standards_cannot_bind_without_confirmation(self):
        sid=self.store.standard_candidate('Unknown cleat','candidate',self.asset,{},'unverified source')
        with self.assertRaises(IntegrityError):self.store.bind_standard(self.project,'body',sid,self.v1,owner_confirmed=True)
    def test_failed_transaction_leaves_head_and_records_intact(self):
        count=self.store.db.execute('SELECT COUNT(*) FROM versions').fetchone()[0]
        with self.assertRaises(RuntimeError):
            with self.store.transaction():
                self.store._version(self.project,self.v1,model_for(self.asset),'Not committed');raise RuntimeError('power interruption before commit')
        self.assertEqual(self.store.project(self.project)['head'],self.v1);self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM versions').fetchone()[0],count)

if __name__=='__main__':unittest.main(verbosity=2)
