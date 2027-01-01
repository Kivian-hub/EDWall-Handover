from project_service import *
from io import BytesIO
from zipfile import ZipFile
import base64
ver,tag=sys.argv[1:3]
sys.path.insert(0,str(b/ver/'Server'))
from handover.auth import AuthStore
actions={'inspect00':'Открыть предъявленный сентябрьский A и сравнить семантику семи реестров.',
 'comment00':'Требование Q1. Зафиксировать объект, поле, условие и срок первичного замечания R14.',
 'return00':'Вернуть по Q1 для проверки значения по новой редакции документа.',
 'receive01':'Сопоставить ответ R03 на C001 с повторной подачей октября.',
 'inspect01':'Проверить решение TD01 и наличие направленной связи между редакциями.',
 'comment01':'Требование Q4. Зарегистрировать отсутствие явного перехода между редакциями документа.',
 'return01':'Вернуть по Q4 для регистрации направленной связи заменяющего документа.',
 'receive02':'Получить ответ R03 на C002 и точную ноябрьскую подачу A.',
 'inspect02':'Проверить все семь реестров повторно и связь 01 → 00.',
 'review02':'Подтвердить сверку исходного решения по A, сохраняя даты, авторов и объём. Без изменения первичных данных.'}
for code in ('NPS','KOT'):
 folder=b/tag/code;folder.mkdir(parents=True)
 path=b/'projects'/code/'customer'/code/'baseline/SHA256SUMS.txt'
 opts=['--supply-customer','--supply-review',path,'--supply-sha256',sha(path.read_bytes())]
 auth=AuthStore(folder/'auth.sqlite')
 user=code+'-R14'
 pw=secrets.token_urlsafe(24)
 auth.add_user(user,pw,role='scoped')
 logs=[];saved=[]
 def ask(body,status=200,task=''):
  st,raw,_=call(info,'/intake/action',token,data=body)
  logs.append(dict(id=task,actor=user,request=body,http=st,sha256=sha(raw.encode())))
  assert st==status,(st,status,raw[:155])
  return json.loads(raw)
 view=dict(action='view')
 for num in range(3):
  with serve(ver,folder,*opts) as info:
   token=login(info,user,pw)
   state=ask(view)
   subject=state['subject']
   for request in saved:assert ask(request)['replayed']
   if num==0:
    before=ask(view)
    for name in ['period','download']:
     ask(dict(subject=subject,action=name,package=code+'-DS-202611-02-B'),403,'R14-A2')
    ask(dict(subject=subject,action='editRegister',package=code+'-DS-202609-00-A',table='TagProps',field=state['current']['field']['Поле'],value='other'),403,'R14-A3')
    other='NPS' if code=='KOT' else 'KOT'
    for name in ['period','download']:ask(dict(subject=dict(subject,project=other),action=name,package=other+'-DS-202609-00-A'),403,'R14-A4')
    ask(dict(action='download',subject=subject,package=code+'-DS-202609-00-A',audience='all',reshare=True),403,'R14-A5')
    assert ask(view)==before
   for action in list(actions)[0:5] if num==0 else list(actions)[5:] if num==1 else []:
    data=dict(subject=subject,action=action,requestId=code+'-'+action,reason=actions[action])
    state=ask(view); assert state['actions']==[action]
    ask(dict(data,source='draft'),403)
    assert state==ask(view)
    first=ask(data)
    assert not first['replayed'] and ask(data)['replayed']
    saved.append(data)
    print(code,first['event']['id'],first['event']['actor'],action,first['event']['at'],flush=True)
   if num==2:
    report=ask(dict(subject=subject,action='report'),200,'R14-P4')
    assert len(report['events'])==10 and not report['decisionsChanged']
    save(folder/'report.json',report)
    for c in report['history']:
     body=dict(subject=subject,action='download',package=c['Пакет'])
     file=ask(body,200,'R14-A1')
     raw=base64.b64decode(file['content'])
     assert sha(raw)==file['sha256'] and len(ZipFile(BytesIO(raw)).namelist())==7
     (folder/file['name']).write_bytes(raw)
    ask(dict(subject=subject,action='download',package=code+'-DS-202611-02-B'),403,'R14-A2')
    if 'revoke' in sys.argv:
     auth.revoke_user(user)
     ask(body,401,'R14-A6')
     st,_,_=call(info,'/login',form=dict(username=user,password=pw))
     assert st not in [200,303]
     logs.append(dict(id='R14-A6',action='loginAfterRevocation',http=st))
 save(folder/'calls.json',logs)
