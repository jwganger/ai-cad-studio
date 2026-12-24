"""OneDrive app-folder transport. A valid owner-consented access token is required.

No embedded application IDs, third-party credentials, or local-sync-as-cloud claims.
"""
import json,re
from pathlib import PurePosixPath
from urllib.parse import quote,urlparse
from urllib.request import Request,build_opener,HTTPRedirectHandler,urlopen
from urllib.error import HTTPError
from .store import IntegrityError,digest

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):return None

class GraphDrive:
    API='https://graph.microsoft.com/v1.0'
    def __init__(self,token):self.token=token;self.root_id=None;self.folders={}
    def request(self,method,path,data=None,headers=None):
        if not path.startswith('/'):raise IntegrityError('Graph request must be relative')
        req=Request(self.API+path,data=data,method=method,headers={'Authorization':'Bearer '+self.token(),'Content-Type':'application/json',**(headers or {})})
        # Do not forward Authorization through arbitrary redirects.
        return build_opener(NoRedirect).open(req,timeout=60)
    def js(self,method,path,value=None):
        with self.request(method,path,json.dumps(value).encode() if value is not None else None) as response:return json.load(response)
    def root(self):
        if self.root_id is None:self.root_id=self.js('GET','/me/drive/special/approot')['id'];self.folders['']=self.root_id
        return self.root_id
    @staticmethod
    def parts(key):
        p=PurePosixPath(key)
        if p.is_absolute() or '..' in p.parts or '\\' in key or ':' in key or not p.parts:raise IntegrityError('Unsafe cloud path')
        return p.parts
    def item(self,key):
        self.parts(key)
        return '/me/drive/items/'+quote(self.root(),safe='')+':/'+quote(key,safe='/')
    def ensure_folder(self,key):
        self.root();parts=self.parts(key) if key else ();parent=''
        for part in parts:
            current='/'.join(filter(None,(parent,part)))
            if current not in self.folders:
                try:item=self.js('GET',self.item(current))
                except HTTPError as exc:
                    if exc.code!=404:raise
                    item=self.js('POST','/me/drive/items/'+quote(self.folders[parent],safe='')+'/children',{'name':part,'folder':{},'@microsoft.graph.conflictBehavior':'fail'})
                if 'folder' not in item:raise IntegrityError('Cloud path conflicts with a file')
                self.folders[current]=item['id']
            parent=current
        return self.folders[key]
    def put(self,key,data):
        parts=self.parts(key);self.ensure_folder('/'.join(parts[:-1]))
        try:
            self.js('GET',self.item(key))
        except HTTPError as exc:
            if exc.code!=404:raise
        else:
            if self.get(key)!=data:raise IntegrityError('Refusing to overwrite a different cloud asset')
            return
        if len(data)>200*1024*1024:raise IntegrityError('This transport currently supports files up to 200 MiB; upload-session support is required for larger files')
        with self.request('PUT',self.item(key)+':/content',data,{'Content-Type':'application/octet-stream','If-None-Match':'*'}) as response:response.read()
    def get(self,key):
        try:
            with self.request('GET',self.item(key)+':/content') as response:return response.read()
        except HTTPError as exc:
            if exc.code not in (301,302,303,307,308):raise
            url=exc.headers.get('Location','')
            if urlparse(url).scheme!='https':raise IntegrityError('Unsafe cloud download redirect')
            # Download URL is returned by authenticated Graph; no bearer token sent to it.
            with urlopen(url,timeout=60) as response:return response.read()
    def delete_snapshot(self,sid):
        if not re.fullmatch(r'[0-9]{8}T[0-9]{6}Z-[a-f0-9]{32}',sid):raise IntegrityError('Unsafe cloud retention target')
        with self.request('DELETE',self.item('Backups/'+sid)) as response:response.read()

class SyncFolder:
    """Local desktop-sync staging only. Deliberately cannot verify remote content."""
    def __init__(self,root):
        from pathlib import Path
        self.root=Path(root).resolve()
    def put(self,key,data):
        from .backup import write_file
        GraphDrive.parts(key);p=self.root.joinpath(*PurePosixPath(key).parts)
        if not p.resolve().is_relative_to(self.root):raise IntegrityError('Unsafe sync target')
        if p.exists():
            if p.read_bytes()!=data:raise IntegrityError('Refusing to overwrite local snapshot')
        else:write_file(p,data)
    def get(self,key):raise IntegrityError('Cloud verification unavailable: desktop sync folder is only local evidence')
