"""Section 1: bounded official evidence retrieval. Never creates verified geometry."""
import sys,json,re,io,hashlib,time
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit,urljoin,quote
import httpx
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'phase5'))
from release_store import ReleaseStore,ROOT,canonical,now,uid,IntegrityError
ALLOWED={'go.harborfreight.com','www.harborfreight.com','images.harborfreight.com','hftpd.b-cdn.net','hftcdn.b-cdn.net'}
MAX_REQUESTS=10;MAX_BYTES=4*1024*1024;MAX_IMAGES=6

def safe(url):
    p=urlsplit(url)
    if p.scheme!='https' or p.hostname not in ALLOWED or p.username or p.password or p.port not in [None,443]:raise IntegrityError('Reference URL is not an approved public manufacturer source')
    return url

class Fetcher:
    def __init__(self):self.count=0
    def get(self,url):
        safe(url)
        if self.count>=MAX_REQUESTS:raise IntegrityError('Reference request limit reached')
        self.count+=1
        with httpx.Client(timeout=12,follow_redirects=False,trust_env=False) as c:
            with c.stream('GET',url,headers={'User-Agent':'DesignStudio-reference/1.0'}) as r:
                if r.status_code!=200:raise IntegrityError('Manufacturer source unavailable: HTTP '+str(r.status_code))
                raw=bytearray()
                for chunk in r.iter_bytes():
                    raw.extend(chunk)
                    if len(raw)>MAX_BYTES:raise IntegrityError('Reference exceeds download limit')
                return bytes(raw)

class Page(HTMLParser):
    def __init__(self,text):
        super().__init__();self.images=[];self.links=[];self.headings=[];self.heading=0;self.feed(text)
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ['h1','h2']:self.heading+=1
        if tag=='img' and a.get('src'):self.images.append(a['src'])
        if tag=='a' and a.get('href'):self.links.append(a['href'])
    def handle_endtag(self,tag):
        if tag in ['h1','h2']:self.heading=max(0,self.heading-1)
    def handle_data(self,text):
        if self.heading:self.headings.append(text)

def identity(manufacturer,model,item,confirmed):
    if confirmed is not True:raise IntegrityError('Owner must confirm exact label identity before reference collection')
    if manufacturer.strip().lower()!='bauer':raise IntegrityError('This initial source adapter supports Bauer; other manufacturers require a source adapter')
    model=model.strip().upper();item=str(item).strip()
    if not re.fullmatch(r'[A-Z0-9]+(?:-[A-Z0-9]+)+',model) or not re.fullmatch(r'\d{5}',item):raise IntegrityError('Exact model and manufacturer item number required')
    return {'manufacturer':'BAUER','model':model,'item':item,'owner_confirmed':True}

def belongs(url,item):
    # Exact numeric boundaries prevent 73219 matching 173219 or another item.
    return bool(re.search(r'(?<!\d)'+re.escape(item)+r'(?!\d)',urlsplit(url).path))

def normalized(raw):
    from safe_images import decode,ImageRejected
    try:data,size=decode(raw,operation='reference',limit=16_000_000)
    except ImageRejected as exc:raise IntegrityError(str(exc)) from exc
    return data[256:],data[:256].decode('ascii'),size

def collect(ident,fetch=None,use_index=False):
    fetch=fetch or Fetcher();item=ident['item'];errors=[];pages=[];candidates=[];images=[];rejected=[]
    search='https://go.harborfreight.com/?s='+quote(ident['manufacturer']+' '+item)
    item_url='https://go.harborfreight.com/sku/'+item+'/'
    for url in [search,item_url]:
        try:
            raw=fetch.get(url);p=Page(raw.decode('utf8',errors='replace'));heading=' '.join(p.headings)
            # Search pages may contain many products; images must carry exact SKU.
            if url==item_url and not (belongs(url,item) and ident['manufacturer'].lower() in heading.lower() and item in heading):raise IntegrityError('Manufacturer page identity does not match the selected item')
            pages.append({'url':url,'sha256':hashlib.sha256(raw).hexdigest(),'retrieved':now(),'raw':raw})
            for image in p.images:
                image=urljoin(url,image)
                if belongs(image,item):candidates.append((image,url))
                else:rejected.append({'url':image,'reason':'Image is not tied to the exact selected item'})
            # Only discover direct product links for this exact item.
            for link in p.links:
                link=urljoin(url,link)
                if urlsplit(link).hostname=='www.harborfreight.com' and belongs(link,item) and link.endswith('.html'):candidates.append(('PAGE:'+link,url))
        except Exception as e:errors.append({'url':url,'error':str(e)})
    if use_index:
        index=json.loads(Path(__file__).with_name('source-index.json').read_text()).get(ident['manufacturer']+':'+ident['model'])
        if index and index['item']==item:candidates=[(u,index['source_url']) for u in index['images']]+candidates
    seen=set();sigs=[]
    for url,parent in candidates[:30]:
        if url in seen:continue
        seen.add(url)
        if len(images)>=MAX_IMAGES:break
        try:
            if url.startswith('PAGE:'):
                target=url[5:];raw=fetch.get(target);p=Page(raw.decode('utf8',errors='replace'))
                # Product galleries must be tied to the item; never take related-item cards.
                pages.append({'url':target,'sha256':hashlib.sha256(raw).hexdigest(),'retrieved':now(),'raw':raw})
                for src in p.images:
                    src=urljoin(target,src)
                    if belongs(src,item):candidates.append((src,target))
                continue
            raw=fetch.get(url);jpeg,sig,size=normalized(raw)
            if any(sum(a!=b for a,b in zip(sig,other))<=5 for other in sigs):
                rejected.append({'url':url,'reason':'Duplicate or near-duplicate view'});continue
            sigs.append(sig);images.append({'url':url,'source_url':parent,'raw':raw,'jpeg':jpeg,'signature':sig,'size':size,'retrieved':now(),'evidence_class':'published reference','scale_authority':False,'identity':ident})
        except Exception as e:errors.append({'url':url,'error':str(e)})
    return {'identity':ident,'pages':pages,'images':images,'rejected':rejected,'errors':errors,'requests':fetch.count,'multiple_images':len(images)>=2,'view_coverage':'Requires review of distinct angles and critical surfaces','geometry_verified':False,'complete':False}

def save(s,ident,fetch=None,collected=None,refresh=False):
    key=hashlib.sha256(canonical(ident).encode()).hexdigest()
    existing=s.db.execute("SELECT project_id,payload FROM events WHERE kind='device_reference_bundle' ORDER BY created DESC").fetchall()
    for row in existing:
        d=json.loads(row['payload'])
        if d['identity_key']==key and not refresh:return {'project':row['project_id'],'cached':True,**d}
    data=collected if collected is not None else collect(ident,fetch)
    if data['identity']!=ident:raise IntegrityError('Collected identity changed')
    with s.transaction():
        pid=s.create_project(ident['manufacturer']+' '+ident['model']+' - device evidence')
        for page in data['pages']:page['source_asset']=s.put(page.pop('raw'))
        for image in data['images']:
            image['original_asset']=s.put(image.pop('raw'));image['image_asset']=s.put(image.pop('jpeg'))
        data.update(identity_key=key,status='reference collection; not a verified device master')
        s.event(pid,'device_identity',None,ident);s.event(pid,'device_reference_bundle',None,data)
    return {'project':pid,'cached':False,**data}
