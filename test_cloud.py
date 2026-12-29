"""Integration smoke test using real rclone and a disposable local encrypted remote."""
import hashlib, http.client, json, os, pathlib, socket, subprocess, sys, tempfile, time, urllib.parse
HERE=pathlib.Path(__file__).resolve().parent
def check():
  with tempfile.TemporaryDirectory() as t:
    t=pathlib.Path(t); data=t/'objects'; data.mkdir(); config=t/'rclone.conf'
    obscured=subprocess.check_output(['rclone','obscure','integration-test-key']).decode().strip()
    config.write_text(f'[vault]\ntype = crypt\nremote = {data}\nfilename_encryption = standard\ndirectory_name_encryption = true\npassword = {obscured}\n')
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close()
    salt='12'*16; pw='test-password-not-real'
    settings={'remote':'vault:','rclone':subprocess.check_output(['which','rclone']).decode().strip(),'rclone_config':str(config),'salt':salt,'hash':hashlib.pbkdf2_hmac('sha256',pw.encode(),bytes.fromhex(salt),600000).hex(),'port':port}
    s=t/'settings.json';s.write_text(json.dumps(settings))
    p=subprocess.Popen([sys.executable,str(HERE/'cloud.py'),'--settings',str(s),'serve'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
      def req(method,path,body=None,headers=None):
        conn=http.client.HTTPConnection('127.0.0.1',port,timeout=40)
        try:
          conn.request(method,path,body,headers or {}); r=conn.getresponse(); return r.status,dict(r.getheaders()),r.read()
        finally: conn.close()
      for i in range(50):
        try:
          if req('GET','/')[0]==200:break
        except OSError:time.sleep(.1)
      assert req('GET','/api/list')[0]==401
      status,h,b=req('POST','/api/login',json.dumps({'password':pw}),{'Content-Type':'application/json','X-Cloud-Login':'1'})
      assert status==200,(status,b); cookie=h['Set-Cookie'].split(';')[0];csrf=json.loads(b)['csrf']
      h={'Cookie':cookie,'X-Cloud-CSRF':csrf,'Content-Type':'application/json'}
      def api(route,body=None):return req('POST','/api/'+route,json.dumps(body),h) if body is not None else req('GET','/api/'+route,headers=h)
      assert api('mkdir',{'path':'','name':'Photos'})[0]==200
      assert req('POST','/api/mkdir','{}',{'Cookie':cookie,'Content-Type':'application/json'})[0]==403
      content=b'0123456789'*10000
      u='/api/upload?'+urllib.parse.urlencode({'path':'Photos','name':'sample.txt'})
      assert req('POST',u,content,{'Cookie':cookie,'X-Cloud-CSRF':csrf})[0]==200
      assert req('POST',u,content,{'Cookie':cookie,'X-Cloud-CSRF':csrf})[0]==409
      assert json.loads(api('list?path=Photos')[2])['files'][0]['name']=='sample.txt'
      f='/api/file?path=Photos%2Fsample.txt'
      status,headers,body=req('GET',f,headers=h);assert status==200 and body==content
      status,headers,body=req('GET',f,headers={**h,'Range':'bytes=10-19'});assert status==206 and body==content[10:20]
      assert api('rename',{'path':'Photos/sample.txt','name':'renamed.txt'})[0]==200
      assert api('trash',{'path':'Photos/renamed.txt'})[0]==200
      assert not json.loads(api('list?path=Photos')[2])['files']
      status,_,raw=api('list?path=_Trash');assert status==200
      folder=json.loads(raw)['files'][0]['name']
      assert api('restore',{'path':'_Trash/'+folder+'/renamed.txt'})[0]==200
      assert req('GET','/api/file?path=renamed.txt',headers=h)[2]==content
      assert api('rename',{'path':'Photos','name':'New Photos'})[0]==200
      assert api('list?path=New+Photos')[0]==200
      assert api('list?path=..')[0]==400
      assert b'sample.txt' not in b' '.join(str(f).encode() for f in data.rglob('*'))
      assert all(content not in f.read_bytes() for f in data.rglob('*') if f.is_file())
      assert api('logout',{})[0]==200
      assert api('list')[0]==401
      print("PASS: authentication, CSRF, folder creation, encrypted upload, duplicate rejection, listing, download, byte range, rename, trash, restore, directory rename, traversal protection, logout")
    finally: p.terminate();p.wait()
if __name__=='__main__': check()
