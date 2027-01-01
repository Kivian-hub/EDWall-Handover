from project_service import *
import shutil
from contextlib import closing
version,tag=sys.argv[1:3]
sys.path.insert(0,str(b/version/'Server'))
from handover.auth import AuthStore
def work(code):
 d=b/tag/code
 d.mkdir(parents=True)
 path=b/'projects'/code/'base'/code/'baseline/SHA256SUMS.txt'
 opts=['--supply-baseline','--supply-review',path,'--supply-sha256',sha(path.read_bytes())]
 store=AuthStore(d/'auth.sqlite')
 keys={r:secrets.token_urlsafe(25) for r in ('R13','R14','R15')}
 for role in keys:store.add_user(code+'-'+role,keys[role],role='scoped')
 log=[]
 def hit(role,data,expected=200):
  status,raw,_=call(info,'/intake/action',sessions[role],data=data)
  assert status==expected,(role,status,raw[:75])
  result=json.loads(raw)
  log.append(dict(role=role,request=data,http=status,result=result))
  return result
 def signin():return {role:login(info,code+'-'+role,key) for role,key in keys.items()}
 with serve(version,d,*opts) as info:
  sessions=signin()
  for role in ['R14','R15']:hit(role,dict(action='view'),403)
  base=hit('R13',dict(action='view')); old=base['subject']
  assert len(base['rows'])==48
  other='NPS' if code=='KOT' else 'KOT'
  def deny(role,act,permission,**params):
   hit(role,dict(subject=old,action=act,**params),403)
   log[-1]['id']=role+'-'+permission
  item=hit('R13',dict(subject=old,eq='EQ-000001',action='lookup'))
  log[-1]['id']='R13-A1';assert item['tagId']==code+'-T000001'
  deny('R13','signTechnicalCommissioning','A2',rowId=code+'-S001',technicalAcceptance=True)
  deny('R13','issue','A3',members=[x['rowId'] for x in base['rows'][:-1]],ready=True)
  for action in ('lookup','exportRequests'):
   hit('R13',dict(subject=dict(old,project=other),action=action,eq='EQ-000001'),403)
   log[-1]['id']='R13-A4'
  deny('R13','exportRequests','A5',audience='all',reshare=True)
  assert hit('R13',dict(action='view'))==base
  for role,action,reason in [('R13','inspect','Сверены все 48 строк передачи с активами, тремя срезами и перечнем недостающего за ноябрь.'),
    ('R13','refer','Вернуть EPC для устранения пробелов. Нужны обновлённые паспорта и инструкции, осмотры и подтверждения, проверка полей и передача через Audit. До повторной проверки выдача запрещена.'),
    ('R15','inspectKey','Сверено расхождение S001 между основным реестром активов и целевой строкой.'),
    ('R15','referKey','Вернуть владельцу источника расхождение A001-R и A001. Сохранить отказ, требуется новое именное решение и исправленный EAM с повторной сверкой. Не объединять автоматически.')]:
   v=hit(role,dict(action='view'))
   assert v['actions']==[action] and not v['issueAllowed']
   req=dict(action=action,subject=v['subject'],requestId=code+'-'+action,reason=reason)
   for change in [dict(subject=dict(v['subject'],project='other')),dict(action='issue'),dict(action='approve'),dict(action='replaceSource')]:
    hit(role,dict(req,**change),403)
   result=hit(role,req);assert not result['replayed']
   assert hit(role,req)['replayed']
   event=result['event']
   dest=d/(action+'.json')
   save(dest,event)
   print(code,action,event['id'],event['at'],len(event['rows']),sha(dest.read_bytes()),flush=True)
 with serve(version,d,*opts) as info:
  sessions=signin()
  for role in ['R13','R15']:
   v=hit(role,dict(action='view'));assert len(v['events'])==2
   for e in v['events']:assert hit(role,e['request'])['replayed']
  hit('R14',dict(action='view'),403)
  product=hit('R13',dict(action='exportRequests',subject=v['subject']))
  save(d/'report.json',product)
  assert [(x['ready'],x['eligible']) for x in product['periods']]==[(13,8),(24,14),(30,16)]
  assert len(product['events']['refer']['rows'])==32
  expected={v['rowId']:v['eam'] for v in product['periods'][-1]['missing']}
  for step in ['inspect','refer']:
   event=product['events'][step]
   assert {v['rowId']:v['eam'] for v in event['rows']}==expected
   assert event['id'].endswith('-v2')
  for position in ['028','032','041','045']:
   assert expected[code+'-S'+position]==['Период ТО']+(['Критичность'] if position in ('028','041') else [])
  if 'revoke' in sys.argv:
   store.revoke_user(code+'-R13')
   for action in ('view','exportRequests'):
    hit('R13',dict(action=action,subject=old),401);log[-1]['id']='R13-A6'
   st,_,_=call(info,'/login',form=dict(username=code+'-R13',password=keys['R13']))
   assert st not in [200,303];log.append(dict(id='R13-A6',action='loginAfterRevocation',http=st))
 save(d/'calls.json',log)
 out=d/'outbox';out.mkdir()
 for name in ['inspect','refer','inspectKey','referKey','report']:shutil.copyfile(d/(name+'.json'),out/(name+'.json'))
 pins=''.join(sha(f.read_bytes())+'  '+f.name+'\n' for f in sorted(out.glob('*.json')))
 (out/'SHA256SUMS.txt').write_bytes(pins.encode())
 print(code,'READY',sha(pins.encode()))
for c in ['NPS','KOT']:work(c)
