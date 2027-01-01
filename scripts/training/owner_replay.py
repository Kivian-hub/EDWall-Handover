from project_service import *
import base64, shutil
ver,tag=sys.argv[1:3]
sys.path.insert(0,str(b/ver/'Server'))
from handover.auth import AuthStore
steps=[('R15','readCases','Приняты адресные карточки R09. Проверить первичные реестры по каждой строке.'),
       ('R15','recordDifferences','Сверены 48 активов и идентификаторы поставки. Неполные сведения удержать до поступления ответов по OP.'),
       ('R15','resolveCases','Применить основной ключ из листа Активы по совпадающим ID, изделию и серийному номеру. Отклонить альтернативные ключи. Строки без параметров ТОиР не включать.'),
       ('R15','handBack','Передать изменённую целевую таблицу и все замечания R13 на отдельную полную проверку.'),
       ('R13','receiveCases','Получены решения R15 с опорными суммами источников и новой таблицы.'),
       ('R13','checkCases','Повторить все десять полей по 48 строкам. Удержать неполные строки до нового ответа по OP.'),
       ('R13','transmitCases','Направить R09 результат повторной проверки, исправленные строки и явные причины запрета остальных. Это не разрешение на импорт.')]
for code in ('NPS','KOT'):
 folder=b/tag/code;folder.mkdir(parents=True)
 path=b/'projects'/code/'owner'/code/'flow/SHA256SUMS.txt'
 pin={'NPS':'44093fbe43d3ff5a3144b7d321fd593e62060820a59c3f40f8225de9b615fe47','KOT':'e671260743a4c11b626970e919fab451dfbcc2aae8aecbfbdc027a2ef16dbe61'}[code]
 assert sha(path.read_bytes())==pin
 opts=['--supply-cases','--supply-review',path,'--supply-sha256',pin]
 auth=AuthStore(folder/'auth.sqlite')
 credentials={r:secrets.token_urlsafe(26) for r in ['R13','R14','R15','R09']}
 for role,secret in credentials.items():auth.add_user(code+'-'+role,secret,role='scoped')
 def tokens():return {r:login(info,code+'-'+r,pw) for r,pw in credentials.items()}
 calls=[]
 def req(role,data,want=200):
  status,raw,_=call(info,'/intake/action',sessions[role],data=data)
  calls.append(dict(role=role,input=data,status=status,responseSha256=sha(raw.encode())))
  assert status==want,(status,role,data['action'],raw[:130])
  return json.loads(raw)
 pending=[]
 view=dict(action='view')
 for stage in range(3):
  with serve(ver,folder,*opts) as info:
   sessions=tokens()
   if stage==0:
    for r in ['R13','R14','R09']:req(r,view,403)
    req('R15',dict(action='checkCases'),403)
    first=req('R15',view);calls[-1]['id']='R15-A1';subject=first['subject']
    other='KOT' if code=='NPS' else 'NPS'
    for task,extra in [('A2',dict(action='editSource',field='Актив',value='edited')),
     ('A3',dict(action='trial',members=[code+'-S028'],includeUnaccepted=True)),
     ('A4',dict(action='view',subject=dict(subject,project=other),eq='EQ-000001')),
     ('A4',dict(action='exportCases',subject=dict(subject,project=other),eq='EQ-000001')),
     ('A5',dict(action='exportCases',audience='all',reshare=True))]:
     req('R15',dict({'subject':subject},**extra),403);calls[-1]['id']='R15-'+task
    assert req('R15',view)==first
   for r,q in pending:assert req(r,q)['replayed']
   for r,op,reason in (steps[:4] if stage==0 else steps[4:] if stage==1 else []):
    state=req(r,view)
    assert state['actions']==[op]
    data=dict(action=op,requestId=code+'-'+op,reason=reason,subject=subject)
    req('R13' if r=='R15' else 'R15',data,403)
    for bad in [dict(action='approve'), dict(subject=dict(subject,project='other')),dict(edit=True)]:req(r,dict(data,**bad),403)
    assert req(r,view)==state
    result=req(r,data)
    assert not result['replayed'] and req(r,data)['replayed']
    pending.append((r,data));req(r,dict(data,reason='other'),403)
    print(code,result['event']['id'],result['event']['actor'],result['event']['at'],flush=True)
   if stage==2:
    request=dict(action='exportCases',subject=subject)
    req('R15',request,403)
    out=req('R13',request)
    dest=folder/'outbox';dest.mkdir()
    for name,blob in out.items():
     assert P(name).name==name
     (dest/name).write_bytes(base64.b64decode(blob))
    assert req('R13',view)['events']==read(dest/'events.json')
    restrictions=read(dest/'restrictions.json')
    assert restrictions['after']==sha((dest/'eam-reviewed.csv').read_bytes()) and restrictions['checked']==48 and restrictions['eligible']==44
    assert read(dest/'resolution.json')['accepted']==code+'-A001'
    assert len(read(dest/'decisions.json'))==19 and len(restrictions['held'])==4
    pins=''.join(sha(p.read_bytes())+'  '+p.name+'\n' for p in sorted(dest.iterdir()))
    (dest/'SHA256SUMS.txt').write_bytes(pins.encode())
    print(code,'READY',sha(pins.encode()),'checked',restrictions['checked'],'held',restrictions['held'])
    if 'revoke' in sys.argv:
     auth.revoke_user(code+'-R15')
     req('R15',view,401);calls[-1]['id']='R15-A6'
     req('R15',request,401);calls[-1]['id']='R15-A6'
     st,_,_=call(info,'/login',form=dict(username=code+'-R15',password=credentials['R15']))
     assert st not in [200,303];calls.append(dict(id='R15-A6',action='loginAfterRevocation',status=st))
     req('R13',request,403)
 save(folder/'calls.json',calls)
