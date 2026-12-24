import unittest,sys,json,tempfile,io
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'outputs/phase3'))
from tool_store import *
from tool_geometry import build
from unittest.mock import patch
from PIL import Image
import tool_jobs,tool_api

def feature(ident='body',size=None):return {'id':ident,'name':ident,'kind':'box','operation':'add','size':size or [20,40,10],'origin':[0,0,0],'rotation':[0,0,0],'profile':[],'rounding':0,'color':'#304050','source_ids':['photo']}

class Tools(unittest.TestCase):
    def setUp(self):
        self.folder=ROOT/'work'/('tool-test-'+uid());self.s=ReleaseStore(self.folder/'data');self.d=create(self.s,{'name':'Synthetic tool'})
    def tearDown(self):self.s.close()
    def action(self,kind,**kw):
        self.d=dispatch(self.s,{'action':'tool_'+kind,'project':self.d['id'],'serial':self.d['serial'],**kw});return self.d
    def attach(self,pid=None,mime='image/jpeg',raw=None):
        if raw is None:
            b=io.BytesIO();Image.new('RGB',(60,60),'red').save(b,'JPEG');raw=b.getvalue()
        pid=pid or self.d['id'];ident=uid();self.s.begin_upload({'id':ident,'project':pid,'version':self.s.project(pid)['head'],'total':len(raw),'mime':mime,'kind':'tool'});self.s.chunk(ident,0,raw);self.s.finish(ident);return ident
    def geometry(self):
        out=self.folder/'cad';record=build({'features':[feature()]},out);assets={n:self.s.put((out/n).read_bytes()) for n in ['model.step','model.stl','view.json','report.json']};rev={'id':uid(),'assets':assets,'features':[feature()],'base_asset':None,'unknowns':[],'bounds':record['bounds'],'created':now(),'note':'fixture','scaled':False};self.d['revisions']=[rev];self.d['current']=rev['id'];save(self.s,self.d,self.d['serial']);return rev
    def job(self,kind,**kw):
        with patch('tool_jobs.threading.Thread') as thread:
            self.action(kind,**kw)
        args=thread.call_args.kwargs['args'];self.s.close();tool_jobs.worker(*args);self.s=ReleaseStore(self.folder/'data');self.d=read(self.s,self.d['id']);return self.d
    def test_stale_save_and_cross_project_source(self):
        old=self.d['serial'];self.action('identity',name='Renamed',brand='Test',model='T1',orientation='Button',confirmed=True)
        with self.assertRaises(Conflict):dispatch(self.s,{'action':'tool_identity','project':self.d['id'],'serial':old})
        other=create(self.s,{'name':'Other'});cap=self.attach(other['id'])
        with self.assertRaises(IntegrityError):self.action('source',capture=cap,view='front')
    def test_uploaded_photo_survives_reopen(self):
        cap=self.attach();self.action('source',capture=cap,view='front');self.s.close();self.s=ReleaseStore(self.folder/'data');d=read(self.s,self.d['id']);self.assertEqual(d['sources'][0]['id'],cap);self.assertTrue(self.s.asset(d['sources'][0]['asset']))
    def test_completion_gates(self):
        with self.assertRaises(IntegrityError):self.action('complete',details_reviewed=True)
    def test_scaling_preserves_features_and_previous_geometry(self):
        rev=self.geometry();cap=self.attach();self.action('source',capture=cap,view='front');self.action('shape_approve');self.action('measurement',source=cap,value_mm=80,feature='Overall depth',axis='y',confirmed=True)
        self.job('scale',measurement=self.d['measurements'][0]['id']);self.assertEqual(self.d['work']['status'],'ready',self.d['work']);proposal=self.d['proposal']['revision'];self.assertAlmostEqual(proposal['bounds'][4]-proposal['bounds'][1],80,places=3);self.assertTrue(all(abs(a-b)<.00001 for a,b in zip(proposal['features'][0]['size'],[40,80,20])));self.action('decide',decision='keep');self.assertEqual(self.d['revisions'][0]['assets'],rev['assets']);self.assertEqual(len(self.d['revisions']),2)
        self.action('restore',revision=rev['id']);self.action('decide',decision='keep');self.assertIsNone(self.d['scale']);self.assertFalse(self.d['shape_approved'])
    def test_conflicting_scale_rejected(self):
        self.geometry();cap=self.attach();self.action('source',capture=cap,view='front');self.action('shape_approve')
        for axis,value in [('y',80),('x',20)]:self.action('measurement',source=cap,value_mm=value,feature=axis,axis=axis,confirmed=True)
        self.job('scale',measurement=self.d['measurements'][0]['id']);self.assertEqual(self.d['work']['status'],'failed');self.assertIsNone(self.d['proposal']);self.assertIn('disagree',self.d['work']['error'])
    @patch('tool_reliability.ai_configured',new=lambda:True)
    def test_ai_photo_reading_requires_confirmation(self):
        cap=self.attach();self.action('source',capture=cap,view='front')
        result={'view':'front','identity_match':'uncertain','quality':'usable','note':'Read contacts','measurements':[{'value_mm':42,'feature':'width','axis':'x','contacts':'Both jaws','readable':True}]}
        with patch('tool_jobs.provider.available',return_value=set()),patch('tool_jobs.choose',return_value={'model':'test'}),patch('tool_jobs.provider.response',return_value=(result,{'id':'fixture'})):
            self.job('analyze',source=cap)
        self.assertEqual(self.d['work']['status'],'ready',self.d['work']);self.assertFalse(self.d['measurements'][0]['confirmed']);self.assertTrue(self.d['work']['receipt_asset'])
    def test_restart_never_replays_paid_work(self):
        self.d['work']={'id':uid(),'status':'running'};save(self.s,self.d,self.d['serial']);tool_api.recover(self.s);self.assertEqual(read(self.s,self.d['id'])['work']['status'],'interrupted')
    def test_protected_cad_face_cannot_be_cut(self):
        out=self.folder/'faces';build({'features':[feature()]},out);view=json.loads((out/'view.json').read_text());cut=feature('cut',[10,40,10]);cut['operation']='cut'
        with self.assertRaisesRegex(ValueError,'protected CAD face'):build({'features':[feature(),cut],'protected_faces':[x['id'] for x in view['faces']]},self.folder/'bad')
    def test_import_step_and_preview_reject(self):
        rev=self.geometry();raw=self.s.asset(rev['assets']['model.step']);cap=self.attach(mime='application/step',raw=raw);self.action('source',capture=cap,view='detail');self.job('import',source=cap);self.assertEqual(self.d['work']['status'],'ready',self.d['work']);self.action('decide',decision='reject');self.assertEqual(self.d['current'],rev['id']);self.assertEqual(len(self.d['revisions']),1)
    def test_create_retry_returns_same_project(self):
        a={'action':'tool_create','name':'Retry fixture','request_id':uid()};one=dispatch(self.s,a);two=dispatch(self.s,a);self.assertEqual(one['id'],two['id'])
    def test_stl_remains_reference_only(self):
        rev=self.geometry();cap=self.attach(mime='model/stl',raw=self.s.asset(rev['assets']['model.stl']));self.action('source',capture=cap,view='detail');self.job('import',source=cap);self.assertEqual(self.d['work']['status'],'ready',self.d['work']);self.assertTrue(self.d['sources'][0]['mesh_view_asset']);self.assertEqual(self.d['current'],rev['id']);self.assertIsNone(self.d['proposal'])
    def test_retry_cached_geometry_does_not_call_provider(self):
        cap=self.attach();self.action('source',capture=cap,view='front');self.action('identity',name='Fixture',brand='Test',model='T1',orientation='Button front',confirmed=True);self.action('review_source',source=cap,confirmed=True)
        f=feature();f['source_ids']=[cap];answer={'summary':'Cached geometry','features':[f],'unknowns':[],'question':''}
        self.d['work']={'id':uid(),'kind':'tool_build','status':'failed','base':None,'request':{'action':'tool_build'},'answer_asset':self.s.put(canonical(answer).encode()),'receipt_asset':self.s.put(b'{}')};save(self.s,self.d,self.d['serial'])
        with patch('tool_jobs.provider.response',side_effect=AssertionError('No paid calls')),patch('tool_jobs.provider.available',side_effect=AssertionError('No model lookup')):self.job('retry_geometry')
        self.assertEqual(self.d['work']['status'],'ready',self.d['work']);self.assertTrue(self.d['proposal'])
    def test_schema_boolean_and_vector_length(self):
        tool_jobs.provider.validate(True,{'type':'boolean'})
        with self.assertRaises(ValueError):tool_jobs.provider.validate(1,{'type':'boolean'})
        with self.assertRaises(ValueError):tool_jobs.provider.validate([1,2],tool_jobs.vec)
    def test_correction_cannot_change_unselected_region(self):
        out=self.folder/'original';build({'features':[feature()]},out);extra=feature('unrelated',[5,5,5]);extra['origin']=[15,35,8]
        with self.assertRaisesRegex(ValueError,'outside the selected region'):build({'features':[feature(),extra],'previous_step':str(out/'model.step'),'edit_bounds':[[0,0,0,5,5,5]]},self.folder/'outside')

if __name__=='__main__':unittest.main()
