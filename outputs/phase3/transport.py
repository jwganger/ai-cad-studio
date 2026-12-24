"""Local network HTTPS, explicit pairing, scoped certificate trust."""
import ssl,secrets,time,threading,json,ipaddress,os,hashlib,re
from datetime import datetime,timedelta,timezone
from http.cookies import SimpleCookie
from cryptography import x509
from cryptography.x509.oid import NameOID,ExtendedKeyUsageOID
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from credentials import PRIVATE,protected
IP=os.environ.get('DESIGN_LAN_IP','<LAN-IP>');TLS_PORT=8769
LOCK=threading.Lock();CODE=None;EXPIRES=0;ATTEMPTS=0
SESSION_FILE=PRIVATE/'remembered-phones.dpapi'
SESSION_SECONDS=30*86400

def _load_sessions():
    if not SESSION_FILE.exists():return {}
    data=json.loads(protected(SESSION_FILE.read_bytes(),True))
    if not isinstance(data,dict) or data.get('format')!=1 or not isinstance(data.get('sessions'),dict):
        raise ValueError('Saved phone access could not be read. Use Forget saved phones on the PC to reset it.')
    return data['sessions']

def _save_sessions(sessions):
    SESSION_FILE.parent.mkdir(parents=True,exist_ok=True)
    temp=SESSION_FILE.with_name(SESSION_FILE.name+'.'+secrets.token_hex(8)+'.tmp')
    try:
        with temp.open('xb') as f:
            f.write(protected(json.dumps({'format':1,'sessions':sessions},allow_nan=False).encode()))
            f.flush();os.fsync(f.fileno())
        os.replace(temp,SESSION_FILE)
    finally:temp.unlink(missing_ok=True)

def cookie_header(token):
    if not re.fullmatch(r'[A-Za-z0-9_-]{43}',token):raise ValueError('Invalid device token')
    return f'design-device={token}; Path=/; Max-Age={SESSION_SECONDS}; HttpOnly; Secure; SameSite=Strict'

def forget_phones():
    global CODE
    with LOCK:
        _save_sessions({});CODE=None
    return {'ok':True,'message':'Saved phones signed out. Connect each phone again when needed.'}
def pairing():
    global CODE,EXPIRES,ATTEMPTS
    with LOCK:
        CODE=secrets.token_hex(4).upper();EXPIRES=time.time()+600;ATTEMPTS=0
        return {'code':CODE,'expires_seconds':600,'url':f'https://{IP}:{TLS_PORT}/phone','certificate_url':f'http://{IP}:8770/','fingerprint':certificate_fingerprint()}
def pair(code):
    global CODE,ATTEMPTS
    with LOCK:
        ATTEMPTS+=1
        if ATTEMPTS>10 or time.time()>EXPIRES or not CODE or not secrets.compare_digest(str(code).upper().replace(' ',''),CODE):raise ValueError('Pairing code is invalid or expired. Generate a new code on the PC.')
        now=time.time();sessions={k:v for k,v in _load_sessions().items() if v['expires']>now}
        if len(sessions)>=20:raise ValueError('Too many remembered browsers. Use Forget saved phones on the PC first.')
        token=secrets.token_urlsafe(32);entry={'csrf':secrets.token_urlsafe(32),'expires':now+SESSION_SECONDS}
        sessions[hashlib.sha256(token.encode()).hexdigest()]=entry
        _save_sessions(sessions);CODE=None
        return token,entry
def session(cookie):
    try:
        c=SimpleCookie();c.load(cookie or '');token=c['design-device'].value
        if not re.fullmatch(r'[A-Za-z0-9_-]{43}',token):return None
        with LOCK:
            sessions=_load_sessions();key=hashlib.sha256(token.encode()).hexdigest();s=sessions.get(key);now=time.time()
            if not s or s['expires']<=now:return None
            # Renew on use, at most once an hour on disk. Cookie follows that exact expiry.
            if s['expires']<now+SESSION_SECONDS-3600:
                s['expires']=now+SESSION_SECONDS;_save_sessions(sessions)
            remaining=max(0,int(s['expires']-now))
            return {**s,'cookie':cookie_header(token).replace(f'Max-Age={SESSION_SECONDS}',f'Max-Age={remaining}')}
    except Exception:return None
def certificate_fingerprint():
    return x509.load_pem_x509_certificate((PRIVATE/'phone-ca.pem').read_bytes()).fingerprint(hashes.SHA256()).hex().upper()
def prepare_tls():
    PRIVATE.mkdir(parents=True,exist_ok=True);ca_path=PRIVATE/'phone-ca.pem';cert_path=PRIVATE/'phone-server.pem';key_path=PRIVATE/'phone-server.dpapi'
    if not all(p.exists() for p in [ca_path,cert_path,key_path]):
        start=datetime.now(timezone.utc)-timedelta(minutes=5);end=start+timedelta(days=180)
        ca_key=rsa.generate_private_key(public_exponent=65537,key_size=2048);server_key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'AI CAD Studio local phone access')])
        ca=x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(ca_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(start).not_valid_after(end).add_extension(x509.BasicConstraints(ca=True,path_length=0),True).add_extension(x509.KeyUsage(False,False,False,False,False,True,True,None,None),True).add_extension(x509.NameConstraints([x509.IPAddress(ipaddress.ip_network(IP+'/32')),x509.DNSName('localhost')],None),True).sign(ca_key,hashes.SHA256())
        leaf=x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,IP)])).issuer_name(name).public_key(server_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(start).not_valid_after(end).add_extension(x509.BasicConstraints(ca=False,path_length=None),True).add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(IP)),x509.DNSName('localhost')]),False).add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),False).sign(ca_key,hashes.SHA256())
        ca_path.write_bytes(ca.public_bytes(serialization.Encoding.PEM));cert_path.write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
        key_path.write_bytes(protected(server_key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())))
        # CA signing key is not retained; this trust cannot issue additional certificates.
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    temp=PRIVATE/('tls-'+secrets.token_hex(12)+'.pem')
    try:
        temp.write_bytes(protected(key_path.read_bytes(),True));ctx.load_cert_chain(cert_path,temp)
    finally:temp.unlink(missing_ok=True)
    return ctx
