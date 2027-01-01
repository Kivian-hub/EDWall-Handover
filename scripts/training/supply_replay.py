"""Exercise only the named Handover HTTP operations. All exports come from Server."""
from project_service import *
from datetime import timedelta
from io import BytesIO, StringIO
from zipfile import ZipFile
import csv, base64

version, tag = sys.argv[1:3]
sys.path.insert(0,str(b/version/'Server'))
from handover.auth import AuthStore
steps = [
 ('R13','returnGaps','Получить изменённый состав тех же позиций. Сверить историю возвратов, решения Audit и исполнительные листы.'),
 ('R13','present','Предъявить только 48 информационных комплектов двух поставщиков с полномочиями на этот состав.'),
 ('R14','remark','В предъявлении нет решения владельца о выборе основного ключа для первого актива. Приложить основание замены A001-R.'),
 ('R13','respond','Приложить действующее решение R15 по замечанию. Сохранить старый код, полномочия владельца и исходные суммы.'),
 ('R14','accept','Заново проверить все 48 позиций и основание для выбора S001. Принять исправленное предъявление в этих границах.'),
 ('R13','issue','Сформировать адресную учебную копию принятого информационного состава без разрешения пуска.'),
 ('R14','receipt','Копия получена. Зарегистрировать техническую квитанцию.'),
 ('R14','decision','Сверены состав, хеш копии и ответы. Принять переданные сведения по 48 строкам.'),
 ('R15','flag','Установлено различие исходного ключа и принятой записи. До проверки решения удержать S001.'),
 ('R13','evidence','Передать ранее выданное основание владельца, которое сопоставлено с полным повтором по OP и решением заказчика.'),
 ('R15','reconcile','Сверить 48 записей по всем полям и проверить, что при выборе основного ключа старый не объединяется.'),
 ('R15','trial','Подготовить проверочный CSV на 48 записей для локального сравнения без записи в EAM.'),
 ('R13','routeHub','Подготовить адресные статусы для проверки в Hub. Доступ к первичным документам не передавать.')]
for code in (sys.argv[3:4] or ['NPS','KOT']):
 folder=b/tag/code
 folder.mkdir(parents=True)
 source=(P(sys.argv[4]).resolve() if len(sys.argv)>4 else b/'projects'/code/'supply'/code/'approved/pins.json')
 pin=sys.argv[5] if len(sys.argv)>5 else {'NPS':'e2ba4194dd3c2c3faf60f597464213719345e7292924d9419d0c49201b917b70','KOT':'25ba80c623a28eff93d19491fb2edeea246bbd5f18b6878723c86faa966ee3f1'}[code]
 assert sha(source.read_bytes())==pin
 opts=['--supply-audited','--supply-review',source,'--supply-sha256',pin]
 auth=AuthStore(folder/'auth.sqlite')
 accounts={r:secrets.token_urlsafe(27) for r in ('R13','R14','R15')}
 for role,pw in accounts.items(): auth.add_user(code+'-'+role,pw,role='scoped')
 private={};sent=[]; calls=[]; events={};view={'action':'view'}
 dest=folder/'outbox';dest.mkdir()
 def ask(r,q,expect=200,task=None):
  st,raw,_=call(info,'/intake/action',sessions[r],data=q)
  calls.append(dict(id=task,actor=code+'-'+r,request=q,expected=expect,http=st,responseSha256=sha(raw.encode())))
  assert st==expect,(r,q['action'],st,expect,raw[:80])
  return json.loads(raw)
 def download(r,name,h,save_as=None):
  request=dict(action='download',subject=scope,name=name,sha256=h)
  ask(r,dict(request,sha256='1'*64),403)
  item=ask(r,request)
  raw=base64.b64decode(item['content'])
  assert sha(raw)==h==item['sha256']
  if save_as is not None:(dest/save_as).write_bytes(raw)
  return raw
 for n,(first,last) in enumerate([(0,3),(3,7),(7,10),(10,13),(13,13),(13,13)]):
  with serve(version,folder,*opts) as info:
   sessions={r:login(info,code+'-'+r,p)for r,p in accounts.items()}
   if n==0:
    for role in ['R14','R15']:ask(role,view,403)
    v=ask('R13',view);scope=v['subject']
    assert scope['project']==code and len(v['items'])==48
    members=[m['rowId']for m in v['items']]
    assert members==[code+f'-S{i:03}' for i in range(1,49)]
    ask('R13',dict(action='signTechnicalCommissioning',subject=scope),403,'R13-A2')
   for r,q in sent:assert ask(r,q)['replayed']
   for r,step,reason in steps[first:last]:
    state=ask(r,view,task=r+'-P1')
    assert state['actions']==[step] and not state['startAuthorized'] and len(state['items'])==48
    req=dict(subject=scope,action=step,requestId=code+'-'+step,reason=reason)
    if step in ('present','issue','trial'):
     req['members']=members
     for wrong in [members[:-1],members[:-1]+members[:1]]:
      ask(r,dict(req,members=wrong),403,r+'-A3' if r=='R13' else None)
    if step in ('remark','accept'):
     prior=events['present' if step=='remark' else 'respond']['evidence']
     name='presented.json' if step=='remark' else 'resubmitted.json'
     data=json.loads(download(r,name,prior.get('after') or prior['artifactSha256'],name))
     assert len(data['items'])==48 and ('assetEvidence'in data)==(step=='accept')
     if step=='remark':
      req.update(field='asset',rowId=members[0],due=(datetime.now(timezone.utc)+timedelta(days=7)).date().isoformat())
      ask(r,dict(action='period',subject=scope,package=code+'-DS-202611-02-B'),403,'R14-A2')
      ask(r,dict(action='editRegister',subject=scope,field='asset',value='other'),403,'R14-A3')
      ask(r,dict(req,action='accept'),403)
     else:
      assert data['assetEvidence']['old']==code+'-A001-R' and data['assetEvidence']['asset']==code+'-A001'
      assert prior['before']!=prior['after']
      for kind,ref in data['items'][0]['docs'].items():
       assert download(r,'document.pdf',ref['sha256']).startswith(b'%PDF-')
    if step in ('receipt','decision'):
     e20=state['E20']
     req.update(recipientId=state['account'],packageSha256=e20['packageSha256'],archiveSha256=e20['files'][0]['sha256'])
     if step=='decision':req['outcome']='accepted'
     for field in ('recipientId','packageSha256','archiveSha256'):ask(r,dict(req,**{field:'2'*64}),403)
     if step=='receipt':
      raw=download(r,'copy.zip',req['archiveSha256'],'copy.zip')
      with ZipFile(BytesIO(raw))as z:
       manifest=json.loads(z.read('manifest.json'))
       assert all(sha(z.read(k))==v for k,v in manifest['files'].items())
       assert manifest['recipient']==code+'-R14' and not manifest['fullProject'] and not manifest['operationalTransfer']
       assert len([x for x in z.namelist()if x.endswith('.pdf')])==144
       (dest/'supply.json').write_bytes(z.read('supply.json'))
       assert len(read(dest/'supply.json'))==48 and b'202611-02-B' not in z.read('supply.json')
    if step=='flag':
     assert state['held']==[code+'-S001'] and state['ready']==47
     ask(r,dict(action='trial',subject=scope,members=members),403,'R15-A3')
     ask(r,dict(action='editSource',subject=scope,asset=code+'-A001-R'),403,'R15-A2')
    if step=='trial':assert state['ready']==48 and not state['held']
    ask('R14' if r!='R14' else 'R13',req,403)
    ask(r,dict(req,subject=dict(scope,project='other')),403,r+'-A4')
    ask(r,dict(req,audience='all',reshare=True),403,r+'-A5')
    assert state==ask(r,view)
    first_response=ask(r,req,task=r+'-P3')
    assert not first_response['replayed'] and ask(r,req)['replayed']
    sent.append((r,req))
    event=events[step]=first_response['event']
    print(code,r,step,event['id'],event['at'],flush=True)
    if step=='receipt':
     assert event['evidence']['E21']['outcome']=='receipt_only'
     ask('R15',view,403)
   if n==4:
    for r in accounts:
     report=ask(r,dict(action='report',subject=scope),task=r+'-P4')
     save(dest/(r+'.json'),report)
     analytics=dict(action='analytics',subject=scope)
     ask(r,dict(analytics,audience='all'),403,r+'-A5')
     ask(r,dict(analytics,subject=dict(scope,project='other')),403,r+'-A4')
     result=ask(r,analytics)
     assert len(result['views'])==(12 if r=='R15' else 15)
     assert all(v['id'].startswith(r+'-') and v['rows'] for v in result['views'])
     assert result==ask(r,analytics) and '202611-02-B' not in str(result)
     save(dest/(r+'-analytics.json'),result)
     private[r]={}
     item=report['items'][0]
     for v in result['views']:
      task=v['id']
      subset={'R13':{'subsystem':item['system']},'R15':{'asset':item['asset'],'classId':item['classId']},'R14':{'asOf':'2026-10-31'}}[r]
      columns=['tag','eq','asset','classId'] if task=='R15-C20-1' else []
      query=dict(id=task,filter=subset,columns=columns)
      opt=dict(action='buildView',subject=scope,query=query)
      content=ask(r,opt,task=task)
      assert content['actor']==code+'-'+r and content['query']==query
      if task=='R15-C20-1':assert len(content['view']['rows'])==1 and set(content['view']['rows'][0])==set(columns)
      if task=='R14-C19-1':assert len(content['sources'])==2 and '202611-02-A' not in str(content['sources'])
      if task=='R13-C18-1':assert len(content['sources'])==1 and content['sources'][0]['subsystem']==item['system']
      name=code+'-'+task+'-01'
      req=dict(opt,action='saveView',name=name,requestId=name)
      result0=ask(r,req,task=task)
      assert not result0['replayed'] and ask(r,req)['replayed']
      private[r][name]=(content,result0['event'])
      assert v['id']==content['view']['id']
      if task[4]=='C':
       ask(r,dict(req,query=dict(query,filter={'other':'EQ-000001'})),403)
       ask(r,dict(opt,subject=dict(scope,project='other')),403)
       ask(r,dict(req,reshare=True),403)
       ask('R13' if r!='R13' else 'R14',opt,403)
     assert len(report['items'])==48 and not report['restrictions']['commissioned']
     if r=='R13':
      assert report['events']==list(events.values())
      save(dest/'history.json',report['events']);save(dest/'restrictions.json',report['restrictions'])
    raw=download('R15','eam.csv',events['trial']['evidence']['csvSha256'],'eam.csv')
    eam=list(csv.DictReader(StringIO(raw.decode('utf-8-sig')),delimiter=';'))
    assert len(eam)==48 and eam[0]['Актив']==code+'-A001' and code+'-A001-R' not in str(eam)
    for r in ['R13','R14']:ask(r,dict(action='download',subject=scope,name='eam.csv',sha256=sha(raw)),403)
    hub=dest/'Hub';hub.mkdir()
    req=dict(action='exportHub',subject=scope)
    ask('R14',req,403);ask('R15',req,403)
    for name,blob in ask('R13',req).items():
     assert P(name).name==name
     (hub/name).write_bytes(base64.b64decode(blob))
    assert read(hub/'E21.json')['outcome']=='accepted' and read(hub/'E30.json')['status']=='accepted'
    for sub in [hub,dest]:
     checks=''.join(sha(p.read_bytes())+'  '+p.relative_to(sub).as_posix()+'\n' for p in sorted(sub.rglob('*')) if p.is_file())
     (sub/'SHA256SUMS.txt').write_bytes(checks.encode())
     print(code,sub.name,'READY',sha(checks.encode()),flush=True)
   if n==5:
    for r in accounts:
     listing=ask(r,dict(action='listViews',subject=scope))
     assert listing['names']==sorted(private[r])
     for name,(before,ev) in private[r].items():
      task=before['query']['id']
      query=dict(action='openView',subject=scope,name=name)
      data=ask(r,query,task=task)
      assert data==dict(content=before,event=ev)
      req=dict(query,action='exportView')
      file=ask(r,req,task=task)
      raw=base64.b64decode(file['content'])
      assert sha(raw)==file['sha256']==ev['result'] and json.loads(raw)==before
      out=folder/'private'/r
      out.mkdir(parents=True,exist_ok=True)
      (out/(task+'.json')).write_bytes(raw)
      save(out/(task+'.event.json'),ev)
      if task[4]=='C':
       for action in ['openView','exportView']:
        attempt=dict(query,action=action)
        ask('R13' if r!='R13' else 'R15',attempt,403)
        ask(r,dict(attempt,subject=dict(scope,project='other')),403,r+'-A4')
        ask(r,dict(attempt,share=True,audience='all'),403,r+'-A5')
     print(code,r,'private saved, restarted, verified',len(private[r]),flush=True)
 save(folder/'calls.json',calls)
