from pathlib import Path as P
from datetime import datetime,timezone
import sys,subprocess as sp,os,json,http.client as http,urllib.parse as up,contextlib,secrets,hashlib
b=P(__file__).resolve().parent
s=b/'inputs'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf8')
def sha(raw):return hashlib.sha256(raw).hexdigest()
def call(info,path,cookie='',form=None,data=None):
 url=up.urlsplit(info['origin'])
 conn=http.HTTPConnection(url.hostname,url.port,timeout=10)
 head=dict(Origin=info['origin'],Cookie=cookie)
 body=None
 if form is not None:body=up.urlencode(form);head['Content-Type']='application/x-www-form-urlencoded'
 if data is not None:body=json.dumps(data).encode();head['Content-Type']='application/json'
 conn.request('GET' if body is None else 'POST',path,body,head)
 r=conn.getresponse();raw=r.read().decode('utf8')
 headers=dict((k.lower(),v) for k,v in r.getheaders())
 conn.close()
 return r.status,raw,headers
def login(info,user,pw):
 st,raw,head=call(info,'/login',form=dict(username=user,password=pw))
 assert st==303,(st,raw[:100])
 return head['set-cookie'].split(';')[0]
@contextlib.contextmanager
def serve(version,work,*opts):
 root=b/version/'Server'
 cmd=[sys.executable,'-B','-m','handover.server_local','serve','--data-dir',str(work/'state'),'--auth-db',str(work/'auth.sqlite'),'--stop-on-eof','--supply-state',str(work/'session.sqlite'),*map(str,opts)]
 print('cwd',root,sp.list2cmdline(cmd),flush=True)
 with (work/'requests.log').open('ab') as err:
  p=sp.Popen(cmd,cwd=root,env=dict(os.environ,PYTHONPATH=str(root)+os.pathsep+str(b/"runtime") if "--receive-policy" in opts else str(root)),stdin=sp.PIPE,stdout=sp.PIPE,stderr=err)
  try:
   info=json.loads(p.stdout.readline());print('started',p.pid,info,flush=True)
   yield info
  finally:
   p.stdin.close()
   print('stopped',p.pid,p.wait(timeout=15),flush=True)
   assert p.returncode==0
