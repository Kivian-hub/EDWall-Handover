from project_service import *
import base64
ver,tag=sys.argv[1:3]
sys.path.insert(0,str(b/ver/'Server'))
from handover.auth import AuthStore

steps=[('R15','receiveOP','Получить шесть ответов на прежние замечания с файлами и решениями.'),
       ('R15','recheckOP','Проверить все 48 строк по каждому полю и сверить основания по четырём удержанным.'),
       ('R15','referOP','Направить результаты повторной проверки R13 отдельно от окончательного импорта.'),
       ('R13','receiveSupply','Принять результат сравнения владельца с изменённой ведомостью.'),
       ('R13','recheckSupply','Пересверить два источника по всем строкам с документами, моделью и выводами о замечаниях.'),
       ('R13','routeSupply','Направить R09 результат полной сверки. Выдача заказчику до отдельного решения Audit запрещена.')]
for code in ['NPS','KOT']:
 folder=b/tag/code
 folder.mkdir(parents=True)
 path=b/'projects'/code/'operating'/code/'grounds/pins.json'
 pin={'NPS':'9f60ead80a24908293a76d1c549b12bdede6f9cf1cd2d456a1d86fccf47afce1','KOT':'201cfc9ee6190454d383d4f0b35e70e7c069b1f249e9ecc9f50a4a479e863a9d'}[code]
 assert sha(path.read_bytes())==pin
 opts=['--supply-operating','--supply-review',path,'--supply-sha256',pin]
 auth=AuthStore(folder/'auth.sqlite')
 credentials={r:secrets.token_urlsafe(26) for r in ['R13','R14','R15']}
 for role,secret in credentials.items():auth.add_user(code+'-'+role,secret,role='scoped')
 log=[]
 def req(role,data,want=200):
  st,raw,_=call(info,'/intake/action',sessions[role],data=data)
  log.append(dict(actor=role,input=data,status=st,digest=sha(raw.encode())))
  assert st==want,(st,role,data['action'],raw[:70])
  return json.loads(raw)
 view=dict(action='view')
 sent=[]
 for n in range(3):
  with serve(ver,folder,*opts) as info:
   sessions={r:login(info,code+'-'+r,secret)for r,secret in credentials.items()}
   req('R14',view,403)
   if n==0:
    req('R13',view,403)
    v=req('R15',view);scope=v['subject']
    assert len(v['replies'])==6 and len(v['held'])==4
    for reply in v['replies']:
     q=dict(action='document',subject=scope,sha256=reply['sha256'])
     req('R13',q,403)
     file=req('R15',q)
     raw=base64.b64decode(file['content'])
     assert raw.startswith(b'%PDF-') and sha(raw)==reply['sha256']
     (folder/file['name']).write_bytes(raw)
   for r,q in sent:assert req(r,q)['replayed']
   for r,action,reason in steps[n*3:n*3+3]:
    state=req(r,view)
    assert state['actions']==[action] and not state['issueAllowed']
    q=dict(action=action,subject=scope,reason=reason,requestId=code+'-'+action)
    req('R13' if r=='R15' else 'R15',q,403)
    for bad in [dict(subject=dict(scope,project='wrong')),dict(action='issue'),dict(editSource=True),dict(action='trial')]:
     req(r,dict(q,**bad),403)
    assert req(r,view)==state
    taken=req(r,q)
    assert not taken['replayed'] and req(r,q)['replayed']
    sent.append((r,q))
    e=taken['event'];print(code,action,e['actor'],e['id'],e['at'],flush=True)
   if n==2:
    out=folder/'outbox';out.mkdir()
    for role in ['R13','R15']:
     report=req(role,dict(action='report',subject=scope))
     assert report['result']['eligible']==48 and report['result']['documents']==144 and len(report['reviewed'])==48
     assert report['imported']==0 and report['result']['auditRequired'] and not report['issueAllowed']
     assert report['before']!=report['after'] and not req(role,view)['held']
     save(out/(role+'.json'),report)
    checks=''.join(sha(p.read_bytes())+'  '+p.name+'\n' for p in sorted(out.iterdir()))
    (out/'SHA256SUMS.txt').write_bytes(checks.encode())
    print(code,'READY',sha(checks.encode()),report['before'],report['after'])
 save(folder/'calls.json',log)
