#!/usr/bin/env python3
"""Personal Cloud: single-user, localhost-only web server backed by rclone."""
import argparse, base64, getpass, hashlib, hmac, json, mimetypes, os, re, secrets
import shutil, subprocess, tempfile, threading, time, urllib.parse
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from datetime import datetime, timezone

APP = Path(__file__).resolve().parent
os.umask(0o077)
MAX_FILE = 2 * 1024**3
KEEP_FREE = 256 * 1024**2
SESSION_SECONDS = 12 * 3600
MUTATE = threading.Lock()
AUTH = threading.Lock()
UPLOAD = threading.BoundedSemaphore(1)
DOWNLOAD = threading.BoundedSemaphore(4)
SESSIONS = {}
FAILURES = []
SETTINGS = {}
class CloudError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message); self.status = status

def validate_piece(s):
    if not isinstance(s,str) or s in ('','.','..') or len(s.encode('utf-8')) > 200 or any(ord(c)<32 or ord(c)==127 or c in '/\\:' for c in s):
        raise CloudError("Invalid file or folder name.")
    return s

def pathcheck(s):
    if not isinstance(s,str) or len(s)>3000: raise CloudError("Invalid path.")
    return '/'.join(validate_piece(p) for p in s.split('/')) if s else ''

def join(p,n): return '/'.join(filter(None,[pathcheck(p),validate_piece(n)]))
def target(p=''):
    p=pathcheck(p)
    base=SETTINGS['remote']
    return base+('' if base.endswith((':','/')) or not p else '/')+p

def command(*args):
    return [SETTINGS['rclone'],'--config',SETTINGS['rclone_config'],'--contimeout','15s','--timeout','90s','--retries','2',*args]

def run(*args, timeout=180):
    try:
        r=subprocess.run(command(*args),stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout)
    except subprocess.TimeoutExpired: raise CloudError("Storage request timed out. Try again.",504)
    except OSError: raise CloudError("rclone is unavailable.",503)
    if r.returncode:
        print("Storage error:",r.stderr.decode(errors='replace')[-1600:],flush=True)
        raise CloudError("Cloud storage request failed. Check your internet connection, quota or server logs.",502)
    return r.stdout

def listing(p):
    return json.loads(run('lsjson',target(p),'--no-mimetype'))

def entry(p):
    p=pathcheck(p)
    if not p: raise CloudError("Select a file or folder.")
    parent,_,name=p.rpartition('/')
    for item in listing(parent):
        if item['Name']==name: return item
    raise CloudError("File or folder not found.",404)

def no_duplicate(p,n):
    if any(x['Name'].casefold()==n.casefold() for x in listing(p)):
        raise CloudError("That name already exists. Rename the new file first.",409)

def password_hash(password,salt):
    return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600_000).hex()

def init(args):
    p=Path(args.settings).expanduser()
    if p.exists(): raise SystemExit("Settings already exist; not overwriting them.")
    p.parent.mkdir(parents=True,exist_ok=True)
    r=shutil.which('rclone')
    if not r: raise SystemExit("Install rclone first.")
    remote=args.remote
    if not re.fullmatch(r'[A-Za-z0-9_-]+:[^\r\n]*',remote):
        raise SystemExit("Use a configured rclone remote, e.g. vault:")
    password=getpass.getpass("Choose a cloud password (at least 12 characters): ")
    if len(password)<12 or len(password)>256: raise SystemExit("Use 12–256 characters.")
    if password!=getpass.getpass("Repeat password: "): raise SystemExit("Passwords do not match.")
    salt=secrets.token_hex(16)
    cfg={'remote':remote,'rclone':r,'rclone_config':str(Path(args.rclone_config).expanduser().resolve()),'salt':salt,'hash':password_hash(password,salt),'port':args.port}
    with p.open('x') as f: json.dump(cfg,f,indent=2)
    p.chmod(0o600)
    print("Private server settings created.")

def session():
    token=secrets.token_urlsafe(32)
    csrf=secrets.token_urlsafe(32)
    with AUTH:
        now=time.time()
        for key in list(SESSIONS):
            if SESSIONS[key][0]<now: del SESSIONS[key]
        if len(SESSIONS)>=64: del SESSIONS[min(SESSIONS,key=lambda k:SESSIONS[k][0])]
        SESSIONS[token]=(now+SESSION_SECONDS,csrf)
    return token,csrf

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    server_version='PersonalCloud/1.0'
    def setup(self):
        super().setup(); self.connection.settimeout(120)
    def log_message(self,fmt,*args):
        # Do not log file paths, tokens or credentials.
        print(f"{self.command} request",flush=True)
    def headers_common(self):
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; media-src 'self'; connect-src 'self'; frame-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
    def respond(self,status,data,ctype='application/json; charset=utf-8',extra=None):
        self.send_response(status); self.headers_common()
        self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(data)))
        if extra:
            for k,v in extra.items(): self.send_header(k,v)
        self.end_headers()
        if self.command!='HEAD': self.wfile.write(data)
    def json(self,obj,status=200,extra=None):
        self.respond(status,json.dumps(obj,ensure_ascii=False).encode(),extra=extra)
    def params(self):
        u=urllib.parse.urlsplit(self.path)
        return u.path,{k:v[-1] for k,v in urllib.parse.parse_qs(u.query,keep_blank_values=True).items()}
    def token(self):
        try:
            c=cookies.SimpleCookie(self.headers.get('Cookie',''))
            return c['cloud_session'].value if 'cloud_session' in c else ''
        except cookies.CookieError: return ''
    def auth(self):
        with AUTH:
            s=SESSIONS.get(self.token())
            return s[1] if s and s[0]>time.time() else None
    def require(self,csrf=False):
        s=self.auth()
        if not s: raise CloudError("Please sign in.",401)
        if csrf and not hmac.compare_digest(self.headers.get('X-Cloud-CSRF',''),s):
            raise CloudError("Security check failed. Reload the page.",403)
        return s
    def length(self,limit):
        if self.headers.get('Transfer-Encoding'): raise CloudError("Unsupported transfer encoding.",400)
        try: n=int(self.headers.get('Content-Length',''))
        except ValueError: raise CloudError("Content length required.",411)
        if n<0 or n>limit: raise CloudError("Request is too large.",413)
        return n
    def body_json(self):
        if self.headers.get_content_type()!='application/json': raise CloudError("Expected JSON.",415)
        n=self.length(16384)
        try:
            obj=json.loads(self.rfile.read(n))
            if not isinstance(obj,dict): raise ValueError
            return obj
        except (ValueError,UnicodeError): raise CloudError("Invalid request.")
    def cookie(self,token,maxage):
        host=self.headers.get('Host','').split(':')[0].lower()
        # Everything except loopback browser access uses a Secure cookie.
        secure='' if host in ('127.0.0.1','localhost') and self.headers.get('X-Forwarded-Proto','')!='https' else '; Secure'
        return f'cloud_session={token}; Path=/; Max-Age={maxage}; HttpOnly; SameSite=Strict{secure}'
    def handle_login(self):
        if self.headers.get('X-Cloud-Login')!='1': raise CloudError("Security check failed.",403)
        p=self.body_json().get('password','')
        if not isinstance(p,str) or len(p)>256: raise CloudError("Incorrect password.",401)
        with AUTH:
            now=time.time(); FAILURES[:]=[x for x in FAILURES if x>now-60]
            if len(FAILURES)>=8: raise CloudError("Too many attempts. Wait one minute.",429)
            FAILURES.append(now)
        if not hmac.compare_digest(password_hash(p,SETTINGS['salt']),SETTINGS['hash']):
            raise CloudError("Incorrect password.",401)
        token,csrf=session()
        self.json({'csrf':csrf},extra={'Set-Cookie':self.cookie(token,SESSION_SECONDS)})
    def do_GET(self): self.dispatch(False)
    def do_HEAD(self): self.dispatch(False)
    def do_POST(self): self.dispatch(True)
    def dispatch(self,post):
        try:
            route,q=self.params()
            if not post and route in ('/','/app.js','/style.css'):
                name={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}[route]
                typ={'/':'text/html','/app.js':'text/javascript','/style.css':'text/css'}[route]
                self.respond(200,(APP/name).read_bytes(),typ+'; charset=utf-8'); return
            if post and route=='/api/login': self.handle_login(); return
            if not post and route=='/api/session':
                s=self.auth(); self.json({'authenticated':bool(s),'csrf':s}); return
            csrf=self.require(post)
            if post:
                if route=='/api/logout':
                    with AUTH: SESSIONS.pop(self.token(),None)
                    self.json({'ok':True},extra={'Set-Cookie':self.cookie('',0)}); return
                if route=='/api/upload': self.upload(q); return
                data=self.body_json()
                p=pathcheck(data.get('path',''))
                with MUTATE:
                    if route=='/api/mkdir':
                        n=validate_piece(data.get('name')); no_duplicate(p,n)
                        run('mkdir',target(join(p,n)))
                    elif route=='/api/rename':
                        old=entry(p); n=validate_piece(data.get('name')); parent=p.rpartition('/')[0]
                        if old['Name']==n: self.json({'ok':True}); return
                        no_duplicate(parent,n)
                        run('moveto',target(p),target(join(parent,n)),timeout=600)
                    elif route=='/api/restore':
                        parts=p.split('/')
                        if len(parts)!=3 or parts[0]!='_Trash':
                            raise CloudError("Open a dated Trash folder and select its original item.")
                        entry(p)
                        n=parts[-1]; no_duplicate('',n)
                        run('moveto',target(p),target(n),timeout=600)
                        try: run('rmdir',target('/'.join(parts[:2])))
                        except CloudError: pass
                    elif route=='/api/trash':
                        entry(p)
                        if p=='_Trash' or p.startswith('_Trash/'):
                            raise CloudError("Files in Trash can be restored by moving them with rclone; permanent deletion is disabled in the app.")
                        run('mkdir',target('_Trash'))
                        stamp=datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
                        run('mkdir',target('_Trash/'+stamp))
                        run('moveto',target(p),target('_Trash/'+stamp+'/'+p.rsplit('/',1)[-1]),timeout=600)
                    else: raise CloudError("Unknown action.",404)
                self.json({'ok':True}); return
            if route=='/api/list':
                p=pathcheck(q.get('path',''))
                files=listing(p)
                self.json({'path':p,'files':[{'name':f['Name'],'dir':bool(f['IsDir']),'size':f['Size'],'modified':f.get('ModTime','')} for f in files]})
            elif route=='/api/quota':
                try:
                    self.json(json.loads(run('about',target(),'--json',timeout=30)))
                except CloudError: self.json({'unavailable':True})
            elif route=='/api/file': self.download(q)
            else: raise CloudError("Not found.",404)
        except CloudError as e:
            self.close_connection=True
            try: self.json({'error':str(e)},e.status)
            except OSError: pass
        except (BrokenPipeError,ConnectionResetError,TimeoutError):
            self.close_connection=True
        except Exception as e:
            self.close_connection=True
            print("Unexpected error:",type(e).__name__,str(e)[:300],flush=True)
            try: self.json({'error':'Unexpected server error. Check the logs.'},500)
            except OSError: pass
    def upload(self,q):
        p=pathcheck(q.get('path','')); n=validate_piece(q.get('name'))
        size=self.length(MAX_FILE)
        if not UPLOAD.acquire(False): raise CloudError("Another upload is running. Try again.",429)
        tmp=None
        try:
            with MUTATE:
                no_duplicate(p,n)
                tempdir=Path(SETTINGS['state_dir'])/'staging'
                tempdir.mkdir(exist_ok=True)
                if shutil.disk_usage(tempdir).free < size+KEEP_FREE:
                    raise CloudError("Not enough temporary Mac storage. Free space or upload a smaller file.",507)
                fd,tmp=tempfile.mkstemp(dir=tempdir,prefix='upload-')
                with os.fdopen(fd,'wb') as f:
                    remaining=size
                    while remaining:
                        chunk=self.rfile.read(min(1024*1024,remaining))
                        if not chunk: raise CloudError("Upload was interrupted.")
                        f.write(chunk); remaining-=len(chunk)
                # Recheck before writing, preventing accidental overwrites through the dashboard.
                no_duplicate(p,n)
                run('copyto',tmp,target(join(p,n)),'--immutable',timeout=7200)
            self.json({'ok':True})
        finally:
            if tmp:
                try: os.unlink(tmp)
                except FileNotFoundError: pass
            UPLOAD.release()
    def download(self,q):
        p=pathcheck(q.get('path','')); obj=entry(p)
        if obj['IsDir'] or obj['Size']<0: raise CloudError("This file cannot be downloaded.")
        size=obj['Size']; start=0; end=size-1; status=200
        rng=self.headers.get('Range')
        if rng:
            match=re.fullmatch(r'bytes=(\d*)-(\d*)',rng)
            if not match or not size or not any(match.groups()):
                self.respond(416,b'',extra={'Content-Range':f'bytes */{size}'}); return
            a,b=match.groups()
            if a: start=int(a); end=min(int(b),size-1) if b else size-1
            else: start=max(0,size-int(b))
            if start>=size or start>end:
                self.respond(416,b'',extra={'Content-Range':f'bytes */{size}'}); return
            status=206
        count=max(0,end-start+1)
        name=obj['Name']; mime=mimetypes.guess_type(name)[0] or 'application/octet-stream'
        allowed={'image/jpeg','image/png','image/gif','image/webp','image/avif','video/mp4','video/webm','video/quicktime','audio/mpeg','audio/mp4','audio/wav','audio/ogg','application/pdf','text/plain'}
        inline=q.get('inline')=='1' and mime in allowed
        if not DOWNLOAD.acquire(False): raise CloudError("Too many concurrent downloads.",429)
        proc=None; headers_sent=False
        try:
            if self.command!='HEAD' and count:
                proc=subprocess.Popen(command('cat',target(p),'--offset',str(start),'--count',str(count)),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
                first=proc.stdout.read(min(65536,count))
                if not first: raise CloudError("Could not retrieve file from storage.",502)
            else: first=b''
            self.send_response(status); self.headers_common()
            self.send_header('Content-Type',mime if inline else 'application/octet-stream')
            self.send_header('Content-Disposition',('inline' if inline else 'attachment')+"; filename*=UTF-8''"+urllib.parse.quote(name,safe=''))
            self.send_header('Accept-Ranges','bytes'); self.send_header('Content-Length',str(count))
            if status==206: self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
            self.end_headers(); headers_sent=True
            if self.command=='HEAD': return
            if proc:
                self.wfile.write(first); left=count-len(first)
                while left:
                    c=proc.stdout.read(min(65536,left))
                    if not c: self.close_connection=True; break
                    self.wfile.write(c); left-=len(c)
        except (OSError,CloudError):
            if headers_sent: self.close_connection=True
            else: raise
        finally:
            if proc:
                if proc.poll() is None: proc.kill()
                proc.stdout.close(); proc.wait()
            DOWNLOAD.release()

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--settings',default=str(APP/'settings.json'))
    sub=p.add_subparsers(dest='action',required=True)
    i=sub.add_parser('init'); i.add_argument('--remote',default='vault:'); i.add_argument('--rclone-config',required=True); i.add_argument('--port',type=int,default=8765)
    sub.add_parser('serve')
    args=p.parse_args()
    if args.action=='init': init(args);return
    global SETTINGS
    settings=Path(args.settings).expanduser().resolve()
    SETTINGS=json.loads(settings.read_text()); SETTINGS['state_dir']=str(settings.parent)
    # Remove abandoned upload staging files from a previous crash.
    staging=settings.parent/'staging'
    if staging.exists():
        for f in staging.glob('upload-*'):
            if f.is_file(): f.unlink()
    with ThreadingHTTPServer(('127.0.0.1',SETTINGS['port']),Handler) as srv:
        print(f"Personal Cloud listening on http://127.0.0.1:{SETTINGS['port']}",flush=True)
        srv.serve_forever()
if __name__=='__main__': main()
