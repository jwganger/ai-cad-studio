"""Bounded public reference discovery; candidates never assert model identity."""
import socket,ipaddress,json,io
from urllib.parse import urlsplit,urljoin,quote
from html.parser import HTMLParser
from xml.etree import ElementTree
from pathlib import Path
import httpx

def fetch(url,limit=4*1024*1024):
    for _ in range(3):
        p=urlsplit(url)
        if p.scheme!='https' or p.username or p.password or p.port not in [None,443]:raise ValueError('Public HTTPS reference required')
        ips=socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)
        if not ips or any(not ipaddress.ip_address(x[4][0]).is_global for x in ips):raise ValueError('Private network reference blocked')
        with httpx.Client(timeout=12,trust_env=False,follow_redirects=False) as client:
            with client.stream('GET',url,headers={'User-Agent':'DesignStudio/1.0'}) as r:
                if r.is_redirect:url=urljoin(url,r.headers['location']);continue
                r.raise_for_status();raw=bytearray()
                for chunk in r.iter_bytes():
                    raw.extend(chunk)
                    if len(raw)>limit:raise ValueError('Reference exceeds size limit')
                return bytes(raw),url
    raise ValueError('Too many redirects')

class Images(HTMLParser):
    def __init__(self,text):super().__init__();self.urls=[];self.feed(text)
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='meta' and a.get('property') in ['og:image','og:image:secure_url']:self.urls.append(a.get('content',''))

def find(identity,root):
    if not identity.get('confirmed') or not identity.get('model'):raise ValueError('Confirm an exact model number before searching')
    index=json.loads((root/'outputs/device-master/source-index.json').read_text())
    key=identity['brand'].upper()+':'+identity['model'].upper()
    if key in index:return [(u,index[key]['source_url']) for u in index[key]['images']],[]
    raw,_=fetch('https://www.bing.com/search?format=rss&q='+quote('"'+identity['brand']+'" "'+identity['model']+'" product photos'))
    tree=ElementTree.fromstring(raw);candidates=[];notes=[]
    for item in tree.findall('./channel/item')[:5]:
        url=item.findtext('link') or ''
        try:
            page,resolved=fetch(url,2*1024*1024)
            if identity['model'].lower() not in page.decode(errors='replace').lower():continue
            for image in Images(page.decode(errors='replace')).urls[:2]:candidates.append((urljoin(resolved,image),resolved))
        except Exception as e:notes.append(str(e)[:160])
    return candidates[:6],notes


CATEGORIES = {
    'photos': ('Photos', 'product photos'),
    'cad': ('CAD files', '(STEP OR STP OR CAD OR Fusion) model'),
    'drawings': ('Engineering drawings', '(engineering OR dimensioned OR technical) drawing'),
    'interfaces': ('Interface drawings', '(rail OR latch OR mounting OR interface) dimensions drawing'),
    'manuals': ('Manuals & exploded diagrams', '(manual OR service OR exploded OR parts) diagram PDF'),
    'scans': ('Scans & STL models', '(3D scan OR STL OR mesh) model'),
    'accessories': ('Compatible accessory models', '(holder OR mount OR adapter) (CAD OR STEP OR STL)')
}

def search_materials(identity):
    """Save bounded discovery links, never treat search snippets as verified geometry."""
    from concurrent.futures import ThreadPoolExecutor
    if not identity.get('confirmed') or not identity.get('model'):
        raise ValueError('Confirm an exact model number before searching')
    def search(entry):
        key,(label,terms)=entry
        query='"'+identity.get('brand','')+'" "'+identity['model']+'" '+identity.get('name','')+' '+terms
        search_url='https://www.bing.com/search?q='+quote(query)
        group={'category':key,'label':label,'search_url':search_url,'results':[],'status':'complete'}
        try:
            raw,_=fetch('https://www.bing.com/search?format=rss&q='+quote(query),1024*1024)
            tree=ElementTree.fromstring(raw)
            seen=set()
            for item in tree.findall('./channel/item'):
                url=item.findtext('link') or ''
                parsed=urlsplit(url)
                if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or url in seen:continue
                seen.add(url)
                title=(item.findtext('title') or 'Reference')[:300]
                snippet=(item.findtext('description') or '')[:600]
                import re
                normalized=lambda text: re.sub(r'[^a-z0-9]', '', text.casefold())
                match=normalized(identity['model']) in normalized(title+' '+snippet+' '+url)
                if not match:continue
                group['results'].append({'title':title,'url':url,'host':parsed.hostname,'snippet':snippet,'model_match':'Model number mentioned — verify variant' if match else 'Exact model not established','dimensions_verified':False})
                if len(group['results'])==5:break
        except Exception:
            group['status']='unavailable'
        return group
    with ThreadPoolExecutor(max_workers=4) as pool:
        groups=list(pool.map(search,CATEGORIES.items()))
    return {'identity':dict(identity),'groups':groups,'note':'Search results are reference candidates. Check model, dimensions, and reuse permission at the original source before using a file.'}
