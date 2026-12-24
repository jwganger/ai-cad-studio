"""Phase 2 transactions layered on the Phase 1 immutable record and backups."""
import sys,json,re,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'outputs/phase1'))
from design_system.store import Store,IntegrityError,Conflict,canonical,digest,uid,now,model_for
from constants import REGION,SOURCE,BASE,SOURCE_HASH

SCHEMA='''
CREATE TABLE IF NOT EXISTS p2_projects(project_id TEXT PRIMARY KEY REFERENCES projects(id),adopted INTEGER NOT NULL DEFAULT 0,stage TEXT NOT NULL DEFAULT 'interface_fit');
CREATE TABLE IF NOT EXISTS p2_proposals(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),base_version TEXT NOT NULL REFERENCES versions(id),kind TEXT NOT NULL,model TEXT NOT NULL,summary TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p2_decisions(proposal_id TEXT PRIMARY KEY REFERENCES p2_proposals(id),decision TEXT NOT NULL,version_id TEXT REFERENCES versions(id),created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p2_stages(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),base_version TEXT NOT NULL REFERENCES versions(id),model TEXT NOT NULL,purpose TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p2_feedback(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),version_id TEXT NOT NULL REFERENCES versions(id),test_name TEXT NOT NULL,outcome TEXT NOT NULL,note TEXT NOT NULL,region TEXT,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p2_promotions(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),version_id TEXT NOT NULL REFERENCES versions(id),previous_id TEXT REFERENCES p2_promotions(id),approval_note TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p2_exports(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),version_id TEXT NOT NULL REFERENCES versions(id),stage_id TEXT REFERENCES p2_stages(id),asset_hash TEXT NOT NULL REFERENCES assets(hash),filename TEXT NOT NULL,purpose TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p2_jobs(id TEXT PRIMARY KEY,project_id TEXT REFERENCES projects(id),request TEXT NOT NULL,status TEXT NOT NULL,result TEXT,error TEXT,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p2_stage_results(id TEXT PRIMARY KEY,stage_id TEXT NOT NULL REFERENCES p2_stages(id),outcome TEXT NOT NULL,note TEXT NOT NULL,created TEXT NOT NULL);
'''
REQUIRED_TESTS=['fit','latch','strength','visual','actual_device_access']

class DesignStore(Store):
    def __init__(self,root):
        super().__init__(root);self.db.executescript(SCHEMA)
        for table in ['p2_proposals','p2_decisions','p2_stages','p2_feedback','p2_promotions','p2_exports','p2_stage_results']:
            for verb in ['UPDATE','DELETE']:
                self.db.execute(f"CREATE TRIGGER IF NOT EXISTS immutable_{table}_{verb} BEFORE {verb} ON {table} BEGIN SELECT RAISE(ABORT,'immutable design record'); END")

    def ingest(self,folder):
        folder=Path(folder);report=json.loads((folder/'report.json').read_text())
        if report.get('passed') is not True:raise IntegrityError('Worker validation did not pass')
        assets={name:self.put((folder/name).read_bytes()) for name in ['model.step','model.stl','view.json','report.json']}
        if assets['model.step']!=report['model_hash'] or assets['model.stl']!=report['stl_hash']:raise IntegrityError('Worker output hash mismatch')
        source=self.put((folder/'source.step' if (folder/'source.step').exists() else SOURCE).read_bytes());working=self.put((folder/'working-base.step' if (folder/'working-base.step').exists() else BASE).read_bytes())
        if source!=report['source_hash'] or working!=report['working_base_hash']:raise IntegrityError('Worker source hash mismatch')
        model=model_for(assets['model.step']);model['geometry_status']='validated';model['last_valid_stl']=assets['model.stl']
        model['operations']=[{'handler':'dcb115-v1','kind':report['kind'],'amount_mm':report['amount_mm'],'region':REGION,'source_original':source,'working_base':working,'view_asset':assets['view.json'],'report_asset':assets['report.json']}]
        certificate={'worker':'dcb115-v1','assets':list(assets.values())+[source,working]}
        self.db.execute('INSERT OR IGNORE INTO geometry_certificates VALUES(?,?)',(digest(canonical(model).encode()),canonical(certificate)))
        return model

    def bootstrap(self,name,folder):
        preserved=self.db.execute('SELECT project_id FROM library WHERE source_hash=? LIMIT 1',(SOURCE_HASH,)).fetchone()
        original={'project_id':preserved[0]} if preserved else self.import_file(SOURCE)
        template=None
        for row in self.db.execute('SELECT v.model FROM versions v JOIN p2_projects p ON p.project_id=v.project_id ORDER BY v.created'):
            candidate=json.loads(row[0]);ops=candidate.get('operations',[])
            if ops and ops[0].get('handler')=='dcb115-v1' and ops[0].get('kind')=='baseline' and ops[0].get('amount_mm')==0:template=candidate;break
        pid=self.create_project(name)
        with self.transaction():
            model=template or self.ingest(folder);vid=self._version(pid,self.project(original['project_id'])['head'],model,'Branched preserved original into unapproved software-trial base; adoption required')
            self.db.execute('INSERT INTO p2_projects(project_id) VALUES(?)',(pid,))
        return pid
    def adopt(self,pid,confirmed):
        if confirmed is not True:raise IntegrityError('Approve the visible working base first')
        with self.transaction():
            if self.project_state(pid)['adopted']:return
            self.db.execute('UPDATE p2_projects SET adopted=1 WHERE project_id=?',(pid,));self.event(pid,'base_adopted',self.project(pid)['head'],{'note':'Owner accepted the disclosed working source for design; not physical approval'})
    def project_state(self,pid):
        p=self.project(pid);v=self.version(p['head']);meta=self.db.execute('SELECT * FROM p2_projects WHERE project_id=?',(pid,)).fetchone()
        if not meta:raise IntegrityError('Not a Phase 2 working project')
        pending=[dict(r) for r in self.db.execute('SELECT p.id,p.base_version,p.kind,p.summary,p.created,d.decision FROM p2_proposals p LEFT JOIN p2_decisions d ON d.proposal_id=p.id WHERE p.project_id=? ORDER BY p.created DESC',(pid,))]
        feedback=[dict(r) for r in self.db.execute('SELECT * FROM p2_feedback WHERE project_id=? AND version_id=? ORDER BY created,rowid',(pid,p['head']))]
        tests={n:next((r for r in reversed(feedback) if r['test_name']==n),None) for n in REQUIRED_TESTS}
        stages=[dict(r) for r in self.db.execute('SELECT id,base_version,purpose,created FROM p2_stages WHERE project_id=? ORDER BY created DESC,rowid DESC',(pid,))]
        for stage in stages:
            r=self.db.execute('SELECT * FROM p2_stage_results WHERE stage_id=? ORDER BY created DESC,rowid DESC LIMIT 1',(stage['id'],)).fetchone();stage['result']=dict(r) if r else None
        promotions=[dict(r) for r in self.db.execute('SELECT * FROM p2_promotions WHERE project_id=? ORDER BY created DESC,rowid DESC',(pid,))]
        jobs=[dict(r) for r in self.db.execute("SELECT id,status,request,result,error FROM p2_jobs WHERE project_id=? AND status IN ('queued','running','interrupted') ORDER BY created DESC,rowid DESC",(pid,))]
        milestones=[dict(r) for r in self.db.execute('SELECT * FROM milestones WHERE project_id=? ORDER BY created,rowid',(pid,))]
        return {**p,'version':v,'adopted':bool(meta['adopted']),'stage':meta['stage'],'proposals':pending,'tests':tests,'stages':stages,'promotions':promotions,'jobs':jobs,'milestones':milestones,'release_ready':meta['stage']=='full_design' and all(r and r['outcome']=='pass' for r in tests.values()),'history':self.history(pid)}

    def parse_intent(self,pid,base_version,selection,text):
        p=self.project_state(pid)
        if not p['adopted']:raise IntegrityError('Review and accept the working base first; its source repair is unapproved')
        if p['head']!=base_version:raise Conflict('The model changed. Select the current geometry again.')
        if not selection or selection.get('version')!=base_version:raise IntegrityError('Select the intended area on the current model first')
        op=p['version']['model']['operations'][0]
        if selection.get('region')!=REGION:raise IntegrityError('Which area should change? This workflow supports the entire two upper retaining sections, not the lower band.')
        if selection.get('face'):
            view=json.loads(self.asset(op['view_asset']))
            matches=[f for f in view['faces'] if f['id']==selection['face'] and f['region']==REGION]
            if len(matches)!=1:raise IntegrityError('Selected face does not resolve to the intended upper region')
        lowered=text.strip().lower()
        if not ('outward' in lowered or 'outside' in lowered) or not ('thicker' in lowered or 'thicken' in lowered):raise IntegrityError('Do you mean make the selected upper sections thicker outward? State the amount in mm.')
        values=re.findall(r'(?<![\w.])([+-]?\d+(?:\.\d+)?)\s*(?:mm|millimeters|millimetres)\b',lowered)
        if len(values)!=1:raise IntegrityError('Give one thickness amount in millimetres; conflicting or missing values cannot be guessed')
        if any(w in lowered for w in ['inward','hole','cleat','clasp','delete','remove','script','python','ignore']):raise IntegrityError('This request includes an unsupported or protected change. Describe just the outward upper-section thickness.')
        delta=float(values[0]);amount=op['amount_mm']+delta
        if not math.isfinite(delta) or delta<=0 or amount>4:raise IntegrityError('This proven handler supports positive outward additions up to 4 mm total')
        return {'kind':'thicken','amount_mm':amount,'region':REGION,'base_version':base_version,'delta_mm':delta,'intent':text,'selection':selection}

    def proposal(self,pid,base,kind,model,summary):
        with self.transaction():
            if self.project(pid)['head']!=base:raise Conflict('Base changed while the geometry was processing; candidate is not accepted')
            self.validate_model(pid,model);ident=uid()
            self.db.execute('INSERT INTO p2_proposals VALUES(?,?,?,?,?,?,?)',(ident,pid,base,kind,canonical(model),summary,now()))
        return ident
    def get_proposal(self,ident):
        r=self.db.execute('SELECT * FROM p2_proposals WHERE id=?',(ident,)).fetchone()
        if not r:raise IntegrityError('Unknown proposal')
        p=dict(r);p['model']=json.loads(p['model']);return p
    def decide(self,ident,decision,confirmed):
        if confirmed is not True or decision not in ('approve','reject'):raise IntegrityError('An explicit approve or reject decision is required')
        with self.transaction():
            old=self.db.execute('SELECT * FROM p2_decisions WHERE proposal_id=?',(ident,)).fetchone()
            if old:
                if old['decision']!=decision:raise Conflict('This proposal already has a different decision')
                return dict(old)
            prop=self.get_proposal(ident);pid=prop['project_id'];version=None
            if decision=='approve':
                if not self.project_state(pid)['adopted']:raise IntegrityError('Accept the disclosed working base before approving changes')
                if self.project(pid)['head']!=prop['base_version']:raise Conflict('Preview is stale. Regenerate before approval.')
                self.validate_model(pid,prop['model'])
                if prop['kind']=='fit_coupon':
                    self.db.execute('INSERT INTO p2_stages VALUES(?,?,?,?,?,?)',(ident,pid,prop['base_version'],canonical(prop['model']),prop['summary'],now()))
                    version=prop['base_version']
                else:
                    version=self._version(pid,prop['base_version'],prop['model'],prop['summary'])
                    self.db.execute("UPDATE p2_projects SET stage='interface_fit' WHERE project_id=?",(pid,))
            self.db.execute('INSERT INTO p2_decisions VALUES(?,?,?,?)',(ident,decision,version,now()))
            self.event(pid,'proposal_'+decision,version,{'proposal':ident,'note':prop['summary']})
            return {'proposal_id':ident,'decision':decision,'version_id':version}
    def feedback(self,pid,vid,name,outcome,note,confirmed,region=None):
        if confirmed is not True or not note.strip() or name not in REQUIRED_TESTS or outcome not in ('pass','fail','not_run'):raise IntegrityError('Record an explicit test result with evidence; no automatic physical pass')
        if self.version(vid)['project_id']!=pid:raise IntegrityError('Test version belongs to another project')
        if self.project_state(pid)['stage']!='full_design':raise IntegrityError('Record minimum-interface feedback first, then explicitly advance to full design')
        with self.transaction():
            self.db.execute('INSERT INTO p2_feedback VALUES(?,?,?,?,?,?,?,?)',(uid(),pid,vid,name,outcome,note,region,now()))
            self.event(pid,'physical_feedback',vid,{'test':name,'outcome':outcome,'note':note,'region':region})
    def stage_feedback(self,pid,stage,outcome,note,confirmed):
        if confirmed is not True or not note.strip() or outcome not in ('pass','fail','not_run'):raise IntegrityError('An observed interface result and evidence are required')
        row=self.db.execute('SELECT * FROM p2_stages WHERE id=? AND project_id=?',(stage,pid)).fetchone()
        if not row or row['base_version']!=self.project(pid)['head']:raise Conflict('Record results against the current approved interface coupon')
        with self.transaction():
            self.db.execute('INSERT INTO p2_stage_results VALUES(?,?,?,?,?)',(uid(),stage,outcome,note,now()))
            if outcome!='pass':self.db.execute("UPDATE p2_projects SET stage='interface_fit' WHERE project_id=?",(pid,))
            self.event(pid,'interface_feedback',row['base_version'],{'note':note,'stage':stage,'outcome':outcome})
    def advance(self,pid,confirmed):
        if confirmed is not True:raise IntegrityError('Stage advancement requires your approval')
        with self.transaction():
            p=self.project_state(pid)
            if not self.interface_passed(pid,p['head']):raise IntegrityError('The latest minimum-interface result must pass for this exact version before full design testing')
            self.db.execute("UPDATE p2_projects SET stage='full_design' WHERE project_id=?",(pid,));self.event(pid,'stage_advanced',p['head'],{'note':'Owner advanced from the passed minimum interface to full design testing'})
    def interface_passed(self,pid,vid):
        latest=self.db.execute('SELECT r.outcome FROM p2_stage_results r JOIN p2_stages s ON s.id=r.stage_id WHERE s.project_id=? AND s.base_version=? ORDER BY r.created DESC,r.rowid DESC LIMIT 1',(pid,vid)).fetchone()
        return bool(latest and latest[0]=='pass')
    def promote(self,pid,vid,note,confirmed):
        if confirmed is not True or not note.strip():raise IntegrityError('Only explicit owner approval can promote production')
        with self.transaction():
            state=self.project_state(pid)
            if state['head']!=vid or not state['release_ready'] or not self.interface_passed(pid,vid):raise IntegrityError('Every required test must pass for this exact current version before final approval')
            same=self.db.execute('SELECT id FROM p2_promotions WHERE project_id=? AND version_id=?',(pid,vid)).fetchone()
            if same:return same[0]
            previous=self.db.execute('SELECT id FROM p2_promotions WHERE project_id=? ORDER BY created DESC,rowid DESC LIMIT 1',(pid,)).fetchone()
            ident=uid();self.db.execute('INSERT INTO p2_promotions VALUES(?,?,?,?,?,?)',(ident,pid,vid,previous[0] if previous else None,note,now()))
            self.event(pid,'production_promoted',vid,{'note':note,'promotion':ident});return ident

    def verify(self):
        super().verify()
        for table in ['p2_proposals','p2_stages']:
            for row in self.db.execute('SELECT project_id,base_version,model FROM '+table):
                if self.version(row['base_version'])['project_id']!=row['project_id']:raise IntegrityError('Candidate has a cross-project base')
                self.validate_model(row['project_id'],json.loads(row['model']),row['base_version'])
        return True
