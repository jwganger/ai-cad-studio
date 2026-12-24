"""Bounded manufacturer lookup for the current proven DCB115 workflow."""
import json,time,re
import httpx
from html import unescape
from phase3_store import canonical,now
LINKS=[{'title':'DeWalt: identify the charger model number','url':'https://www.dewalt.com/en-us/support/date-code-batteries-chargers'},{'title':'DeWalt DCB115 charging and seating guidance','url':'https://support.dewalt.com/hc/en-gb/articles/360061050932-How-do-I-check-my-DEWALT-battery-is-charging-correctly-on-my-DEWALT-charger-DCB115'}]
def lookup(factory,pid):
    s=factory()
    try:
        p=s.project_state(pid);vid=p['head'];op=next(iter(p['version']['model']['operations']),{})
        if op.get('handler')!='dcb115-v1':return {'message':'Confirm the manufacturer and model from the label before relying on published specifications.','links':[]}
        rows=s.db.execute("SELECT payload FROM events WHERE project_id=? AND kind='manufacturer_lookup' ORDER BY created DESC LIMIT 1",(pid,)).fetchone()
        if rows:
            cached=json.loads(rows[0])
            if time.time()-cached['retrieved_unix']<7*86400:return cached
    finally:s.close()
    links=[];failures=[];pages=[]
    with httpx.Client(timeout=8,follow_redirects=False,headers={'User-Agent':'DesignStudio/1.0 personal-reference-lookup'}) as client:
        for source in LINKS:
            try:
                with client.stream('GET',source['url']) as response:
                    if response.status_code!=200:raise ValueError('Source unavailable')
                    raw=b''
                    for chunk in response.iter_bytes():
                        raw+=chunk
                        if len(raw)>2*1024*1024:raise ValueError('Source exceeds reference size limit')
                # Keep fetched provenance. Never infer mounting measurements from a page.
                text=re.sub('<[^>]+>',' ',re.sub(r'<(script|style)\b[^>]*>.*?</\1>','',raw.decode(errors='replace'),flags=re.S|re.I));text=re.sub(r'\s+',' ',unescape(text))
                links.append(source);pages.append({'url':source['url'],'sha_source':sized_hash(raw),'text_excerpt':text[:12000]})
            except Exception:failures.append(source['title'])
    result={'message':('Manufacturer sources checked. Published mounting dimensions remain unverified; measure the contact surfaces and rear clasp.' if links else 'Manufacturer lookup is unavailable right now. Continue with physical measurements or Skip lookup.'),'links':links or LINKS,'unavailable_sources':failures,'retrieved_unix':time.time(),'identity':'DeWalt DCB115','candidate_dimensions':[]}
    s=factory()
    try:
        h=s.put(canonical(pages).encode());s.event(pid,'manufacturer_lookup',vid,{**result,'source_asset':h})
    finally:s.close()
    return result
def sized_hash(raw):
    import hashlib
    return hashlib.sha256(raw).hexdigest()
