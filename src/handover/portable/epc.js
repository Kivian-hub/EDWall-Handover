(() => {
  const $ = id => document.getElementById(id);
  const tr = (en, ru) => document.documentElement.lang === "ru" ? ru : en;
  const actions = {
    receipt:tr("Confirm receipt only","Подтвердить только получение"),
    decision:tr("Record data decision","Записать решение по данным"),
    issue:tr("Create training copy","Сформировать учебную копию"),
    reply:tr("Record contractor response","Зафиксировать ответ подрядчика"),
    repeat:tr("Check the repeat protocol","Проверить повторный протокол"),
    witness:tr("Record review of the test records","Подтвердить рассмотрение протоколов"),
    assemble:tr("Assemble dossier","Собрать досье"),verify:tr("Verify scope","Проверить состав"),
    authorize:tr("Approve presentation","Разрешить предъявление"),
    register:tr("Register inventory","Зарегистрировать опись"),accept:tr("Accept selected data","Принять выбранные сведения"),
    trial:tr("Prepare trial export","Подготовить пробную выгрузку"),
    rejectKey:tr("Reject conflicting asset key","Отклонить спорный ключ"),
    proposeKey:tr("Refer conflict to owner","Передать расхождение на проверку"),
    approveKey:tr("Keep disputed row on hold","Подтвердить исключение спорной строки"),
    retryKey:tr("Confirm trial comparison","Подтвердить пробную сверку")
  };
  let current;
  function add(parent, name, text) {
    const n=document.createElement(name);
    if(text!=null)n.textContent=text;
    parent.append(n); return n;
  }
  function detail(parent,label,data){
    const box=add(parent,"details");add(box,"summary",label);
    const pair=(node,key,value)=>{
      if(value===undefined||value===null||value==="")return;
      const group=add(node,"div");add(group,"dt",key);add(group,"dd",value);
    };
    const term=(en,ru)=>tr(en,ru);
    const actor=term("Reviewed by","Проверил"),basis=term("Basis","Основание");
    const line=(node,items)=>add(node,"p",items.filter(v=>v!==null&&v!==undefined&&v!=="").join(" · "));
    if(data.slot){
      const list=add(box,"dl");pair(list,term("Property","Свойство"),data.propertyId);
      pair(list,term("Prepared by","Подготовил"),data.author);pair(list,actor,data.reviewer);
      pair(list,term("Approved by","Согласовал"),data.approver);
      pair(list,term("Decision","Решение"),data.decisionId);pair(list,term("Recorded","Дата"),data.at);
      if(data.correctionId)pair(list,data.correctionId,data.previous+" → "+data.value);
      line(box,[data.reason]);add(box,"code","SHA-256 "+data.sha256);return;
    }
    if(data.action && data.evidence){
      line(box,[data.reason]);line(box,[data.role,data.at]);
      if(data.evidence.archiveSha256)add(box,"code","SHA-256 "+data.evidence.archiveSha256);
      if(data.evidence.E21)line(box,[data.evidence.E21.outcome,...data.evidence.E21.notes]);
      return;
    }
    if(data.routes){
      for(const r of data.routes){add(box,"strong",r.purpose+" · "+r.actor+" · "+r.at);line(box,[r.reason]);}
      for(const issue of data.criticalIssues.items)line(box,[issue.id,issue.reason]);
      return;
    }
    if(data.defect){
      for(const r of data.evidence||[data.reply]){
        add(box,"strong",r.code+" · "+r.system);
        for(const [name,value] of Object.entries(r.fields))line(box,[name,value]);
      }
      return;
    }
    if(data.eligible){
      line(box,[tr("Asset key on hold","Ключ актива на проверке"),data.conflict.row,tr("Imported 0","Загружено 0")]);
      for(const r of data.eligible)line(box,[r.row,r.objectId,r.source]);return;
    }
    if(data.passportSha256){
      line(box,[data.ds,data.tag,data.system,data.recipient]);
      line(box,[tr("Fields","Поля"),data.fields.join(", ")]);
      line(box,[tr("Relations","Связи"),data.relations.join(", ")]);
      add(box,"code","SHA-256 "+data.passportSha256);return;
    }
    const endpoint=x=>x.tag?[x.tag,x.classId].join(" · "):x.number+"@"+x.revision+" · "+x.page;
    if(Array.isArray(data)){
      for(const item of data){
        if(item.start){
          line(box,[item.id,item.kind,endpoint(item.start)+" → "+endpoint(item.end)]);
          line(box,[basis,...item.sources.map(endpoint)]);
        }else if(item.at)line(box,[item.at,item.actor,item.action,item.reason]);
        else if(item.purpose==="E30")line(box,[item.recordedAt,item.recipientId,item.status,item.releaseId]);
        else line(box,[item["Срез"],item["Вопрос"],item["Нарушение"],item["Риск"],item["Статус"]]);
      }
    }
  }
  function render(data){
    current=data;
    $("role").textContent=[data.role,data.subject.project,data.subject.objectId,tr("Edition ","Редакция ")+data.subject.edition].join(" · ");
    $("review").hidden=false;
    const area=$("body"); area.replaceChildren();$("actions").replaceChildren();$("summary").replaceChildren();
    $("decision").hidden=!data.actions.length;
    if(data.actions.includes("decision")){
      const label=add($("actions"),"label",tr("Decision on this copy","Решение по этой копии"));
      const select=add(label,"select");select.id="outcome";select.required=true;
      for(const [key,text] of [["",tr("Choose a decision","Выберите решение")],["accepted",tr("Accept","Принять")],["accepted_with_comments",tr("Accept with comments","Принять с замечаниями")],["rejected",tr("Return","Вернуть")]])add(select,"option",text).value=key;
    }
    if(data.actions.includes("issue")){
      const box=add($("actions"),"label",tr("Selection","Отбор"));
      const select=add(box,"select");select.id="selection";
      const labels={unit:tr("Unit","Установка"),discipline:tr("Discipline","Раздел"),system:tr("System","Система"),tag:tr("Tag","Тег"),objectId:tr("Position","Позиция")};
      for(const [key,value] of Object.entries(data.selection))add(select,"option",labels[key]+" · "+value).value=key;
    }
    if(data.copy){
      const section=add($("summary"),"article");
      add(section,"p",tr("Selected position only. Project incomplete.","Одна выбранная позиция. Состав проекта неполный."));
      add(section,"code",data.copy.archiveSha256);
      const btn=add(section,"button",tr("Save offline copy","Сохранить автономную копию"));
      btn.id="download";
      btn.onclick=async()=>{
        try{
          const out=await call({action:"download",subject:data.subject,archiveSha256:data.copy.archiveSha256});
          const bytes=Uint8Array.from(atob(out.file),x=>x.charCodeAt(0));
          const blob=new Blob([bytes],{type:"application/zip"}),url=URL.createObjectURL(blob);
          const link=document.createElement("a");link.href=url;link.download=data.subject.project+"-03.zip";link.click();
          setTimeout(()=>URL.revokeObjectURL(url),5000);
        }catch{clear();}
      };
    }
    for(const key of data.actions){const button=add($("actions"),"button",actions[key]); button.value=key;}
    if(data.check){
      const card=add($("summary"),"article");
      add(card,"h2",data.check.ready?tr("Selection checked","Состав проверен"):tr("Blocked","Заблокировано"));
      const list=add(card,"dl"), labels={attributes:tr("Properties","Свойства"),documents:tr("Source documents","Документы"),modelLinks:tr("Model links","Модель"),relations:tr("Relations","Связи"),criticalIssues:tr("Critical issues","Критические вопросы")};
      for(const [name,row] of Object.entries(data.check.metrics)){
        const item=add(list,"div");add(item,"dt",labels[name]);add(item,"dd",row.numerator+" / "+(row.denominator??"—"));
      }
      if(data.check.ready)add(card,"p",tr("One position only. Review of the original issue applies to this edition.","Только одна позиция. Исходное замечание пересмотрено для этой редакции."));
      if(data.check.blockers.length)add(card,"p",data.check.blockers.join(" · "));
    }
    if(data.status?.length){
      const card=add(area,"article");
      add(card,"h2",data.decision?tr("Decision on the copy","Решение по копии"):tr("Receipt only. Decision pending.","Копия получена. Решение ожидается."));
      const labels={accepted:tr("Accepted","Принято"),accepted_with_comments:tr("Accepted with comments","Принято с замечаниями"),rejected:tr("Returned","Возвращено")};
      if(data.decision)add(card,"p",[labels[data.decision.outcome],...data.decision.notes].join(" · "));
      detail(card,tr("Status history","История статусов"),data.status);
    }
    if(data.passport) {
      const card=add(area,"article"); add(card,"h2",data.passport.position.tag);
      const table=add(card,"table");
      for(const v of data.passport.values) {
        const row=add(table,"tr");add(row,"th",v.slot);add(row,"td",[v.value,v.unit].filter(Boolean).join(" "));
        detail(add(row,"td"),v.document+" · "+v.edition+" · "+v.page,v);
      }
      detail(card,tr("Original DS history","История исходного дела"),data.passport.history);
    }
    if(data.commissioning) {
      const c=data.commissioning,box=add(area,"article");
      add(box,"h2",tr("Commissioning records","Протоколы ПНР"));
      add(box,"p",c.initial ? c.initial+" · "+tr("failed","замечание")+" → "+c.defect+" → "+c.repeat+" · "+tr("repeat passed","повтор пройден") : c.defect);
      detail(box,tr("Evidence","Основания"),c);
    }
    if(data.asset) {
      const box=add(area,"article"),a=data.asset;
      add(box,"h2",tr("Maintenance trial","Пробная сверка для ТОиР"));
      add(box,"p",a.conflict.row+" · "+a.conflict.source+" ≠ "+a.conflict.target);
      add(box,"p",tr("Eligible rows","Пригодные строки")+" · "+a.eligible.length);
      detail(box,tr("Compare assets","Сверить активы"),a);
    }
    for(const [key,title] of [["inventory",tr("Presented inventory","Предъявленная опись")],["relations",tr("Relations","Связи")],["history",tr("Original issue","Исходное замечание")],["grounds",tr("Return reviews","Проверка возвратов")]]){
      if(data[key])detail(add(area,"article"),title,data[key]);
    }
    const journal=add(area,"article");add(journal,"h2",tr("Review history","История проверки"));
    for(const e of data.events)detail(journal,[e.at,e.actor,actions[e.action]].join(" · "),e);
  }
  async function call(payload){
    const res=await fetch("/intake/action",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
    if(!res.ok)throw new Error();return res.json();
  }
  function clear(){
    current=null;$("review").hidden=true;$("role").textContent="";
    for(const id of ["summary","body","actions"])$(id).replaceChildren();
    $("reason").value="";$("notice").textContent=tr("Record unavailable. Check your access.","Запись недоступна. Проверьте права.");
  }
  async function refresh(){
    try{const next=await call({action:"view"});if(JSON.stringify(current)!==JSON.stringify(next))render(next);}catch{clear();}
  }
  $("decision").onsubmit=async e=>{
    e.preventDefault();if(!current||!e.submitter)return;
    const action=e.submitter.value,reason=$("reason").value.trim();
    if(!reason)return;
    try{
      const req={action,subject:current.subject,requestId:crypto.randomUUID(),reason};
      if(action==="issue")req.selection={[$("selection").value]:current.selection[$("selection").value]};
      if(["receipt","decision"].includes(action)){
        const copy=current.copy;
        Object.assign(req,{archiveSha256:copy.archiveSha256,packageSha256:copy.E20.packageSha256,recipientId:copy.E20.recipientId});
        if(action==="decision")req.outcome=$("outcome").value;
      }
      await call(req);
      $("reason").value="";$("notice").textContent=tr("Recorded","Сохранено");
      await refresh();$("notice").focus();
    }catch{clear();}
  };
  refresh();setInterval(refresh,3500);
})();
