import tempfile,unittest
from pathlib import Path
import studio_study
from study_design import cq,layout,section,variants,flex
from study_motion import motion


def box(x,y,z,a=0,b=0,c=0):
    return cq.Solid.makeBox(x,y,z,cq.Vector(a,b,c))


class StudyTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out=Path(tmp.name)
        self.parts=dict(stock=box(40,32,14),tool=box(12,7,16))
        self.q=dict(blank='stock',item='tool',gap=.5,wall=2,floor=2,seat_z=3,lid_z=20,pitch=7,angles=[0,10],count=2,attempts=4)
    def test_layout(self):
        r=layout(self.parts,self.q,self.out)
        self.assertEqual(len(r['candidates']),2,r['rejected'])
        self.assertGreaterEqual(r['candidates'][0]['side_gap'],.5)
    def test_hollow(self):
        self.parts['stock']=self.parts['stock'].cut(box(38,30,20,1,1,1))
        r=layout(self.parts,self.q,self.out)
        self.assertFalse(r['candidates'])
        self.assertTrue(r['rejected'])
    def test_keepout(self):
        self.assertFalse(layout(self.parts,dict(self.q,keep_out=['stock']),self.out)['candidates'])
    def test_cap(self):
        body=box(10,10,10).cut(box(4,4,12,2,2,-1))
        r=section(body,dict(axis='Z',at=5),self.out)
        self.assertAlmostEqual(r['area'],84)
        self.assertEqual(r['holes'],1)
    def test_offsets(self):
        from manual_geometry import face_descriptor
        f=max(self.parts['tool'].Faces(),key=lambda f:f.Center().z)
        self.parts['lid']=box(30,30,4,0,0,17)
        rows=variants(self.parts,dict(body='tool',face=face_descriptor(f.wrapped),offsets=[.5,2],obstacles=['lid']),self.out)['choices']
        self.assertIn('preview',rows[0],rows)
        self.assertIn('rejected',rows[1])
    def test_rotation(self):
        p=dict(arm=box(10,1,1),stop=box(1,1,1,6,6,0),far=box(1,1,1,50,50,0))
        r=motion(p,dict(moving='arm',path=[[0,0,0,0],[0,0,0,90]]))
        self.assertEqual([x['status'] for x in r['pairs']],['blocked','clear'])
        with self.assertRaises(ValueError):motion(p,dict(moving='arm',path=[[0,0,0,90]],joint_limits=[0,40]))
    def test_unresolved(self):
        p=dict(a=box(1,1,1),b=box(.01,1,1,4,0,0))
        q=dict(moving='a',path=[[0,0,0,0],[10,0,0,0]],depth=0)
        self.assertEqual(motion(p,q)['status'],'unresolved')
        self.assertEqual(motion(p,dict(q,depth=5))['status'],'blocked')
    def test_coupon(self):
        t=dict(result='pass',source='synthetic',material='PETG',orientation='XY',temperature_C=24,process='example',hours=48,root_radius=2,
               length=20,width=6,thickness=2,force=3,deflection=1)
        r=flex(dict(t,coupons=[t],factor=2))
        self.assertAlmostEqual(r['effective_modulus'],2000)
        with self.assertRaises(ValueError):flex(dict(t,coupons=[t],hours=72,factor=2))


    def test_constraints(self):
        from study_design import constraints
        q=dict(variables=dict(a=[1,8],b=[1,8]),equations=[dict(terms=dict(a=1,b=1),mm=10),dict(terms=dict(a=1,b=-1),mm=2)])
        self.assertAlmostEqual(constraints(q)['dimensions']['a'],6)
        q['equations'].pop()
        with self.assertRaises(ValueError):constraints(q)
    def test_handoff(self):
        import json,os,studio_slice
        from unittest.mock import patch
        from io import BytesIO
        folder=self.out/'studio-slices'/'test'
        folder.mkdir(parents=True)
        data=b'synthetic test file'
        plate=folder/'plate.gcode.3mf'
        plate.write_bytes(data)
        sha=studio_study.digest(data)
        meta=dict(project='p',revision='r',sha256=sha,source_asset='asset')
        (folder/'meta.json').write_text(json.dumps(meta))
        with patch.dict(os.environ,dict(INVENTORY_API_URL='https://example.invalid',DASHBOARD_API_TOKEN='test')),patch.object(studio_slice,'urlopen',return_value=BytesIO(b'{"ok":true,"data":{"status":"received"}}')):
            receipt=studio_slice.queue(folder,'fixture','r',sha)
        def lookup():
            return studio_study.trace(self.out,'p',[dict(id='r',assets={'model.stl':'asset'})],
                    [dict(project='p',revision='r',print_job=sha,request_id='test')],[])['verified_slice_files']
        entry,=lookup()
        self.assertEqual(entry['matches'],[receipt])
        self.assertEqual(entry['observations'],['test'])
        plate.write_bytes(b'changed')
        self.assertFalse(lookup())
    def test_two_pockets(self):
        from study_design import assembly_layout
        rows=assembly_layout(self.parts,dict(self.q,items=[dict(item='tool'),dict(item='tool')]),self.out)
        self.assertTrue(rows['alternatives'],rows['rejected'])
        for row in rows['alternatives']:
            self.assertEqual(len(row['operations']),2)


    def test_coupon_solids(self):
        from study_design import coupons
        results=coupons(dict(length=30,width=8,clamp=14,base_height=8,root_radius=1,thicknesses=[2,3]),self.out)
        self.assertEqual(len(results['coupons']),2)


    def test_continuous_lift_and_return(self):
        support=box(10,10,1).fuse(box(1,10,5,0,0,1))
        p=dict(base=support,moving=box(7,8,1,2,1,1))
        q=dict(moving='moving',path=[[0,0,0,0],[0,0,12,0],[0,0,0,0]],depth=0)
        r=motion(p,q)
        self.assertEqual(r['status'],'clear')
        self.assertEqual(len(r['pairs'][0]['continuous_checks']),2)
        p['base']=support.fuse(box(6,10,.02,0,0,4))
        self.assertEqual(motion(p,q)['status'],'unresolved')
        self.assertEqual(motion(p,dict(q,depth=5))['status'],'blocked')
    def test_bearing(self):
        from study_precision import support
        p=dict(base=box(10,10,1),part=box(6,6,1,2,2,1))
        r=support(p,dict(body='part',on=['base'],directions=[[0,0,-1],[0,0,1],[10,0,-1]]))
        self.assertEqual([s['status'] for s in r['results']],['inside','no compressive bearing','outside'])
        self.assertAlmostEqual(r['results'][0]['margin_mm'],3)
        self.assertAlmostEqual(r['bearing_area']['base'],36)
    def test_nonlinear(self):
        from study_precision import nonlinear
        q=dict(variables=dict(x=[0,10],y=[0,10]),seeds=[dict(x=1,y=2),dict(x=8,y=8)],
               equations=[dict(kind='distance',a=[0,0],b=['x','y'],target=5),dict(kind='linear',terms={'x':1},target=3)])
        self.assertAlmostEqual(nonlinear(q)['dimensions']['y'],4)
        q['variables']['y']=[-10,10]
        q['seeds'][0]['y']=-2
        with self.assertRaises(ValueError):nonlinear(q)
    def test_surface(self):
        from study_precision import surface
        q=dict(sections=[dict(z=z,center=[15,12],ellipse=[r,4]) for z,r in [(3,3),(8,5),(18,7)]],stock='stock')
        result=surface(self.parts,q,self.out)
        self.assertLess(result['volume'],self.parts['stock'].Volume())
        self.assertGreater(result['volume'],0)
    def test_tolerance(self):
        from study_precision import dimensions,sensitivity
        q=dict(measurements=[dict(body='tool',axis='X',nominal_mm=12.2,tolerance_mm=.1,source='fixture')])
        self.assertFalse(dimensions(self.parts,q)['comparisons'][0]['within_comparison_band'])
        p=dict(a=box(1,1,1),b=box(1,1,1,1.1,0,0))
        r=sensitivity(p,dict(moving='a',fixed=['b'],translations=[[-.2,0,.2],[0],[0]]))
        self.assertEqual(r['violations'],1)
    def test_failed_coupon(self):
        t=dict(material='PETG',orientation='XY',temperature_C=24,process='example',hours=48,root_radius=2,
               length=20,width=6,thickness=2,force=3,deflection=1,source='synthetic',result='pass')
        with self.assertRaisesRegex(ValueError,'failed or partial'):flex(dict(t,coupons=[t,dict(t,result='fail')],factor=2))


    def test_escape(self):
        from study_motion import escape
        parts=dict(base=box(20,10,1),free=box(2,2,1,0,0,1),held=box(2,2,1,6,0,1),
                   top=box(3,3,1,6,0,2.5),wrong=box(1,1,1,15,0,.5))
        r=escape(parts,dict(groups={k:[k] for k in ['free','held','wrong']},offset=[0,0,1]))
        self.assertEqual([a['status'] for a in r['groups']],['open path','obstructed','seated interference'])
    def test_log(self):
        import hashlib
        from study_design import evaluate
        p=self.out/'example.csv'
        p.write_text('source,material,length,width,thickness,root_radius,orientation,process,temperature_C,hours,force,deflection,result\nfixture,PETG,20,6,2,2,XY,example,24,48,3,1,pass\n')
        q=dict(type='flex',observations=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
               material='PETG',orientation='XY',temperature_C=24,process='example',hours=48,root_radius=2,
               length=20,width=6,thickness=2,force=3,factor=2)
        self.assertAlmostEqual(evaluate({},q,self.out,1)['effective_modulus'],2000)
        p.write_text('wrong file')
        with self.assertRaisesRegex(ValueError,'changed'):evaluate({},q,self.out,2)


    def test_contact_comparison(self):
        from study_motion import compare_contacts
        row=dict(moving='a',fixed='b',samples=[dict(overlap=.0964)])
        reverse=dict(row,moving='b',fixed='a')
        groups=[dict(pairs=[row,reverse])]
        base=[dict(pair=['b','a'],mm3=.1)]
        self.assertEqual([r['status'] for r in compare_contacts(groups,base,.005)],['matched'])
        self.assertEqual(compare_contacts(groups,base,.001)[0]['status'],'changed')
        self.assertEqual(compare_contacts(groups,[],.005)[0]['status'],'new')
        self.assertEqual(compare_contacts([],base,0)[0]['status'],'not evaluated')
    def test_interface(self):
        from study_precision import interface
        parts=dict(a=box(1,1,1),b=box(1,1,1,.95,0,0))
        result=interface(parts,dict(first='a',second='b',size=[.5,.5,.5]),self.out)
        self.assertAlmostEqual(result['regions'][0]['volume'],.05)
        self.assertTrue(Path(result['first']).is_file())

