function setupAuditPreflight(onExpired) {
  const preflight = document.getElementById('audit-preflight');
  if (!preflight) return;
  const result = document.getElementById('audit-preflight-result');
  const ru = () => document.documentElement.lang === 'ru';
  const inputs=Array.from(preflight.querySelectorAll('input'));
  const run=document.getElementById('audit-preflight-run');
  const [combined,decisions,supply]=inputs;
  const tr=(a,b)=>ru()?b:a;
  const diagnostics = new Map([
    ['Expected 48 decisions and 48 supply lines','В пакете должно быть 48 решений и 48 строк поставки.'],
    ['Unexpected Audit edition or scope','Проверьте редакцию и назначение пакета.'],
    ['Supply checksums do not match','Контрольные суммы поставки различаются.'],
    ['Decision and supply line identifiers do not match','Номера строк поставки и решений различаются.'],
    ['Decision evidence does not match the supply line','Данные решения расходятся со строкой поставки.'],
    ['Missing, invalid or duplicate supply line','В поставке есть повтор или ошибка в номере строки.'],
    ['Audit package is not readable','Не удалось прочитать пакет Audit.'],
    ['Check the original supply, issue history, documents and links','Проверьте исходную поставку, историю выдачи, документы и связи.']
  ]);
  function explain(message) {
    if(typeof message!=='string')return tr('Check the package and decisions.','Проверьте состав и решения пакета Audit.');
    if(message.startsWith('Unaccepted Audit row')){
      const row=/^Unaccepted Audit row ([A-Z0-9-]+) /.exec(message);
      return row ? tr('No acceptance decision for line ','Нет решения о принятии для строки ')+row[1]+'.'
        : tr('The package contains an unaccepted line.','В пакете есть непринятая строка.');
    }
    if(message.startsWith('Incomplete or excluded'))return tr('The delivery is incomplete or has excluded lines.','Выгрузка неполная или содержит исключённые строки.');
    if(!ru())return message;
    if(message.startsWith('Audit package project'))return 'Выбран пакет другого объекта.';
    return diagnostics.get(message)||'Проверьте состав и решения пакета Audit.';
  }
  for(const input of inputs)input.onchange=()=>{
    result.textContent='';
    if(input===combined){decisions.value='';supply.value='';}else combined.value='';
  };
  run.onclick = async () => {
    run.disabled=true;
    inputs.forEach(input=>input.disabled=true);
    result.classList.remove('audit-error');
    result.textContent=tr('Checking…','Идёт проверка…');
    try {
      const files=combined.files.length?[combined.files[0]]:[decisions.files[0],supply.files[0]];
      if(files.some(f=>!f)||files.reduce((n,f)=>n+f.size,0)>2*1024*1024)throw Error('files');
      const raw=await Promise.all(files.map(f=>f.text()));
      // Preserve duplicate keys for rejection by the same strict decoder as intake.
      const payload=raw.length===1?raw[0]:'{"decisions":'+raw[0]+',"supply":'+raw[1]+'}';
      const response = await fetch('/intake/audit-check', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: payload
      });
      if(response.status===401){onExpired();return;}
      const body = await response.json();
      if (!response.ok) throw Error('unavailable');
      result.textContent = (body.ok ? tr('Verified lines','Проверено строк')+' · '+body.accepted+' / '+body.rows
        : explain(body.diagnostic)) + tr(' Nothing was imported.',' Записи не импортированы.');
      result.classList.toggle('audit-error', !body.ok);
    } catch {
      result.textContent = tr('Check access and JSON files (2 MiB maximum).','Проверьте доступ и файлы JSON (всего до 2 МиБ).');
      result.classList.add('audit-error');
    } finally {
      run.disabled=false;
      inputs.forEach(input=>input.disabled=false);
    }
  };
}

// Keep identifiers and typed values intact in the signed reports. These
// captions apply only to the rendered report, grouping and column controls.
function supplyReportTerms(tr) {
  const fields={
    E20:['Equipment submission','Передача оборудования'],E21:['Customer response','Ответ заказчика'],
    E30:['Trial data exchange','Пробный обмен'],ID:['ID','Номер'],id:['ID','Номер'],absent:['Absent','Отсутствует'],
    accepted:['Accepted','Принято'],acceptedBy:['Accepted by','Принял'],action:['Action','Действие'],
    actor:['Employee','Сотрудник'],actorId:['Account','Учётная запись'],after:['After','После'],age:['Age, days','Возраст, дней'],
    asBuilt:['As-built document','Исполнительный документ'],asset:['Asset','Актив'],assetFields:['Asset fields','Поля актива'],
    at:['Time','Время'],audit:['Standards review','Нормоконтроль'],automaticMerge:['Automatic merge','Автоматическое объединение'],
    base:['Base','Основа'],baselineId:['Baseline','Исходный комплект'],baselineRevision:['Baseline revision','Исходная редакция'],
    basis:['Basis','Основание'],before:['Before','До'],blocking:['Blocking','Блокирует выдачу'],businessDecision:['Decision','Решение'],
    caseId:['Case number','Номер обращения'],changedDesign:['Design changes','Изменения проекта'],classId:['Class ID','Код класса'],
    comment:['Comment','Замечание'],comments:['Comments','Замечания'],commissioningAuthorized:['Commissioning authorized','Пуск разрешён'],
    condition:['Condition','Условие'],confirmationXYZ:['Verified coordinates','Подтверждённые координаты'],
    confirmed:['Confirmed','Подтверждено'],confirmedAt:['Confirmation date','Дата подтверждения'],confirmedBy:['Confirmed by','Подтвердил'],
    contract:['Contract','Договор'],corrected:['Corrected','Исправлено'],corrections:['Corrections','Исправления'],count:['Count','Количество'],
    critical:['Critical','Критично'],criticality:['Criticality','Критичность'],date:['Date','Дата'],decision:['Decision','Решение'],
    discipline:['Discipline','Раздел'],docs:['Documents','Документы'],due:['Due date','Срок'],eam:['Asset management','Управление активами'],
    edition:['Edition','Редакция'],element:['Element','Элемент'],eligible:['Eligible','Допущено'],eq:['Equipment','Оборудование'],
    eventId:['Event number','Номер события'],evidence:['Evidence','Подтверждение'],exceptions:['Exceptions','Исключения'],
    excluded:['Excluded','Исключено'],externalTransmission:['External transfer','Внешняя передача'],field:['Field','Поле'],files:['Files','Файлы'],
    fullProject:['Entire project','Весь проект'],globalId:['IFC global ID','Идентификатор IFC'],imported:['Imported','Импортировано'],
    informationReady:['Data ready','Данные готовы'],input:['Input','Входные данные'],inspection:['Inspection','Осмотр'],
    inspectionDate:['Inspection date','Дата осмотра'],issued:['Issued','Выдано'],items:['Items','Позиции'],kind:['Type','Вид'],
    late:['Overdue','Просрочено'],members:['Members','Состав'],missing:['Missing','Не хватает'],mode:['Mode','Режим'],
    model:['Model','Модель'],name:['Name','Название'],notes:['Notes','Примечания'],old:['Original','Исходное значение'],
    open:['Open','Открыто'],operating:['Operating instructions','Инструкция по эксплуатации'],
    operationalAcceptance:['Accepted for operation','Приёмка в эксплуатацию'],order:['Order','Заказ'],outcome:['Outcome','Итог'],
    owner:['Owner','Владелец'],page:['Page','Лист'],passport:['Passport','Паспорт'],period:['Period','Период'],plan:['Plan','План'],
    previous:['Previous','Предыдущее значение'],project:['Project','Проект'],purpose:['Purpose','Назначение'],ready:['Ready','Готово'],
    reason:['Reason','Основание'],reasons:['Reasons','Причины'],received:['Received','Получено'],rechecked:['Rechecked','Проверено повторно'],
    recipient:['Recipient','Получатель'],recipientId:['Recipient account','Учётная запись получателя'],recordedAt:['Recorded at','Дата записи'],
    relations:['Relations','Связи'],releaseId:['Release number','Номер выпуска'],releaseRevision:['Release revision','Редакция выпуска'],
    remarksClosed:['Closed findings','Закрытые замечания'],request:['Request','Запрос'],requestId:['Request number','Номер запроса'],
    requests:['Requests','Запросы'],requiredDocuments:['Required documents','Обязательные документы'],resolution:['Resolution','Решение'],
    response:['Response','Ответ'],responseTo:['In response to','В ответ на'],revision:['Revision','Редакция'],revisions:['Revisions','Редакции'],
    role:['Role','Роль'],rowId:['Line number','Номер строки'],rows:['Records','Записи'],scope:['Scope','Область'],
    serial:['Serial number','Заводской номер'],sha256:['SHA-256 checksum','Контрольная сумма SHA-256'],site:['Site','Площадка'],
    source:['Source','Источник'],sourceDifference:['Source discrepancy','Расхождение с источником'],status:['Status','Статус'],
    subject:['Subject','Предмет'],subjectId:['Subject ID','Номер предмета проверки'],subsystem:['Subsystem','Подсистема'],
    supplier:['Supplier','Поставщик'],syntheticInspection:['Training inspection','Учебная проверка'],system:['System','Система'],
    systems:['Systems','Системы'],tag:['Tag','Тег'],tagId:['Tag ID','Идентификатор тега'],target:['Target','Назначение'],
    technical:['Technical review','Техническая проверка'],technicalApproval:['Technical approval','Техническое согласование'],
    time:['Time','Время'],to:['To','Кому'],training:['Training','Учебные данные'],transferId:['Transfer number','Номер передачи'],
    unresolved:['Unresolved','Не устранено'],verifiedIssues:['Verified findings','Проверенные замечания'],
    acceptance:['Acceptance','Приёмка'],archive:['Archive','Архив'],artifact:['File','Файл'],csv:['CSV','CSV'],
    package:['Package','Пакет'],supply:['Supply','Поставка']
  };
  function caption(key) {
    if(Object.hasOwn(fields,key))return tr(...fields[key]);
    if(key.endsWith('Sha256'))return caption(key.slice(0,-6))+' · SHA-256';
    return key;
  }
  const registers={
    Tags:['Tags','Теги'],Equipment:['Equipment','Изделия'],
    TagProps:['Tag properties','Свойства тегов'],EqProps:['Equipment properties','Свойства изделий'],
    DocTag:['Documents and tags','Связи документов с тегами'],
    DocDoc:['Document links','Связи между документами'],TagTag:['Tag links','Связи между тегами']
  };
  const values={
    'R11-A':['Design contractor A','Проектный подрядчик A'],'R11-B':['Design contractor B','Проектный подрядчик B'],
    R03:['Information management specialist','Эксперт по управлению данными'],R05:['Information manager','Менеджер по управлению данными'],
    R06:['Lead engineer','Ведущий инженер'],R13:['Handover coordinator','Координатор передачи'],
    R14:['Customer representative','Представитель заказчика'],R15:['Asset owner','Владелец активов'],
    returned:['Returned','Возвращено'],verified:['Verified','Проверено'],resubmitted:['Resubmitted','Предъявлено повторно'],
    received:fields.received,accepted:fields.accepted,rejected:['Rejected','Отклонено'],
    receipt_only:['Receipt only','Только получение'],offline:['Offline','Автономно'],present:['Submitted','Предъявлено'],
    trial:['Trial export','Пробная выгрузка'],reconcile:['Compared','Сверено'],accept:['Accepted','Принято'],
    remark:['Finding issued','Выдано замечание'],respond:['Replied','Дан ответ'],issue:['Issued','Выдано'],receipt:['Received','Получено'],
    DocTag:['Document and tag','Документ и тег'],Equipment:fields.eq,PS:fields.passport,OP:fields.operating,EX:fields.asBuilt,
    'installation-unconfirmed':['Installation not confirmed','Монтаж не подтверждён']
  };
  function value(key,x){
    if((key==='Реестр'||key==='registry')&&Object.hasOwn(registers,x))return tr(...registers[x]);
    if(['Автор','Кому','Исполнитель'].includes(key)&&/^R(?:03|05|06|11-[AB]|1[345])$/.test(x))return tr(...values[x]);
    if(x==null)return tr('Not specified','Не указано');
    if(typeof x==='boolean')return x?tr('Yes','Да'):tr('No','Нет');
    if(['role','action','purpose','field','mode','kind','status','outcome','reasons'].includes(key)&&typeof x==='string')
      return Object.hasOwn(values,x)?tr(...values[x]):caption(x);
    return x;
  }
  function chartLabel(id,label){
    if(/^R15-D20-[123]$/.test(id))return caption(label);
    if(id==='R13-D18-2')return label.replace(/ (plan|received)$/,(_,key)=>' · '+caption(key));
    return label;
  }
  return {caption,value,chartLabel};
}

function renderSupplyReports(root,state,widgets) {
  const {role,subject}=state;
  const {$,tr,el,button,fold,post,fail,download,saveResponse,downloadBlob,docNames}=widgets;
  const {caption,value,chartLabel}=supplyReportTerms(tr);
  function describe(parent,record){
    for(const [key,data] of Object.entries(record)){
      const title=caption(key);
      if(data===null||typeof data!=='object')el(parent,'p',title+' · '+value(key,data));
      else if(Array.isArray(data)&&data.every(x=>x==null||typeof x!=='object'))
        el(parent,'p',title+' · '+(data.map(x=>value(key,x)).join(', ')||'—'));
      else{
        const section=fold(parent,title+' · '+Object.keys(data).length);
        section.ontoggle=()=>{
          if(!section.open||section.dataset.ready)return;
          section.dataset.ready='true';
          if(Array.isArray(data))data.forEach((x,i)=>describe(section,{[i+1]:x}));
          else describe(section,data);
        };
      }
    }
  }
  const desk=fold(root,tr('Reports and charts','Отчёты и графики'));
  desk.id='analytics';
  desk.ontoggle=async()=>{
    if(!desk.open||desk.dataset.ready)return;
    desk.dataset.ready='true';
    try{
      const result=await post({subject,action:'analytics'});
      button(desk,tr('Save my reports','Сохранить мои отчёты'),()=>downloadBlob(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}),state.account+'-reports.json'));
      const filters=el(desk,'div');filters.className='tools';
      const opt={};
      for(const [id,label,values] of (role==='R14'?[['asOf',tr('As of','Срез на'),state.history.Calendar.map(c=>c['Срез на'])]]:
        [['subsystem',tr('Subsystem','Подсистема'),state.items.map(x=>x.system)],
        ...(role==='R15'?[['classId',tr('Class','Класс'),state.items.map(x=>x.classId)],['asset',tr('Asset','Актив'),state.items.map(x=>x.asset)]]:[])])){
        const menu=el(el(filters,'label',label),'select');menu.id='filter-'+id;opt[id]=menu;
        el(menu,'option',tr('All','Все')).value='';
        for(const val of new Set(values))el(menu,'option',val).value=val;
      }
      const names=el(el(filters,'label',tr('Private copy','Личная копия')),'select');
      names.id='private-view';
      const update=async()=>{names.replaceChildren();
        for(const name of (await post({action:'listViews',subject})).names)el(names,'option',name).value=name;};
      await update();
      const display=el(desk,'div');display.id='report-preview';
      names.onchange=()=>display.replaceChildren();
      for(const menu of Object.values(opt))menu.onchange=()=>display.replaceChildren();
      function records(parent,v){
        const units={days:tr('days','дней'),packages:tr('packages','пакетов'),assets:tr('assets','активов'),sets:tr('sets','комплектов'),comments:tr('comments','замечаний'),documents:tr('documents','документов')};
        for(const [key,menu] of Object.entries(opt))menu.value=v.query.filter[key]||'';
        el(parent,'h3',tr(v.view.title.en,v.view.title.ru));
        el(parent,'p',[v.actor,units[v.unit],...Object.values(v.query.filter),v.query.group&&caption(v.query.group),...v.query.columns.map(caption)].filter(Boolean).join(' · '));
        function sourceRows(node,indices){
          for(const index of indices){
            const source=v.sources[index];
            const details=fold(node,[index+1,source.rowId||source.period||source.date||source.subsystem||source.ID||tr(v.view.title.en,v.view.title.ru)].join(' · '));
            describe(details,source);
          }
        }
        for(const group of v.groups||[]){
          const node=fold(parent,value(v.query.group,group.value)+' · '+group.indices.length);
          node.classList.add('report-group');sourceRows(node,group.indices);
        }
        if(v.view.chart.length)el(parent,'p',tr('Period or group · value / reference','Срез или группа · значение / база сравнения')+' · '+units[v.unit]);
        for(const [i,x] of v.view.chart.entries()){
          const label=chartLabel(v.view.id,x.label)+' · '+x.value+' / '+x.total;
          const point=v.points?fold(parent,label):el(parent,'p',label);
          point.classList.add('report-point');
          const bar=el(v.points?point.querySelector('summary'):point,'meter');
          bar.setAttribute('aria-label',label);bar.max=Math.max(1,x.total);bar.value=x.value;
          if(v.points)sourceRows(point,v.points[i]);
        }
        for(const [j,rec] of v.view.rows.entries()){
          const line=fold(parent,[j+1,...Object.entries(rec).map(([k,v])=>value(k,v)).filter(t=>typeof t==='string').slice(0,3)].join(' · '));
          line.classList.add('report-record');
          describe(line,rec);
          const source=v.sources[j];
          if(v.query.columns.length)sourceRows(line,[j]);
          if(source.docs)for(const [kind,ref] of Object.entries(source.docs))download(line,docNames[kind],'document.pdf',ref.sha256,source.rowId+'-'+kind+'.pdf');
        }
      }
      button(filters,tr('Open saved','Открыть сохранённое'),async()=>{
        if(names.value)try{display.replaceChildren();records(display,(await post({action:'openView',subject,name:names.value})).content);}catch{fail();}
      });
      button(filters,tr('Export saved','Выгрузить сохранённое'),async()=>{
        if(names.value)try{saveResponse(await post({action:'exportView',subject,name:names.value}));}catch{fail();}
      });
      button(filters,tr('Save private link','Сохранить личную ссылку'),async()=>{
        if(names.value)try{saveResponse(await post({action:'makeLink',subject,name:names.value}));}catch{fail();}
      });
      const incoming=el(el(filters,'label',tr('Private link','Личная ссылка')),'input');
      incoming.type='file';incoming.accept='.json';incoming.id='report-link';
      incoming.onchange=()=>{display.replaceChildren();$('notice').textContent='';};
      async function follow(action){
        display.replaceChildren();
        try{
          const file=incoming.files[0];if(!file||file.size>8192)throw Error();
          const reference=JSON.parse(await file.text());
          const value=await post({action,reference,subject});
          if(action==='downloadLink')saveResponse(value);
          else{
            names.value=reference.name;
            records(display,value.content);
          }
          $('notice').textContent=tr('Current link verified','Действующая ссылка проверена');
        }catch{
          if(state)$('notice').textContent=tr('Link unavailable for this session','Ссылка недоступна в этом сеансе');
        }
      }
      button(filters,tr('Open link','Открыть ссылку'),()=>follow('followLink'));
      button(filters,tr('Export by link','Выгрузить по ссылке'),()=>follow('downloadLink'));
      for(const item of result.views){
        const card=fold(desk,tr(item.title.en,item.title.ru)+' ('+item.rows.length+')');
        for(const p of item.chart){
          const label=chartLabel(item.id,p.label);
          const row=el(card,'p',label+' · '+p.value+' / '+p.total+' ');
          const bar=el(row,'meter');bar.max=p.total;bar.value=p.value;bar.setAttribute('aria-label',label);
        }
        card.ontoggle=()=>{
          if(!card.open||card.dataset.ready)return;
          card.dataset.ready='true';
          const controls=el(card,'div');controls.className='tools';
          const input=el(el(controls,'label',tr('Save as','Сохранить как')),'input');
          input.value=tr(item.title.en,item.title.ru);input.maxLength=100;
          const group=el(el(controls,'label',tr('Group by','Группировка')),'select');
          group.className='group-by';el(group,'option',tr('None','Без группировки')).value='';
          const columns=el(el(controls,'label',tr('Columns','Столбцы')),'select');columns.multiple=true;
          for(const key of new Set(item.rows.flatMap(Object.keys)))el(columns,'option',caption(key)).value=key;
          for(const key of Array.from(columns.options,o=>o.value)){
            if(item.rows.every(r=>r[key]==null||typeof r[key]!=='object'))el(group,'option',caption(key)).value=key;
          }
          const query=()=>({id:item.id,group:group.value,filter:Object.fromEntries(Object.entries(opt).filter(([k,m])=>m.value).map(([k,m])=>[k,m.value])),columns:[...columns.selectedOptions].map(v=>v.value)});
          button(controls,tr('Apply','Применить'),async()=>{
            try{display.replaceChildren();records(display,await post({action:'buildView',subject,query:query()}));display.scrollIntoView();}
            catch{$('notice').textContent=tr('Check your selection','Проверьте отбор');$('notice').focus();}
          });
          button(controls,tr('Save private copy','Сохранить личную копию'),async()=>{
            try{const name=input.value.trim();await post({action:'saveView',name,subject,requestId:crypto.randomUUID(),query:query()});
              await update();names.value=name;$('notice').textContent=tr('Saved','Сохранено')+' · '+name;$('notice').focus();}
            catch{$('notice').textContent=tr('Check the filter and choose an unused name','Проверьте отбор и выберите новое имя');$('notice').focus();}
          });
          for(const rec of item.rows){
            const detail=fold(card,rec.rowId||rec.subsystem||rec.period||rec.date||rec.id||rec['ID']||rec['Пакет']||rec.comment?.ID||tr(item.title.en,item.title.ru));
            describe(detail,rec);
          }
        };
      }
    }catch{fail();}
  };
}

function renderSupplyRegister(state,widgets) {
  const {$,tr,el,button,fold,post,fail,download,saveResponse,docNames,history,actionForm}=widgets;
  const {role,items,systems,subject}=state;
  $('role').textContent=[state.account,tr('Edition','Редакция')+' '+subject.edition].join(' · ');
  $('summary').textContent=[items.length+' '+tr('items','изделий'),systems.length+' '+tr('subsystems','подсистемы'),
    role==='R15'?tr('Eligible','Для сверки')+' '+state.ready:tr('Confirmed as-built','Подтверждены исполнительные листы')+' '+items.length].join('   ·   ');
  actionForm();
  const root=$('body'); root.replaceChildren();
  const bar=el(root,'div');bar.className='tools';
  if(role==='R13'&&state.events.some(e=>e.action==='routeHub')){
    button(bar,tr('Save Hub files','Сохранить файлы Hub'),async()=>{
      try{for(const [name,content] of Object.entries(await post({action:'exportHub',subject})))saveResponse({name,content});}
      catch{fail();}
    });
  }
  if(state.registry){
    const r=state.registry;
    download(bar,tr('Audit register','Ведомость Audit')+' · '+r.tags+' / '+r.equipment,'register.csv',r.csvSha256);
    download(bar,tr('Audit tables','Таблицы Audit'),'registry.zip',r.sha256);
  }
  for(const ev of state.events){
    if(ev.action==='present')download(bar,tr('Initial presentation','Первое предъявление'),'presented.json',ev.evidence.artifactSha256);
    if(ev.action==='respond')download(bar,tr('Resubmission','Повторное предъявление'),'resubmitted.json',ev.evidence.after);
  }
  if(state.assetEvidence)el(root,'p',[state.assetEvidence.rowId,state.assetEvidence.old+' → '+state.assetEvidence.asset,state.assetEvidence.actor,state.assetEvidence.basis].join(' · '));
  if(state.E20)download(bar,tr('Download addressed copy','Скачать адресную копию'),'copy.zip',state.E20.files[0].sha256);
  const trial=state.events.find(x=>x.action==='trial');
  if(role==='R15'&&trial)download(bar,tr('Trial EAM export','Пробная выгрузка ТОиР'),'eam.csv',trial.evidence.csvSha256);
  if(state.hasAnalytics)renderSupplyReports(root,state,widgets);
  history(root);
  el(root,'h2',tr('Equipment register','Реестр оборудования'));
  const tools=el(root,'div');tools.className='tools';
  const q=el(el(tools,'label',tr('Tag, ID, model or serial','Тег, ID, модель или заводской номер')),'input');
  q.type='search';q.id='search';
  const select=el(el(tools,'label',tr('Subsystem','Подсистема')),'select');
  el(select,'option',tr('All','Все')).value='';
  for(const s of systems)el(select,'option',s.system+' ('+s.ready+')').value=s.system;
  const found=el(root,'p'); found.setAttribute('role','status');
  const rows=el(root,'div');rows.id='rows';
  const key=subject.scopeSha256+role;
  const prior=JSON.parse(sessionStorage.getItem(key)||'{}');
  q.value=prior.q||''; select.value=prior.s||'';
  function filter() {
    const term=q.value.trim().toLowerCase();rows.replaceChildren();
    sessionStorage.setItem(key,JSON.stringify({q:q.value,s:select.value}));
    for(const r of items){
      if(select.value&&select.value!==r.system)continue;
      if(!Object.values(r).some(x=>typeof x==='string'&&x.toLowerCase().includes(term)))continue;
      const d=fold(rows,[r.rowId,r.tag,r.eq,r.supplier,r.system].join(' · '));
      el(d,'p',[r.tagId,r.serial,r.model,r.classId,r.order,r.contract].join(' · '));
      el(d,'p',[r.asset,r.criticality,r.owner,r.period+' '+tr('months','мес.')].join(' · '));
      el(d,'p','IFC · '+r.globalId+' · '+tr('As-built verified','Исполнительный лист сверён'));
      el(d,'p',['Audit',r.audit.decision,r.audit.actor,r.audit.at].join(' · '));
      for(const [k,doc] of Object.entries(r.docs)){
        download(d,docNames[k]+' · '+tr('page','лист')+' '+doc.page,'document.pdf',doc.sha256,r.rowId+'-'+k+'.pdf');
      }
    }
    found.textContent=rows.childElementCount+' / '+items.length;
  }
  q.oninput=select.onchange=filter; filter();$('review').hidden=false;
}

(() => {
  const $ = id => document.getElementById(id);
  const tr = (a,b) => document.documentElement.lang === 'ru' ? b : a;
  // Keep source columns, identifiers and exchange values intact in downloaded records.
  const terms = supplyReportTerms(tr);
  const registerName = key => terms.value('registry',key);
  const historyLine = record => Object.entries(record)
    .filter(([,v])=>v!==undefined && v!==null && v!=='')
    .map(([k,v])=>terms.value(k,v)).join(' · ');
  const gapLabels = new Map([
    ['installation-unconfirmed',['Installation not confirmed','Монтаж не подтверждён']],
    ['missing-row',['No matching asset record','Нет записи об активе']],
    ['unknown-field',['Unrecognized asset field','Неизвестное поле актива']],
    ['PS',['Equipment passport','Паспорт изделия']],
    ['OP',['Operating instructions','Инструкция по эксплуатации']],
    ['EX',['As-built sheet','Исполнительный лист']],
    ['Факт подтвержден',['Installation confirmation','Подтверждение монтажа']],
    ['Исп. лист',['As-built sheet number','Номер исполнительного листа']],
    ['Лист OP',['Operating instructions sheet','Лист инструкции по эксплуатации']],
    ['Страница OP',['Operating instructions page','Страница инструкции по эксплуатации']],
    ['Паспорт принят',['Passport acceptance','Приёмка паспорта']],
    ['ТО, мес.',['Service interval in months','Интервал обслуживания в месяцах']],
    ['Период ТО',['Maintenance interval','Период обслуживания']],
    ['Подсистема',['Subsystem','Подсистема']],['Класс изделия',['Equipment class','Класс изделия']],
    ['Актив',['Asset','Актив']],['Критичность',['Criticality','Критичность']],
    ['Владелец',['Owner','Владелец']],['Модель',['Model','Модель']],
    ['Заводской номер',['Serial number','Заводской номер']]
  ]);
  const gapLabel = code => gapLabels.has(code) ? tr(...gapLabels.get(code)) : code;
  const labels = {
    consent: tr('Approve assignments','Согласовать назначения'),
    enable: tr('Apply assignments','Применить назначения'),
    presentA:tr('Present A','Предъявить A'),presentB:tr('Present B','Предъявить B'),
    inspectA:tr('Recheck A','Перепроверить A'),inspectB:tr('Recheck B','Перепроверить B'),
    decideA:tr('Decide on A','Решение по A'),decideB:tr('Decide on B','Решение по B'),
    routeMonth:tr('Prepare December status for Hub','Подготовить декабрьские статусы для Hub'),
    receiveRegisters:tr('Receive Audit tables','Получить ведомости Audit'),
    checkRegisters:tr('Check all tags and equipment','Сверить все теги и изделия'),
    issueRegisters:tr('Create standalone register','Подготовить отдельную ведомость'),
    routeHub:tr('Prepare status files for Hub','Подготовить статусы для Hub'),
    receiveOP:tr('Receive six replies','Получить шесть ответов'),
    recheckOP:tr('Compare all assets again','Пересверить все активы'),
    referOP:tr('Refer to the handover coordinator','Передать координатору передачи'),
    receiveSupply:tr('Receive the revised records','Получить изменённые сведения'),
    recheckSupply:tr('Check all records and documents','Проверить все строки и документы'),
    routeSupply:tr('Return findings to procurement','Передать результаты снабжению'),
    presentDS:tr('Present seven registers','Предъявить семь реестров'),decideDS:tr('Record decision','Оформить решение'),
    readCases:tr('Read assigned requests','Принять адресные обращения'),
    recordDifferences:tr('Report discrepancies','Зафиксировать расхождения'),
    resolveCases:tr('Use the master asset register and hold incomplete rows','Выбрать основные ключи и удержать неполные строки'),
    handBack:tr('Submit for repeat verification','Предъявить на повторную проверку'),
    receiveCases:tr('Receive the revised list','Получить изменённую ведомость'),
    checkCases:tr('Recheck all 48 rows','Повторно проверить все 48 строк'),
    transmitCases:tr('Send the local return to procurement','Сформировать возврат для закупок'),
    inspect00:tr('Review September','Проверить сентябрь'),
    comment00:tr('Record Q1','Зарегистрировать Q1'),return00:tr('Record return to EPC','Зафиксировать возврат EPC'),
    receive01:tr('Read the October response','Получить ответ за октябрь'),inspect01:tr('Recheck October','Сверить октябрь'),
    comment01:tr('Record Q4','Зарегистрировать Q4'),return01:tr('Record second return','Зафиксировать повторный возврат'),
    receive02:tr('Read the November response','Получить ответ за ноябрь'),inspect02:tr('Recheck seven tables','Проверить семь реестров'),
    review02:tr('Record historical review','Зафиксировать сверку истории'),
    inspect: tr('Check original intake','Проверить исходный состав'), refer: tr('Send to correction queue','Вернуть на исправление'),
    inspectKey: tr('Check old identifier','Сверить прежний ключ'), referKey: tr('Refer discrepancy','Вернуть расхождение'),
    returnGaps: tr('Check returned records','Сверить ответ на ранее выданные замечания'),
    present: tr('Present corrected records','Предъявить исправленный состав'),
    remark: tr('Return for asset evidence','Вернуть за обоснованием ключа актива'),
    respond: tr('Respond and resubmit','Ответить и предъявить повторно'),
    accept: tr('Accept corrected scope','Принять исправленный состав'),
    issue: tr('Issue addressed copy','Выдать адресную копию'),
    receipt: tr('Record receipt only','Подтвердить только получение'),
    decision: tr('Record data decision','Записать решение по данным'),
    flag: tr('Review previous key conflict','Зафиксировать прежний конфликт ключей'),
    evidence: tr('Provide owner decision','Приложить решение владельца'),
    reconcile: tr('Check owner decision','Сверить решение владельца'),
    trial: tr('Prepare trial export','Подготовить пробную выгрузку')
  };
  const docNames = {passport:tr('Passport','Паспорт'),operating:tr('Instructions','Инструкция'),asBuilt:tr('As-built','Исполнительный лист')};
  const el = (p,tag,text) => {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    p.append(node); return node;
  };
  function fold(p,title) {
    const d = el(p,'details'); d.className='entry'; el(d,'summary',title); return d;
  }
  function button(p,text,cb) {
    const node = el(p,'button',text); node.type='button'; node.addEventListener('click',cb); return node;
  }
  async function post(body) {
    const res=await fetch('/intake/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(res.status===401)fail();
    if(!res.ok)throw Error('Unavailable');
    return res.json();
  }
  async function profiles(root) {
    const project=root.dataset.project;
    $('role').textContent=project+'-R17 · '+tr('System administrator','Системный администратор');
    el(root,'p',tr('Restoring access requires a new sign-in. Old sessions stay closed.',
      'После восстановления доступа нужен новый вход. Прежние сеансы останутся закрытыми.'));
    for(const role of ['R13','R14','R15']){
      const account=project+'-'+role;
      const panel=el(root,'section');
      const render=async()=>{
        panel.replaceChildren();
        const data=await post({action:'inspectProfile',account});
        const {profile,active,previous,history}=data;
        el(panel,'h2',account+' · '+(active?tr('Active','Действует'):tr('Revoked','Отозван')));
        for(const e of history){
          el(panel,'p',[e.at,e.actor,e.active?tr('Restored','Восстановлено'):tr('Revoked','Отозвано'),
            tr('Sessions closed','Завершено сеансов'),e.invalidatedSessions,e.id.slice(0,12)].join(' · '));
        }
        const confirm=el(el(panel,'label',tr('Confirm account','Подтвердите учётную запись')+' '+account+' '),'input');
        confirm.type='checkbox';
        const apply=button(panel,active?tr('Revoke access','Отозвать доступ'):tr('Restore access','Восстановить доступ'),async()=>{
          if(!confirm.checked)return;
          confirm.disabled=apply.disabled=true;
          try{
            await post({action:active?'revokeProfile':'restoreProfile',account,profile,previous,requestId:crypto.randomUUID()});
            await render();
            $('notice').textContent=account+' · '+(active?tr('Access revoked','Доступ отозван'):tr('Access restored','Доступ восстановлен'));
          }catch{
            panel.replaceChildren();
            $('notice').textContent=tr('Check access and reload the current assignments.','Проверьте доступ и обновите назначения.');
          }
        });
        apply.disabled=true;
        confirm.onchange=()=>{apply.disabled=!confirm.checked;};
      };
      await render();
    }
  }
  function fail() {
    state=null;
    $('summary').replaceChildren();$('actions').replaceChildren();$('reason').value='';
    $('audit-preflight')?.remove();$('profiles')?.replaceChildren();
    $('review').hidden=true; $('body').replaceChildren(); $('role').textContent='';
    $('notice').textContent=tr('Action unavailable. Check your assignment and source files.','Действие недоступно. Проверьте назначение и исходные файлы.');
    $('notice').focus();
  }
  function download(parent, label, name, pin, filename) {
    button(parent,label,async()=>{
      try {
        const item=await post({action:'download',subject:state.subject,name,sha256:pin});
        const raw=Uint8Array.from(atob(item.content),c=>c.charCodeAt(0));
        const actual=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw)),b=>b.toString(16).padStart(2,'0')).join('');
        if(actual!==pin)throw Error('Mismatch');
        const url=URL.createObjectURL(new Blob([raw])),a=el(parent,'a');
        a.href=url; a.download=filename||name; a.click();a.remove();
        setTimeout(()=>URL.revokeObjectURL(url),2000);
      } catch {fail();}
    });
  }
  function downloadBlob(blob,name){
    const url=URL.createObjectURL(blob),a=el($('body'),'a');
    a.href=url; a.download=name; a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
  }
  function saveResponse(v){downloadBlob(new Blob([Uint8Array.from(atob(v.content),c=>c.charCodeAt(0))]),v.name);}
  let state;
  function actionForm() {
    const form=$('decision'), target=$('actions'), action=state.actions[0];
    form.hidden=!action; form.style.display=action?'flex':'none';target.replaceChildren();
    if(!action)return;
    if(action==='remark'){
      el(target,'p',state.items[0].rowId+' · '+tr('Asset ID','Ключ актива'));
      const due=el(el(target,'label',tr('Due date','Срок')),'input');due.type='date';due.required=true;due.id='due';
    }
    if(action==='decision'||action.startsWith('decide')){
      const menu=el(el(target,'label',tr('Outcome','Итог')),'select');menu.id='outcome';
      for(const [code,name] of [['accepted',tr('Accept','Принять')],['rejected',tr('Reject','Отклонить')],['accepted_with_comments',tr('Accept with comments','Принять с замечаниями')]])if(action==='decision'||code!=='accepted_with_comments')el(menu,'option',name).value=code;
    }
    el(target,'button',labels[action]).type='submit';
    form.onsubmit=async e=>{
      e.preventDefault();
      const body={action,subject:state.subject,requestId:crypto.randomUUID(),reason:$('reason').value.trim()};
      if(!body.reason)return;
      if(state.phase==='permissions')body.previous=state.events.map(e=>e.id);
      if(state.phase==='monthly'&&/[AB]$/.test(action))body.archiveSha256=state.parties[action.at(-1)].archiveSha256;
      if(state.phase==='ds')body.archiveSha256=state.archiveSha256;
      if(['issue','present','trial'].includes(action))body.members=state.items.map(x=>x.rowId);
      if(action==='remark')Object.assign(body,{field:'asset',due:$('due').value,rowId:state.items[0].rowId});
      if(['decision','receipt'].includes(action))Object.assign(body,{recipientId:state.account,packageSha256:state.E20.packageSha256,archiveSha256:state.E20.files[0].sha256});
      if(action==='decision'||action.startsWith('decide'))body.outcome=$('outcome').value;
      target.querySelector('button').disabled=true;
      try{
        await post(body);$('reason').value='';await show();
        $('notice').textContent=tr('Recorded','Сохранено')+' · '+labels[action];$('notice').focus();
      }catch{fail();}
    };
  }
  function findPeriod(root){
    const group=el(root,'div');group.className='tools';
    const input=el(el(group,'label',tr('Package number','Номер пакета')),'input');
    input.id='period-number';
    const result=el(group,'p');result.id='period-result';result.setAttribute('role','status');
    input.oninput=()=>{result.replaceChildren();};
    button(group,tr('Find presentation','Найти предъявление'),async()=>{
      result.replaceChildren();
      const name=input.value.trim();
      if(!name)return;
      try{
        const data=await post({subject:state.subject,action:'period',package:name});
        if(input.value.trim()!==name)return;
        result.textContent=data.period?historyLine(data.period):
          [data.package,...Object.entries(data.counts).map(([k,v])=>registerName(k)+' '+v)].join(' · ');
      }catch{
        if(state)result.textContent=tr('No presentation available','Нет доступного предъявления');
      }
    });
  }
  function history(root) {
    const d=fold(root,tr('Decision history','История решений')+' · '+state.events.length);
    for (const e of state.events) {
      const sub=fold(d,labels[e.action]+' · '+e.actor+' · '+e.at);
      el(sub,'p',e.input.reason);
      if(e.input.due)el(sub,'p',[e.input.rowId,terms.caption(e.input.field),e.input.due,terms.value('status',e.evidence.status)].join(' · '));
      if(e.evidence.E21)el(sub,'p',[terms.value('outcome',e.evidence.E21.outcome),terms.value('status',e.evidence.E30.status),e.evidence.E21.packageSha256].join(' · '));
      if(e.evidence.previous)el(sub,'p',e.evidence.previous+' → '+e.evidence.registry);
      if(e.evidence.count)el(sub,'p',tr('Rows','Строк')+' · '+e.evidence.count);
      for(const row of e.evidence.missing||[])el(sub,'p',[row.rowId,...row.reasons.map(gapLabel),...row.eam.map(gapLabel)].join(' · '));
    }
    if(state.role==='R14'){
      const old=fold(root,tr('Presented records and my comments','Предъявления и мои замечания'));
      findPeriod(old);
      for(const x of Object.values(state.history))for(const r of x)el(old,'p',historyLine(r));
    }
    if(state.periods||state.previous){
      const d=fold(root,tr('Previous periods · ready / EAM','Прежние срезы · готово / ТОиР'));
      for(const p of state.periods||state.history){
        const k=fold(d,p.date+' · '+p.ready+' / '+p.eligible);
        for(const r of p.missing)el(k,'p',[r.rowId,...r.reasons.map(gapLabel),...r.eam.map(gapLabel)].join(' · '));
      }
      if(state.previous)el(d,'p',state.previous[0]['Актив']+' → '+state.items[0].asset);
    }
  }
  async function show() {
    state=await post({action:'view'});
    if(state.phase==='permissions'||state.phase==='waiting'){
      $('role').textContent=state.account+' · '+state.subject.project;
      const parent=$('body');parent.replaceChildren();
      if(state.phase==='waiting')el(parent,'h2',state.pendingReview ?
        tr('Waiting for the asset owner','Ожидается ответ владельца активов') :
        tr('Waiting for access','Ожидается назначение прав'));
      else{
        el(parent,'h2',tr('Initial review of deliveries','Первичная проверка поставок'));
        el(parent,'p',state.source);
        if(state.subject.edition==='CT17'){
          el(parent,'p',state.people[0]+' · '+tr('Recheck all assets and send the review','Перепроверить все активы и передать решения'));
          el(parent,'p',state.people[1]+' · '+tr('Resolve assigned asset cases','Рассмотреть замечания по активам'));
        }else{
          el(parent,'p',state.people[0]+' · '+tr('Review the delivery register and request corrections','Сверить ведомость передачи и выдать замечания'));
          el(parent,'p',state.people[1]+' · '+tr('Check the asset key and request a correction','Проверить ключ актива и выдать замечание'));
        }
        for(const e of state.events)el(parent,'p',[labels[e.action],e.actor,e.at,e.reason,e.id].join(' · '));
      }
      actionForm();$('review').hidden=false;return;
    }
    if(state.phase==='monthly'){
      $('role').textContent=state.account+' · '+tr('December','Декабрь');
      const parent=$('body');parent.replaceChildren();
      if(state.registry){
        const r=state.registry;
        el(parent,'h2',tr('Standalone register','Самостоятельная ведомость'));
        el(parent,'p',tr('Tags / equipment / links','Теги / изделия / связи')+' · '+[r.counts['Tags.csv'],r.counts['Equipment.csv'],r.counts['Links.csv']].join(' / '));
        el(parent,'p',tr('Rechecked issues','Повторно проверено замечаний')+' · '+r.reviewed+' · '+tr('No additional passports','Без дополнительных паспортов'));
        if(r.references){
          const x=r.references;
          el(parent,'p',tr('Verified references','Проверенные ссылки')+' · '+x.count+' · '+
            tr('Changed sheets','Смены листа')+' · '+x.changed+' · '+tr('Contractor updates','Поправки подрядчика')+' · '+x.contractor);
          el(parent,'p',x.actor+' · '+x.release+' · '+x.source);
        }
        download(parent,tr('Combined register','Сводная ведомость'),'register.csv',r.csvSha256);
        download(parent,tr('Original tables','Исходные таблицы'),'registry.zip',r.zipSha256);
      }
      for(const [part,party] of Object.entries(state.parties)){
        el(parent,'h2',party.package);
        download(parent,tr('Seven registers','Семь реестров'),party.package+'.zip',party.archiveSha256);
        el(parent,'p',Object.entries(party.counts).map(([k,n])=>registerName(k)+' '+n).join(' · '));
        const current=state.events.filter(e=>e.action.endsWith(part)).at(-1);
        if(current){
          el(parent,'p',current.proof.approval.actor+' · '+current.proof.approval.at+' · '+current.proof.approval.id);
          for(const fix of current.proof.changes)el(parent,'p',[fix.object,fix.field,fix.value,fix.document,fix.page,fix.recheck].join(' · '));
        }
        if(current?.action==='decide'+part)button(parent,tr('Decision report','Отчёт о решении'),async()=>{
          try{const data=await post({action:'report',subject:state.subject,area:part});
            downloadBlob(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}),party.package+'.json');}catch{fail();}
        });
      }
      for(const e of state.events)el(parent,'p',[labels[e.action],e.actor,e.at,e.proof.status&&terms.value('status',e.proof.status),e.request.reason].filter(Boolean).join(' · '));
      if(state.events.at(-1)?.action==='routeMonth')button(parent,tr('Save for Hub','Сохранить для Hub'),async()=>{
        try{saveResponse(await post({action:'exportHub',subject:state.subject}));}catch{fail();}
      });
      actionForm();$('review').hidden=false;return;
    }
    if(state.phase==='ds'){
      $('role').textContent=state.account+' · '+state.subject.package;
      const parent=$('body');parent.replaceChildren();
      el(parent,'h2',tr('Presented registers','Предъявленные реестры'));
      el(parent,'p',[state.evidence.actor,state.evidence.at,state.evidence.auditSha256].join(' · '));
      download(parent,tr('Seven registers','Семь реестров'),state.subject.package+'.zip',state.archiveSha256);
      for(const [k,n] of Object.entries(state.counts)){
        const box=fold(parent,registerName(k)+' · '+n);el(box,'p','SHA-256 '+state.hashes[k+'.csv']);
      }
      for(const r of state.tags)el(parent,'p',[r.ID,r['Тег'],r['Класс'],r.GlobalId].join(' · '));
      for(const f of state.corrections)el(parent,'p',[f.id,f.field,f.value,f.document,f.page].join(' · '));
      for(const e of state.events)el(parent,'p',[e.actor,e.at,terms.value('status',e.evidence.status),e.input.reason].join(' · '));
      actionForm();$('review').hidden=false;return;
    }
    if(['baseline','cases','customer','operating'].includes(state.phase)){
      $('role').textContent=state.account+' · '+(state.subject.edition||state.subject.project);
      const parent=$('body');parent.replaceChildren();
      el(parent,'h2',(state.phase==='customer'?tr('Presented periods','Предъявленные периоды'):tr('Prior gaps','Пробелы исходного комплекта'))+' · '+state.gaps.length);
      if(state.phase==='operating'){
        el(parent,'p',tr('Audit required before issue','Выдача только после отдельного решения Audit'));
        for(const r of state.replies)button(parent,r.rowId+' · '+tr('Instructions','Инструкция'),async()=>{
          try{saveResponse(await post({subject:state.subject,action:'document',sha256:r.sha256}));}catch{fail();}
        });
      }
      const output=state.phase==='baseline'?'exportRequests':'report';
      if(state.phase==='baseline'&&state.complete&&state.account.endsWith('-R13')){
        button(parent,tr('Download correction requests','Сохранить запросы на исправление'),async()=>{
          try{saveResponse(await post({subject:state.subject,action:'requestArchive'}));}catch{fail();}
        });
      }
      if((state.phase==='customer'&&state.events.length===10)||(state.phase==='baseline'&&state.complete&&state.account.endsWith('-R13'))||(state.phase==='operating'&&state.events.length===6)){
        button(parent,tr('Download report','Сохранить отчёт'),async()=>{
          try{const data=await post({subject:state.subject,action:output});
            downloadBlob(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}),state.account+'-'+state.phase+'.json');
          }catch{fail();}
        });
      }
      if(state.phase==='customer'){
        findPeriod(parent);
        for(const g of state.gaps)if(g.available)button(parent,g.rowId+' · ZIP',async()=>{
          try{saveResponse(await post({subject:state.subject,action:'download',package:g.rowId}));}catch{fail();}
        });
        const item=state.current.field;
        el(parent,'p',[item['Тег'],item['Поле'],item['Значение'],item['Номер'],item['Редакция'],item['Лист'],item['Решение']].join(' · '));
        el(parent,'p',Object.entries(state.current.counts).map(([name,n])=>registerName(name)+' '+n).join(' · '));
        for(const ev of state.events){
          for(const rec of [ev.proof.comment,ev.proof.response])if(rec)el(parent,'p',historyLine(rec));
        }
      }
      if(state.periods)for(const p of state.periods)el(parent,'p',[p.date,tr('Ready','Готово')+' '+p.ready,'EAM '+p.eligible].join(' · '));
      if(state.rows)for(const r of state.rows){
        const card=fold(parent,[r.rowId,r.system,r.tag,r.eq].join(' · '));
        el(card,'p',[r.serial,r.order,r.globalId].join(' · '));
        for(const doc of r.documents)el(card,'p',[doc['Файл базового проекта'],doc['Страница']].join(' · '));
      }
      if(state.phase==='cases'){
        el(parent,'h2',tr('Asset comparison','Сверка активов')+' · '+state.register.length);
        el(parent,'p',tr('Hold','Удержать')+' · '+state.held.join(', ')+' · '+
          tr('No import or release','Загрузка и выпуск не разрешены'));
        for(const row of state.register){
          const note=row.held?tr('Hold','Удержать'):row.receipt?tr('Discrepancy','Расхождение'):tr('Match','Совпадает');
          const card=fold(parent,[row.row,row.source['Тег'],row.source['Изделие'],note].join(' · '));
          if(row.receipt)el(card,'p',[row.receipt.actor,row.receipt.id,row.receipt.at,row.receipt.sourceSha256].join(' · '));
          const grid=el(card,'table'),head=el(grid,'tr');
          for(const h of [tr('Field','Поле'),'EAM',tr('Master register','Реестр активов')])el(head,'th',h);
          for(const [name,value] of Object.entries(row.source)){
            const line=el(grid,'tr');
            el(line,'th',name);
            el(line,'td',row.old[name]||'—');
            el(line,row.changes[name]?'th':'td',value||'—');
          }
          const answer=state.events[2]?.proof.decisions.find(x=>x.row===row.row);
          if(answer)el(card,'p',[answer.actor,answer.id,answer.reason,answer.waitingFor||answer.accepted].join(' · '));
        }
      }else for(const item of state.gaps)el(parent,'p',[item.rowId,item.objectId,item.system,...(item.missing||[]).map(gapLabel),...(item.criteria||[]).map(gapLabel),...(item.eam||[]).map(gapLabel),item.reported,item.expected].filter(Boolean).join(' · '));
      for(const r of state.events)el(parent,'p',[labels[r.action]||tr('Recorded decision','Решение сохранено'),r.actor,r.at,r.request.reason].join(' · '));
      if(state.phase==='cases'&&state.events.length===7&&state.account.endsWith('-R13')){
        button(parent,tr('Download review for procurement','Сохранить комплект для закупок'),async()=>{
          try{saveResponse(await post({action:'caseArchive',subject:state.subject}));}catch{fail();}
        });
        button(parent,tr('Save decisions and reviewed rows','Сохранить решения и проверенные строки'),async()=>{
          const packet=await post({action:'exportCases',subject:state.subject});
          for(const [name,value] of Object.entries(packet)){
            const a=el(parent,'a',name+' ');a.download=name;a.href='data:application/octet-stream;base64,'+value;
          }
        });
      }
      actionForm();$('review').hidden=false;return;
    }
    renderSupplyRegister(state,{$,tr,el,button,fold,post,fail,download,saveResponse,downloadBlob,docNames,
      history,actionForm});
  }
  if($('profiles'))profiles($('profiles')).catch(()=>{$('profiles').replaceChildren();fail();});
  else show().then(()=>setupAuditPreflight(fail)).catch(fail);
})();
