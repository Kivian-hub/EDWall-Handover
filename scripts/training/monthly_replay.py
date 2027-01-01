"""Replay the supplied Audit release through named local Handover operations."""
from project_service import *
import base64,csv
from io import BytesIO,StringIO
from zipfile import ZipFile
ver,tag=sys.argv[1:3]
sys.path.insert(0,str(b/ver/'Server'))
from handover.auth import AuthStore
steps=[
 ('R13','receiveRegisters','Принять официальную выдачу Audit на независимый контроль с решениями, сведениями о проверках и ссылками на модель.'),
 ('R13','checkRegisters','Проверить все ответы, связи, исполнительные основания, закрытие критических замечаний и целостность двух ведомостей.'),
 ('R13','issueRegisters','Зарегистрировать отдельный реестр тегов и изделий в ограниченном информационном контуре. Не расширять число паспортов.'),
 ('R13','presentA','Предъявить текущий комплект A по семи реестрам, направить R14.'),
 ('R14','inspectA','Пересверить все строки A, связи, техническое решение TD01, источники и новую редакцию.'),
 ('R14','decideA','Принять проверенные семь реестров текущей подачи A по полученным основаниям.'),
 ('R13','presentB','Предъявить новую выдачу B отдельно от непредъявленной ноябрьской, с тремя проверенными исправлениями.'),
 ('R14','inspectB','Сверить все строки B и возвраты, паспортные данные, поля ТОиР, TD02 и техническое обоснование R06 для TD03.'),
 ('R14','decideB','Принять именно повторную выдачу B после проверки семи реестров и трёх исправлений. Ноябрьский черновик остаётся закрытым.'),
 ('R13','routeMonth','Подготовить именные статусы для Hub. Производственного пуска и автоматического переноса прав нет.')]
for code in (sys.argv[3:4] or ['KOT','NPS']):
 work=b/tag/code;work.mkdir(parents=True)
 source=P(sys.argv[4]).resolve() if len(sys.argv)>4 else b/'projects'/code/'monthly'/code/'released/monthly.json'
 pin=sys.argv[5] if len(sys.argv)>5 else {'KOT':'ca4e211a68f16c07d43fc95899b6ff8e6335bf6a7a6c7af8fd13def28bb7e238','NPS':'909900dc8bdac505afb74f28995a3e1b2ec62d034df5a0ffa5db2501340ec4dd'}[code]
 assert pin==sha(source.read_bytes())
 opts=['--supply-monthly','--supply-review',source,'--supply-sha256',pin]
 auth=AuthStore(work/'auth.sqlite')
 keys={r:secrets.token_urlsafe(26)for r in ['R13','R14','R15']}
 for r,pw in keys.items():auth.add_user(code+'-'+r,pw,role='scoped')
 sent=[];view=dict(action='view');calls=[]; out=work/'outbox';out.mkdir()
 def ask(role,data,expect=200):
  st,raw,_=call(info,'/intake/action',sessions[role],data=data)
  calls.append(dict(actor=code+'-'+role,request=data,expected=expect,http=st,response=sha(raw.encode())))
  assert st==expect,(role,data['action'],st,raw[:80])
  return json.loads(raw)
 def take(role,name,h):
  q=dict(action='download',subject=scope,name=name,sha256=h)
  ask(role,dict(q,sha256='1'*64),403)
  res=ask(role,q)
  raw=base64.b64decode(res['content']);assert sha(raw)==h==res['sha256']
  return raw
 for stage,(first,last)in enumerate([(0,4),(4,7),(7,10),(10,10)]):
  with serve(ver,work,*opts)as info:
   sessions={r:login(info,code+'-'+r,pw)for r,pw in keys.items()}
   ask('R15',view,403)
   if stage==0:
    ask('R14',view,403);scope=ask('R13',view)['subject']
    assert scope['project']==code
   for r,q in sent:assert ask(r,q)['replayed']
   for r,action,reason in steps[first:last]:
    state=ask(r,view);assert state['actions']==[action]
    req=dict(action=action,subject=scope,reason=reason,requestId=code+'-'+action)
    if action[-1] in 'AB':
     key=action[-1];party=state['parties'][key]
     req['archiveSha256']=party['archiveSha256']
     if action.startswith('decide'):req['outcome']='accepted'
     ask(r,dict(req,archiveSha256='2'*64),403)
     if r=='R14':
      assert not state['registry'] and ('B'in state['parties'])==(key=='B')
      ask(r,dict(action='download',subject=scope,name=code+'-DS-202611-02-B.zip',sha256=req['archiveSha256']),403)
      ask(r,dict(action='editRegister',subject=scope,package=party['package']),403)
      if action.startswith('inspect'):
       name=party['package']+'.zip'
       raw=take(r,name,req['archiveSha256']);(out/name).write_bytes(raw)
       with ZipFile(BytesIO(raw))as z:
        assert len(z.namelist())==7 and all(z.read(f)==(source.parent/key/f).read_bytes()for f in z.namelist())
    if action=='presentA':ask('R14',view,403)
    for bad in [dict(reshare=True),dict(action='start'),dict(subject=dict(scope,project='other'))]:
     ask(r,dict(req,**bad),403)
    ask('R13' if r=='R14' else 'R14',req,403)
    assert ask(r,view)==state
    result=ask(r,req)
    assert not result['replayed'] and ask(r,req)['replayed']
    sent.append((r,req))
    e=result['event'];print(code,action,e['id'],e['actor'],e['at'],flush=True)
   if stage==3:
    current=ask('R13',view);assert len(current['events'])==10 and not current['actions']
    customer=ask('R14',view);assert len(customer['events'])==6 and not customer['actions']
    for key in ('A','B','registry'):
     q=dict(action='report',subject=scope,area=key)
     rep=ask('R13',q)
     if key!='registry':
      result=ask('R14',q)
      assert result['events']==rep['events'] and result['result']['status']=='accepted'
      assert len(result['result']['changes'])==(3 if key=='B' else 0)
      save(out/('R14-'+key+'.json'),result)
     else:ask('R14',q,403)
     save(out/('R13-'+key+'.json'),rep)
    reg=current['registry']
    for name,k in [('registry.zip','zipSha256'),('register.csv','csvSha256')]:
     ask('R14',dict(action='download',subject=scope,name=name,sha256=reg[k]),403)
     raw=take('R13',name,reg[k]);(out/name).write_bytes(raw)
     if name.endswith('.zip'):
      with ZipFile(BytesIO(raw))as z:
       assert len(z.namelist())==2 and all(z.read(f)==(source.parent/'registry'/f).read_bytes()for f in z.namelist())
     else:
      records=list(csv.DictReader(StringIO(raw.decode('utf-8-sig')),delimiter=';'))
      assert len(records)==reg['counts']['Tags.csv'] and sum(bool(x['Equipment.Изделие'])for x in records)==reg['counts']['Equipment.csv']
    q=dict(action='exportHub',subject=scope)
    ask('R14',q,403);hub=ask('R13',q);payload=base64.b64decode(hub['content'])
    assert sha(payload)==hub['sha256']
    (out/'monthly.json').write_bytes(payload)
    save(out/'events.json',current['events'])
    checks=''.join(sha(p.read_bytes())+'  '+p.name+'\n'for p in sorted(out.iterdir()))
    (out/'SHA256SUMS.txt').write_bytes(checks.encode())
    print(code,'READY',sha(checks.encode()),reg['counts'],reg['reviewed'])
 save(work/'calls.json',calls)
