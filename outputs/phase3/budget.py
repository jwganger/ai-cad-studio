"""Independent durable spending authority. Restoring a project cannot reset it.

Microdollars, conservative uncached billing, 20% safety allowance, Chicago months.
Unknown dispatched outcomes retain the full reservation; no automatic retries.
"""
import sqlite3,json,math
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from credentials import PRIVATE
LIMIT=20_000_000
PRICES={'gpt-5.6-luna':(.2,1.2),'gpt-5.6-terra':(2,12),'gpt-5.6-sol':(4,20),'gpt-6-astra':(10,50)}
PRICE_DATE='2026-09-16';PRICE_EXPIRY='2026-10-16'

# OpenAI's GPT-5.6 Sol model page lists standard $4 input / $20 output
# per million tokens through November 30. Other services retain their own review date.
def pricing_review(model, web_calls=0):
    if model=='gpt-5.6-sol' and not web_calls:
        return '2026-11-20','2026-11-30'
    return PRICE_DATE,PRICE_EXPIRY

def month():return datetime.now(ZoneInfo('America/Chicago')).strftime('%Y-%m')
def stamp():return datetime.now(timezone.utc).isoformat()
def quote(model,input_tokens=0,output_tokens=0,seconds=0,web_calls=0):
    if datetime.now(timezone.utc).date().isoformat()>pricing_review(model,web_calls)[1]:raise ValueError('AI pricing needs verification before further spending')
    if any(type(n)!=int or n<0 for n in [input_tokens,output_tokens,seconds,web_calls]):raise ValueError('Invalid cost bound')
    if input_tokens>200000 or output_tokens>8192 or seconds>180 or web_calls>1:raise ValueError('Request exceeds bounded V1 limits')
    if model=='whisper-1':base=math.ceil(seconds)*100 # $0.006/minute
    else:
        a,b=PRICES[model];base=math.ceil(a*1.25*input_tokens+b*output_tokens)+web_calls*10000
    return math.ceil(base*1.2)

class Ledger:
    def __init__(self,path=None):
        authority=path is None;path=Path(path or PRIVATE/'spending.sqlite');path.parent.mkdir(parents=True,exist_ok=True)
        missing=authority and not path.exists() and (PRIVATE/'spending-required').exists()
        self.db=sqlite3.connect(path,timeout=30,isolation_level=None);self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL');self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript('''CREATE TABLE IF NOT EXISTS calls(id TEXT PRIMARY KEY,month TEXT NOT NULL,model TEXT NOT NULL,reserved INTEGER NOT NULL CHECK(reserved>=0),charged INTEGER,status TEXT NOT NULL,request_hash TEXT NOT NULL,provider_id TEXT,created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,call_id TEXT NOT NULL,event TEXT NOT NULL,payload TEXT NOT NULL,created TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'immutable receipt');END;
        CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'immutable receipt');END;''')
        if missing:
            self.db.execute('INSERT OR IGNORE INTO calls VALUES(?,?,?,?,?,?,?,?,?)',('missing-spending-history',month(),'recovery-hold',LIMIT,None,'uncertain','missing-authority',None,stamp()))
            self.event('missing-spending-history','recovery_hold',{'note':'Spending history is missing. All paid calls paused pending provider reconciliation; local work remains available.'})
        if authority:(PRIVATE/'spending-required').touch(exist_ok=True)
    def close(self):self.db.close()
    def event(self,ident,event,payload):self.db.execute('INSERT INTO audit(call_id,event,payload,created) VALUES(?,?,?,?)',(ident,event,json.dumps(payload),stamp()))
    def summary(self):
        rows=self.db.execute('SELECT * FROM calls WHERE month=?',(month(),)).fetchall()
        # Unresolved old-month calls remain encumbered in every new month too.
        carry=self.db.execute("SELECT COALESCE(SUM(reserved),0) FROM calls WHERE month!=? AND status IN ('reserved','dispatched','uncertain')",(month(),)).fetchone()[0]
        spent=sum(r['charged'] or 0 for r in rows);held=sum(r['reserved'] for r in rows if r['charged'] is None)+carry;used=spent+held
        return {'month':month(),'timezone':'America/Chicago','limit_usd':20,'spent_usd':spent/1e6,'reserved_usd':held/1e6,'remaining_usd':max(0,LIMIT-used)/1e6,'warning':90 if used>=.9*LIMIT else 75 if used>=.75*LIMIT else 0,'safety_allowance_percent':20,'calls':[dict(r) for r in rows],'price_date':PRICE_DATE}
    def reserve(self,ident,model,amount,request_hash):
        if type(amount)!=int or not 0<amount<=LIMIT:raise ValueError('Invalid reservation')
        self.db.execute('BEGIN IMMEDIATE')
        try:
            old=self.db.execute('SELECT * FROM calls WHERE id=?',(ident,)).fetchone()
            if old:raise ValueError('This provider attempt already exists; it will not be submitted twice')
            if amount>round(self.summary()['remaining_usd']*1e6):raise ValueError('Monthly $20 ceiling would be exceeded. Saved work is safe; AI is paused.')
            self.db.execute('INSERT INTO calls VALUES(?,?,?,?,?,?,?,?,?)',(ident,month(),model,amount,None,'reserved',request_hash,None,stamp()));self.event(ident,'reserved',{'microdollars':amount,'prices':PRICE_DATE});self.db.execute('COMMIT')
        except BaseException:self.db.execute('ROLLBACK');raise
    def dispatch(self,ident):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            if self.db.execute("UPDATE calls SET status='dispatched' WHERE id=? AND status='reserved'",(ident,)).rowcount!=1:raise ValueError('Attempt cannot be sent again')
            self.event(ident,'dispatched',{});self.db.execute('COMMIT')
        except BaseException:self.db.execute('ROLLBACK');raise
    def settle(self,ident,actual,provider_id=None):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            r=self.db.execute('SELECT * FROM calls WHERE id=?',(ident,)).fetchone()
            if not r or r['status'] not in ['dispatched','uncertain'] or type(actual)!=int or actual<0:raise ValueError('Invalid reconciliation')
            self.db.execute("UPDATE calls SET status='settled',charged=?,provider_id=? WHERE id=?",(actual,provider_id,ident));self.event(ident,'settled',{'microdollars':actual,'exceeded_estimate':actual>r['reserved']});self.db.execute('COMMIT')
        except BaseException:self.db.execute('ROLLBACK');raise
    def uncertain(self,ident):
        self.db.execute("UPDATE calls SET status='uncertain' WHERE id=? AND status='dispatched'",(ident,));self.event(ident,'uncertain',{'note':'Reservation retained. No automatic resubmission.'})
    def recover(self):
        # Even reserved attempts remain held: process death may have occurred at a boundary.
        self.db.execute("UPDATE calls SET status='uncertain' WHERE status IN ('dispatched','reserved')")
