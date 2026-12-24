"""Immutable product-family lineage and bounded proposal orchestration."""
import sys,json,math,re,threading,subprocess,contextlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'outputs/phase3'))
from phase3_store import CaptureStore,IntegrityError,Conflict,canonical,uid,now,digest
from design_system.store import model_for

SCHEMA='''
CREATE TABLE IF NOT EXISTS p4_projects(project_id TEXT PRIMARY KEY REFERENCES projects(id),family TEXT NOT NULL,base_version TEXT REFERENCES versions(id),mode TEXT NOT NULL,dimensions TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p4_previews(version_id TEXT PRIMARY KEY REFERENCES versions(id),model TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p4_jobs(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),base_version TEXT NOT NULL REFERENCES versions(id),request TEXT NOT NULL,status TEXT NOT NULL,result TEXT,error TEXT,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p4_options(id TEXT PRIMARY KEY REFERENCES p2_proposals(id),project_id TEXT NOT NULL REFERENCES projects(id),recipe TEXT NOT NULL,context TEXT NOT NULL,suggestion TEXT NOT NULL,parents TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p4_rejections(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),suggestion TEXT NOT NULL,context TEXT NOT NULL,note TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p4_discarded(option_id TEXT PRIMARY KEY REFERENCES p4_options(id),created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p4_tolerances(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),version_id TEXT NOT NULL REFERENCES versions(id),interface_hash TEXT NOT NULL,value_mm REAL NOT NULL,evidence TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p4_intent(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),text TEXT NOT NULL,evidence_id TEXT REFERENCES p3_evidence(id),created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p4_reviews(id TEXT PRIMARY KEY,library_id TEXT NOT NULL REFERENCES library(id),findings TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p4_commands(id TEXT PRIMARY KEY,request TEXT NOT NULL,result TEXT NOT NULL);
'''

class FamilyStore(CaptureStore):
    @contextlib.contextmanager
    def transaction(self):
        if not self.db.in_transaction:
            with super().transaction():yield
        else:
            name='family_'+uid();self.db.execute('SAVEPOINT '+name)
            try:yield;self.db.execute('RELEASE '+name)
            except BaseException:self.db.execute('ROLLBACK TO '+name);self.db.execute('RELEASE '+name);raise
    def __init__(self,root):
        super().__init__(root);self.db.executescript(SCHEMA)
        for table in ['p4_projects','p4_previews','p4_options','p4_rejections','p4_discarded','p4_tolerances','p4_intent','p4_reviews','p4_commands']:
            for verb in ['UPDATE','DELETE']:self.db.execute(f"CREATE TRIGGER IF NOT EXISTS immutable_{table}_{verb} BEFORE {verb} ON {table} BEGIN SELECT RAISE(ABORT,'immutable family history'); END")
    def family(self,pid):
        r=self.db.execute('SELECT * FROM p4_projects WHERE project_id=?',(pid,)).fetchone()
        if not r:raise IntegrityError('Choose a product-family project')
        return dict(r)
    def context(self,pid):
        p=self.project(pid)
        return digest(canonical({'head':p['head'],'measurements':self.fingerprint(pid,p['head']),'bindings':[dict(r) for r in self.db.execute('SELECT * FROM bindings WHERE project_id=? ORDER BY slot',(pid,))]}).encode())
    def bases(self,query=''):
        result=[]
        for r in self.list_library():
            if query.lower() not in (r['source_name']+' '+r['name']).lower():continue
            p=self.project(r['project_id']);v=self.version(p['head']);fmt=r['source_format'].lower()
            result.append({'version':v['id'],'project':p['id'],'name':r['name'],'library':r['id'],'format':fmt,'editable':fmt in ['step','stp','.step','.stp'],'review_status':r['review_status'],'reference':True,'preview_ready':bool(self.db.execute('SELECT 1 FROM p4_previews WHERE version_id=?',(v['id'],)).fetchone()),'status':'Preserved catalog reference; physical compatibility must be established'})
        for r in self.db.execute('SELECT p.* FROM projects p JOIN p4_projects f ON f.project_id=p.id'):
            if query.lower() not in r['name'].lower():continue
            v=self.version(r['head'])
            if v['model']['geometry_status']!='validated':continue
            proven=bool(self.db.execute('SELECT 1 FROM p2_promotions WHERE version_id=?',(v['id'],)).fetchone())
            result.append({'version':v['id'],'project':r['id'],'name':r['name'],'library':None,'format':'step','editable':True,'review_status':'reviewed','reference':False,'preview_ready':True,'proven':proven,'status':'Owner-promoted reusable master' if proven else 'Approved working geometry; physical fit remains unproven'})
        result.sort(key=lambda r:(not r.get('proven',False),not r['editable'],'bosch_battery_holder' not in r['name'].lower(),r['name'].lower()))
        return result
    def create_family(self,name,base=None,dimensions=None,family='Battery holders',confirmed=False):
        if confirmed is not True:raise IntegrityError('Review the selected base or measured input first')
        if not name.strip() or not family.strip():raise IntegrityError('Name the project and family')
        if base:
            if not self.db.execute('SELECT 1 FROM p4_previews WHERE version_id=?',(base,)).fetchone():raise IntegrityError('Preview and validate the base before using it')
            pid=self.branch(base,name,'Created a family derivative; original is preserved')
        else:
            self.dimensions(dimensions);pid=self.create_project(name)
            h=self.put(canonical({'physical_dimensions':dimensions,'status':'Unapproved concept input'}).encode())
            self.checkpoint(pid,None,model_for(h),'Physical inputs saved; geometry concept awaits approval')
        with self.transaction():
            self.db.execute('INSERT INTO p2_projects(project_id,adopted) VALUES(?,1)',(pid,))
            self.db.execute('INSERT INTO p4_projects VALUES(?,?,?,?,?,?)',(pid,family.strip(),base,'template' if base else 'new',canonical(dimensions or {}),now()))
        return pid
    @staticmethod
    def dimensions(d):
        if not isinstance(d,dict):raise IntegrityError('Confirmed physical dimensions required')
        if d.get('kind')=='holder':
            from device_design import validate
            validate(d);return
        for k,lo,hi in [('width_mm',5,220),('depth_mm',5,220),('clearance_mm',0,3),('wall_mm',1,10),('interface_height_mm',2,20)]:
            x=d.get(k)
            if type(x) not in (int,float) or not math.isfinite(x) or not lo<=x<=hi:raise IntegrityError('A valid '+k.replace('_',' ')+' is required')
    def recipe(self,pid,backing=None):
        f=self.family(pid);m=self.version(self.project(pid)['head'])['model'];op=next((o for o in m['operations'] if o.get('handler')=='family-v1'),None)
        if op:r=json.loads(canonical(op['recipe']))
        elif f['base_version']:
            base=self.version(f['base_version']);r={'mode':'template','source_hash':base['model']['components'][0]['asset'],'backing_mm':0}
        else:r={'mode':'new','dimensions':json.loads(f['dimensions']),'backing_mm':0}
        if op and r.get('device'):
            r['mode']='template';r['source_hash']=op['core_asset'];r.pop('dimensions',None)
        if not op and not f['base_version'] and r.get('dimensions',{}).get('kind')=='holder':r['device']=r['dimensions']
        r.setdefault('rib_mm',0)
        if backing is not None:
            if type(backing) not in (int,float) or not math.isfinite(backing) or not 0<=backing<=30:raise IntegrityError('Backing addition must be between 0 and 30 mm')
            r['backing_mm']=backing
        return r
    def adapt_device(self,pid,device,ident=None):
        from device_design import validate
        validate(device);head=self.project(pid)['head'];self.guard(pid,head)
        recipe=self.recipe(pid);device=json.loads(canonical(device))
        if recipe.get('device',{}).get('mount'):
            if device.get('mount') and device['mount']!=recipe['device']['mount']:raise IntegrityError('Device adaptation cannot change the preserved mounting-hole definition')
            device['mount']=recipe['device']['mount']
        recipe['device']=device
        return self.queue_recipe(pid,recipe,ident=ident)
    def device_measurements(self,pid):
        self.family(pid);head=self.project(pid)['head'];self.guard(pid,head)
        aliases={'width':'width_mm','device width':'width_mm','diameter':'width_mm','depth':'depth_mm','device depth':'depth_mm','height':'height_mm','device height':'height_mm','clearance':'clearance_mm','wall thickness':'wall_mm','wall':'wall_mm','hole spacing':'hole_spacing_mm','hole diameter':'hole_diameter_mm'}
        values={};evidence=[]
        for group in self.measurements(pid,head):
            selected=group['selected'];label=group['dimension'].lower().strip();key=aliases.get(label)
            if not key:
                matches={v for k,v in aliases.items() if re.search(r'\b'+re.escape(k)+r'\b',label)}
                if len(matches)==1:key=matches.pop()
            if not key or not selected or selected['source'] not in ['typed','spoken'] or not selected['confirmed']:continue
            if key in values and values[key]!=selected['value_mm']:raise Conflict('Different physical regions have conflicting '+key+' readings; choose the intended device first')
            values[key]=selected['value_mm'];evidence.append(selected['id'])
        return {'values':values,'evidence':evidence,'version':head}
    def queue_recipe(self,pid,recipe,parents=None,ident=None):
        context=self.context(pid);key=digest(canonical(recipe).encode())
        if self.db.execute('SELECT 1 FROM p4_rejections WHERE project_id=? AND suggestion=? AND context=?',(pid,key,context)).fetchone():raise Conflict('This suggestion was rejected for the unchanged design')
        revisited=bool(self.db.execute('SELECT 1 FROM p4_rejections WHERE project_id=? AND suggestion=?',(pid,key)).fetchone())
        return self.queue(pid,{'purpose':'option','recipe':recipe,'context':context,'suggestion':key,'parents':parents or [],'revisited':revisited},ident)
    def queue(self,pid,request,ident=None):
        ident=ident or uid();head=self.project(pid)['head'];payload=canonical(request)
        if not re.fullmatch('[a-f0-9]{32}',ident):raise IntegrityError('Invalid command identity')
        old=self.db.execute('SELECT * FROM p4_jobs WHERE id=?',(ident,)).fetchone()
        if old:
            if old['project_id']!=pid or old['request']!=payload:raise Conflict('Command identity already belongs to different work')
            return ident
        self.db.execute('INSERT INTO p4_jobs VALUES(?,?,?,?,?,?,?,?)',(ident,pid,head,payload,'queued',None,None,now()))
        return ident
    def next_option(self,pid,backing=None,parents=None,ident=None,rib=None):
        if ident:
            old=self.db.execute('SELECT project_id,request FROM p4_jobs WHERE id=?',(ident,)).fetchone()
            if old:
                req=json.loads(old['request'])
                if old['project_id']!=pid or req.get('purpose')!='option' or (backing is not None and req['recipe']['backing_mm']!=backing) or (rib is not None and req['recipe'].get('rib_mm',0)!=rib) or req.get('parents',[])!=(parents or []):raise Conflict('Command identity reused with different input')
                return ident
        self.guard(pid,self.project(pid)['head']);context=self.context(pid)
        # Variant sequence derives from persisted options/jobs; a click requests one candidate.
        if backing is None:
            count=self.db.execute("SELECT count(*) FROM p4_jobs WHERE project_id=? AND json_extract(request,'$.purpose')='option'",(pid,)).fetchone()[0]
            backing=0 if count==0 else 30*count/(29+count)
            if rib is None:rib=(count%3)*.5
        recipe=self.recipe(pid,backing)
        if recipe.get('device') and backing is not None:
            count=self.db.execute("SELECT count(*) FROM p4_jobs WHERE project_id=? AND json_extract(request,'$.purpose')='option'",(pid,)).fetchone()[0]
            recipe['device']['support_fraction']=.50+.25*count/(count+2)
        if rib is not None:
            if type(rib) not in (int,float) or not math.isfinite(rib) or not 0<=rib<=6:raise IntegrityError('Reinforcement must be between 0 and 6 mm')
            recipe['rib_mm']=rib
        key=digest(canonical(recipe).encode())
        if self.db.execute('SELECT 1 FROM p4_rejections WHERE project_id=? AND suggestion=? AND context=?',(pid,key,context)).fetchone():raise Conflict('You rejected this suggestion for the unchanged design. It will not be repeated.')
        revisited=bool(self.db.execute('SELECT 1 FROM p4_rejections WHERE project_id=? AND suggestion=?',(pid,key)).fetchone())
        return self.queue(pid,{'purpose':'option','recipe':recipe,'context':context,'suggestion':key,'parents':parents or [],'revisited':revisited},ident)
    def combine(self,pid,top,bottom,ident=None):
        a=self.db.execute('SELECT * FROM p4_options WHERE id=? AND project_id=?',(top,pid)).fetchone();b=self.db.execute('SELECT * FROM p4_options WHERE id=? AND project_id=?',(bottom,pid)).fetchone()
        if not a or not b:raise IntegrityError('Choose two options from this product')
        for row in [a,b]:
            if self.db.execute('SELECT 1 FROM p4_discarded WHERE option_id=?',(row['id'],)).fetchone():raise Conflict('Discarded option is not available for combination')
        ra=json.loads(a['recipe']);rb=json.loads(b['recipe'])
        core=lambda r:{k:v for k,v in r.items() if k not in ['backing_mm','rib_mm','device']}
        if core(ra)!=core(rb):
            models=[self.get_proposal(x['id'])['model']['operations'][0] for x in [a,b]]
            if not (ra.get('device') and rb.get('device') and models[0]['core_asset']==models[1]['core_asset']):raise Conflict('These options use incompatible interfaces; a new measured transition is required')
        if ra.get('device') or rb.get('device'):
            if not ra.get('device') or not rb.get('device'):raise Conflict('Both options need a measured device holder')
            physical=lambda r:{k:v for k,v in r['device'].items() if k!='support_fraction'}
            if physical(ra)!=physical(rb):raise Conflict('Different device measurements cannot be blended; choose the intended device first')
            self.guard(pid,self.project(pid)['head']);recipe={**rb,'device':ra['device'],'rib_mm':ra.get('rib_mm',0)}
            return self.queue_recipe(pid,recipe,[top,bottom],ident)
        return self.next_option(pid,rb['backing_mm'],[top,bottom],ident,ra.get('rib_mm',0))
    def ingest_family(self,folder,recipe,base_version):
        folder=Path(folder);report=json.loads((folder/'report.json').read_text())
        if report.get('passed') is not True:raise IntegrityError('Geometry validation failed')
        if report['backing_mm']!=recipe['backing_mm'] or (recipe['mode']=='template' and report['core_hash']!=recipe['source_hash']):raise IntegrityError('Worker result does not match the requested interface and backing')
        if report.get('rib_mm',0)!=recipe.get('rib_mm',0):raise IntegrityError('Worker reinforcement does not match the selected feature')
        if recipe['mode']=='new' and report.get('dimensions')!=recipe['dimensions']:raise IntegrityError('Worker dimensions do not match the physical inputs')
        if report.get('device')!=recipe.get('device'):raise IntegrityError('Worker device identity or clearance requirements differ from the request')
        assets={n:self.put((folder/n).read_bytes()) for n in ['model.step','model.stl','core.step','view.json','report.json']}
        if assets['model.step']!=report['model_hash'] or assets['model.stl']!=report['stl_hash'] or assets['core.step']!=report['core_hash']:raise IntegrityError('Candidate geometry hash mismatch')
        model=model_for(assets['model.step']);model['units']='mm';model['geometry_status']='validated';model['last_valid_stl']=assets['model.stl']
        # Retain historical standard references in addition to the validated assembled body.
        old=self.version(base_version)['model']
        model['components'] += [c for c in old['components'] if c['standard_version'] and c['id']!=model['components'][0]['id']]
        if old['components'][0]['standard_version']:raise IntegrityError('A whole-body locked standard requires a separate adapter project; it cannot be replaced')
        model['operations']=[{'handler':'family-v1','recipe':recipe,'core_asset':assets['core.step'],'view_asset':assets['view.json'],'report_asset':assets['report.json']}]
        self.db.execute('INSERT OR IGNORE INTO geometry_certificates VALUES(?,?)',(digest(canonical(model).encode()),canonical({'worker':'family-v1','assets':list(assets.values())})))
        return model
    def accept_option(self,ident,decision,confirmed=False,hardware_ack=False,note=''):
        with self.transaction():return self._accept_option(ident,decision,confirmed,hardware_ack,note)
    def _accept_option(self,ident,decision,confirmed=False,hardware_ack=False,note=''):
        row=self.db.execute('SELECT * FROM p4_options WHERE id=?',(ident,)).fetchone()
        if not row:raise IntegrityError('Unknown family option')
        if confirmed is not True or decision not in ['approve','reject']:raise IntegrityError('An explicit review decision is required')
        prior=self.db.execute('SELECT * FROM p2_decisions WHERE proposal_id=?',(ident,)).fetchone()
        if prior:
            if prior['decision']!=decision:raise Conflict('This option already has a different decision')
            return {k:prior[k] for k in ['proposal_id','decision','version_id']}
        if self.db.execute('SELECT 1 FROM p4_discarded WHERE option_id=?',(ident,)).fetchone():raise Conflict('Option has been discarded')
        if decision=='approve':
            if row['context']!=self.context(row['project_id']):raise Conflict('Design or measurements changed; regenerate this option')
            recipe=json.loads(row['recipe'])
            if (recipe['backing_mm']>0 or recipe.get('rib_mm',0)>0 or recipe.get('device')) and hardware_ack is not True:raise IntegrityError('Review mounting and fastener-length implications before approving this holder or backing')
        result=super().decide(ident,decision,confirmed)
        if decision=='reject':self.db.execute('INSERT INTO p4_rejections VALUES(?,?,?,?,?,?)',(uid(),row['project_id'],row['suggestion'],row['context'],note or 'Owner rejected option',now()))
        else:self.event(row['project_id'],'family_approved',result['version_id'],{'option':ident,'parents':json.loads(row['parents']),'hardware_reviewed':hardware_ack,'note':note or 'Approved visible family option; physical tests remain required'})
        return result
    def discard(self,ident):
        row=self.db.execute('SELECT * FROM p4_options WHERE id=?',(ident,)).fetchone()
        if not row:raise IntegrityError('Unknown option')
        if self.db.execute("SELECT 1 FROM p2_decisions WHERE proposal_id=? AND decision='approve'",(ident,)).fetchone():raise Conflict('Approved options are retained')
        if self.db.execute('SELECT 1 FROM p4_options WHERE parents LIKE ?',('%'+ident+'%',)).fetchone():raise Conflict('An option used by another candidate is retained')
        self.db.execute('INSERT OR IGNORE INTO p4_discarded VALUES(?,?)',(ident,now()))
    def tolerance(self,pid,value,note,confirmed=False):
        head=self.project(pid)['head']
        if confirmed is not True or not note.strip() or not self.interface_passed(pid,head):raise IntegrityError('A passed physical interface test for this exact version is required before storing a proven tolerance')
        if type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=3:raise IntegrityError('Invalid clearance')
        op=self.version(head)['model']['operations'][0]
        if op.get('handler')!='family-v1':raise IntegrityError('No family interface identity')
        device=op['recipe'].get('device')
        if device and value!=device['clearance_mm']:raise IntegrityError('The proven tolerance must match the clearance in this exact tested geometry')
        self.db.execute('INSERT INTO p4_tolerances VALUES(?,?,?,?,?,?,?)',(uid(),pid,head,op['core_asset'],value,note,now()))
    def add_intent(self,pid,text,evidence=None):
        self.family(pid)
        if evidence:
            e=self.db.execute('SELECT e.*,c.project_id FROM p3_evidence e JOIN p3_captures c ON c.id=e.capture_id WHERE e.id=?',(evidence,)).fetchone()
            if not e or e['project_id']!=pid or e['kind']!='transcript':raise IntegrityError('Voice note must belong to this project')
            text=json.loads(self.asset(e['asset'])).get('text','')
        if not isinstance(text,str) or not text.strip() or len(text)>2000:raise IntegrityError('Use a short intent note')
        self.db.execute('INSERT INTO p4_intent VALUES(?,?,?,?,?)',(uid(),pid,text.strip(),evidence,now()))
    def analyze_library(self,lid):
        r=self.db.execute('SELECT * FROM library WHERE id=?',(lid,)).fetchone()
        if not r:raise IntegrityError('Unknown catalog item')
        editable=r['source_format'].lower().lstrip('.') in ['step','stp']
        findings=[{'priority':'must-check','message':'Verify identity, fit history and functional interfaces before adapting.'},{'priority':'must-check','message':'Editable STEP requires geometry validation.' if editable else 'Reference-only format: keep the original; reconstruction or editable source is required.'},{'priority':'review','message':'Review mounting holes, cleat/clasp interfaces, keep-clear areas and stocked hardware together.'}]
        head=self.project(r['project_id'])['head'];preview=self.db.execute('SELECT model FROM p4_previews WHERE version_id=?',(head,)).fetchone()
        if preview:
            model=json.loads(preview[0]);report=json.loads(self.asset(model['operations'][0]['report_asset']))
            findings.insert(0,{'priority':'verified','message':'Editable solid, original-envelope protection, STEP roundtrip and dimensional STL checks passed for this exact source.'})
            findings.extend({'priority':'must-check','message':w} for w in report['warnings'])
        findings.append({'priority':'review','message':'Lock candidate: complete source mating interface and hole pattern. Explicit confirmation and fit evidence are required; source recognition alone is not proof.'})
        self.db.execute('INSERT INTO p4_reviews VALUES(?,?,?,?)',(uid(),lid,canonical(findings),now()))
        return findings
    def recognize(self,version):
        v=self.version(version);assets={c['asset'] for c in v['model']['components']};result=[]
        assets.update(o['core_asset'] for o in v['model']['operations'] if 'core_asset' in o)
        for s in self.search_standards():
            d=json.loads(s['definition'])
            if d['geometry_asset'] in assets:result.append({'standard':s['id'],'family':s['family'],'match':'exact source asset','confirmed':bool(s['confirmed_at'])})
        return result
    def decide(self,ident,decision,confirmed):
        if self.db.execute('SELECT 1 FROM p4_options WHERE id=?',(ident,)).fetchone():return self.accept_option(ident,decision,confirmed)
        return super().decide(ident,decision,confirmed)
    def bind_interface(self,pid,sid,confirmed=False,override=None,reason=''):
        if confirmed is not True:raise IntegrityError('Confirm the standard or project-only exception')
        f=self.family(pid);head=self.project(pid)['head'];model=self.version(head)['model'];op=model['operations'][0] if model['operations'] else {}
        if op.get('handler')!='family-v1':raise IntegrityError('Approve a validated interface model first')
        standard=self.db.execute('SELECT * FROM standards WHERE id=?',(sid,)).fetchone()
        if not standard or not self.db.execute('SELECT 1 FROM confirmations WHERE standard_id=?',(sid,)).fetchone():raise IntegrityError('Confirm the standard candidate before binding')
        definition=json.loads(standard['definition']);effective=override or definition
        if override and (not reason.strip() or set(override)!=set(definition)):raise IntegrityError('Label the complete project-only exception')
        if effective['geometry_asset']!=op['core_asset']:raise IntegrityError('Standard geometry differs from this validated interface; adapt and validate the matching base first')
        if override:
            if any(effective[k]!=definition[k] for k in definition if k!='parameters'):raise IntegrityError('Project hardware exception cannot change standard identity, units or geometry')
            changed={k for k in set(effective['parameters'])|set(definition['parameters']) if effective['parameters'].get(k)!=definition['parameters'].get(k)}
            if not changed or not changed<={'project_bolt_length_mm'}:raise IntegrityError('Only a documented project bolt-length exception is supported; geometric standard changes require a validated matching base')
            value=effective['parameters']['project_bolt_length_mm']
            if type(value) not in (int,float) or not math.isfinite(value) or not 0<value<=200:raise IntegrityError('Invalid project bolt length')
        canonical(effective);slot='family-locked-interface'
        previous=self.db.execute('SELECT standard_id FROM bindings WHERE project_id=? AND slot=?',(pid,slot)).fetchone()
        component={'id':slot,'asset':op['core_asset'],'transform':model['components'][0]['transform'],'standard_version':sid}
        model['components']=[c for c in model['components'] if c['id']!=slot]+[component]
        old_certificate=self.db.execute('SELECT payload FROM geometry_certificates WHERE model_hash=?',(digest(canonical(self.version(head)['model']).encode()),)).fetchone()[0]
        with self.transaction():
            self.db.execute('INSERT OR IGNORE INTO geometry_certificates VALUES(?,?)',(digest(canonical(model).encode()),old_certificate))
            self.db.execute('INSERT OR REPLACE INTO bindings VALUES(?,?,?,?,?)',(pid,slot,sid,canonical(override) if override else None,reason or None))
            vid=self._version(pid,head,model,'Project-only standard override: '+reason if override else 'Explicit interface standard binding/migration')
            self.event(pid,'family_standard_decision',vid,{'standard':sid,'previous':previous[0] if previous else None,'project_only_override':bool(override),'hardware_impact':reason or 'Review inventory before changing stocked hardware'})
        return vid
    def migration_impact(self,sid):
        standard=self.db.execute('SELECT * FROM standards WHERE id=?',(sid,)).fetchone()
        if not standard:raise IntegrityError('Unknown standard')
        return {'standard':dict(standard),'affected_products':[dict(r) for r in self.db.execute('SELECT p.id,p.name,b.standard_id,b.override_reason FROM bindings b JOIN projects p ON p.id=b.project_id JOIN standards s ON s.id=b.standard_id WHERE s.family=?',(standard['family'],))],'hardware_impact':'Compare the selected revision parameters with stocked bolt, nut, washer and cleat definitions before each explicit project migration. No products are migrated automatically.'}
    def state(self,pid=None,query=''):
        data={'bases':self.bases(query),'projects':[dict(r) for r in self.db.execute('SELECT p.id,p.name,p.head,f.family,f.mode FROM p4_projects f JOIN projects p ON p.id=f.project_id ORDER BY p.created')],'standards':self.search_standards()}
        if pid:
            f=self.family(pid);head=self.project(pid)['head']
            data.update(project=self.project_state(pid),family=f,options=[dict(r) for r in self.db.execute('SELECT o.*,p.summary,d.decision,d.version_id,x.option_id AS discarded FROM p4_options o JOIN p2_proposals p ON p.id=o.id LEFT JOIN p2_decisions d ON d.proposal_id=o.id LEFT JOIN p4_discarded x ON x.option_id=o.id WHERE o.project_id=? ORDER BY o.created',(pid,))],jobs=[dict(r) for r in self.db.execute('SELECT * FROM p4_jobs WHERE project_id=? ORDER BY created DESC LIMIT 30',(pid,))],intent=[dict(r) for r in self.db.execute('SELECT * FROM p4_intent WHERE project_id=? ORDER BY created',(pid,))],tolerances=[dict(r) for r in self.db.execute('SELECT * FROM p4_tolerances WHERE project_id=? ORDER BY created',(pid,))],standard_candidates=self.recognize(head))
            inherited=[]
            if f['base_version']:
                inherited=[dict(r) for r in self.db.execute('SELECT * FROM p4_tolerances WHERE version_id=?',(f['base_version'],))]
                base_ops=self.version(f['base_version'])['model']['operations'];current_ops=self.version(head)['model']['operations']
                identity=lambda ops:next((o.get('recipe',{}).get('device') for o in ops if o.get('handler')=='family-v1'),None)
                if identity(base_ops)!=identity(current_ops):inherited=[]
            data['inherited_tolerances']=inherited
        return data
    def parse_intent(self,pid,*args,**kwargs):
        if self.db.execute('SELECT 1 FROM p4_projects WHERE project_id=?',(pid,)).fetchone():raise IntegrityError('Use the product-family workspace to preview a compatible adaptation')
        return super().parse_intent(pid,*args,**kwargs)
    def verify(self):
        super().verify()
        for row in self.db.execute('SELECT o.project_id,p.base_version,p.model FROM p4_options o JOIN p2_proposals p ON p.id=o.id'):self.validate_model(row[0],json.loads(row[2]),row[1])
        return True

def worker(root,ident):
    s=FamilyStore(root);out=ROOT/'work/phase4-jobs'/ident
    try:
        row=s.db.execute('SELECT * FROM p4_jobs WHERE id=?',(ident,)).fetchone()
        if not row or s.db.execute("UPDATE p4_jobs SET status='running' WHERE id=? AND status='queued'",(ident,)).rowcount!=1:return
        row=dict(row);d=json.loads(row['request']);r=dict(d['recipe']);out.mkdir(parents=True,exist_ok=True)
        if r['mode']=='template':
            source=out/'source.step';source.write_bytes(s.asset(r['source_hash']));r['source_path']=str(source)
        (out/'request.json').write_text(canonical(r));s.close();s=None
        with (out/'worker.log').open('w') as log:
            done=subprocess.run([sys.executable,str(Path(__file__).with_name('geometry.py')),str(out/'request.json'),str(out)],stdout=log,stderr=log,timeout=600,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        s=FamilyStore(root)
        if s.db.execute('SELECT status FROM p4_jobs WHERE id=?',(ident,)).fetchone()[0]=='cancelled':return
        if done.returncode:raise IntegrityError(json.loads((out/'failure.json').read_text())['error'] if (out/'failure.json').exists() else 'Geometry worker failed; saved work is unchanged')
        with s.transaction():
            if s.db.execute('SELECT status FROM p4_jobs WHERE id=?',(ident,)).fetchone()[0]!='running':return
            if d['purpose']=='option' and d['context']!=s.context(row['project_id']):raise Conflict('Design changed during generation')
            model=s.ingest_family(out,d['recipe'],row['base_version'])
            if d['purpose']=='preview':
                s.db.execute('INSERT OR IGNORE INTO p4_previews VALUES(?,?,?)',(row['base_version'],canonical(model),now()));result={'preview':row['base_version']}
            else:
                summary=('Compatible interface-side reinforcement and backing combination. ' if d.get('parents') else 'One family option. ')+f"Backing addition {r['backing_mm']:g} mm; reinforcement {r.get('rib_mm',0):g} mm; original interface and voids retained."
                if d.get('revisited'):summary+=' Revisited because the design or measurements changed since rejection.'
                if r.get('device'):
                    device=r['device'];summary+=f" Complete {device['shape']} holder for {device['width_mm']:g} x {device['depth_mm']:g} x {device['height_mm']:g} mm device; {device['clearance_mm']:g} mm side clearance, measured mounting core unchanged. Bottom support and side retention carry the device while the open top permits removal."
                if d.get('coupon'):summary='Minimum retained interface for fit testing; no added backing. Physical approval still required.'
                option=s.proposal(row['project_id'],row['base_version'],'fit_coupon' if d.get('coupon') else 'family',model,summary)
                s.db.execute('INSERT INTO p4_options VALUES(?,?,?,?,?,?,?)',(option,row['project_id'],canonical(d['recipe']),d['context'],d['suggestion'],canonical(d.get('parents',[])),now()));result={'option':option}
            s.db.execute("UPDATE p4_jobs SET status='ready',result=? WHERE id=?",(canonical(result),ident))
    except Exception as e:
        if s is None:s=FamilyStore(root)
        s.db.execute("UPDATE p4_jobs SET status='failed',error=? WHERE id=? AND status!='cancelled'",(str(e)[:1000],ident))
    finally:
        if s:s.close()

def start(root,ident):threading.Thread(target=worker,args=(root,ident),daemon=True).start()
