// The case is independent of the built-in snapshots and the calculation discussion.
const PortableCase = (() => {
  const $ = name => byId("case-"+name);
  const on = (name,fn) => $(name).addEventListener("click",fn);
  const pageSize=40;
  const labels = {links:"caseLinkChange",pending:"casePending", approved:"caseApproved", returned:"caseReturned", finding:"caseFinding", require:"caseRuleAdded", remove:"caseRuleRemoved",
    resolve:"caseResolved", approve:"caseApproved", return:"caseReturned", attach:"caseAttach", note:"caseNote",
    issue:"caseIssueNo", sent:"caseSentState", seen:"caseViewedState", received:"caseReceiptState", withdraw:"caseWithdrawn",
    document:"caseDocument", conclude:"caseResolution", accepted:"accepted", rejected:"caseDecisionNo",
    partial:"partiallyAccepted", conditional:"conditionallyAccepted"};
  const outcomes = {accepted:"caseAccept",partial:"casePartial",conditional:"caseConditional",rejected:"caseReject",received:"caseReplyReceipt"};
  const label = name => text(labels[name]);
  const esc = value => String(value ?? "");
  const makeButton = (caption,run,disabled=false) => {
    const b=el("button",{type:"button",disabled},caption);
    b.addEventListener("click",run);
    return b;
  };
  const join = parts => parts.filter(v=>v!==null && v!==undefined && v!=="").join(" · ");
  const cell = value => el("td",null,value);
  let book, selected, start=0, dirty=false, locked=false, request, currentRecord;
  const selection=new Set(), drafts=new Map();
  // Standalone work never mutates the demonstration register or an open case.
  let standaloneState=null;
  const api=globalThis.EDWallPDF;
  const panelSettings={module:"Handover",language:()=>byId("language").value};
  let standaloneProject="";
  const registryProjects=new Map(),projectPicker=document.createElement("select");
  const projectInput=document.createElement("input"),chooseProject=document.createElement("button");
  const switcher=document.createElement("div");
  chooseProject.type="button";
  function projectNames(){
    const ru=byId("language").value==="ru";
    projectPicker.setAttribute("aria-label",ru?"Выбор проекта":"Select project");
    projectInput.placeholder=ru?"Название проекта":"Project name";projectInput.maxLength=512;
    chooseProject.textContent=ru?"Открыть проект":"Open project";
    projectPicker.replaceChildren(new Option(ru?"Проект":"Project",""),
      ...[...registryProjects.keys()].map(name=>new Option(name,name)));
    projectPicker.value=standaloneProject;
  }
  function saveProject(state){
    checkProject(state.project);
    standaloneState=state;standaloneProject=state.project;
    registryProjects.set(standaloneProject,{state,pdf:standalonePDF.current()});
    projectNames();
  }
  function switchProject(name){
    if(!name||name===standaloneProject)return;
    if(standaloneState)saveProject(standaloneState);
    standalonePDF.clear();
    const restored=registryProjects.get(name);
    standaloneProject=name;standaloneState=restored?.state||EDWallLinks.empty(name);
    if(restored?.pdf)standalonePDF.load(restored.pdf);
    saveProject(standaloneState);
    projectInput.value="";standalone.refresh();
  }
  switcher.append(projectPicker,projectInput,chooseProject);
  byId("standalone-links").before(switcher);
  projectPicker.onchange=()=>switchProject(projectPicker.value);
  chooseProject.onclick=()=>switchProject(projectInput.value.trim());
  byId("language").addEventListener("change",projectNames);
  projectNames();
  function checkProject(project) {
    const selectedProject=standaloneProject || standaloneState?.project || standalonePDF.current()?.project;
    if(selectedProject && project!==selectedProject) throw new Error("project");
  }
  const scanFile=panel=>async(file,revision,project)=>{
    if(panel===standalonePDF) {
      checkProject(project);
      standaloneProject=project;
    }
    await panel.scan({name:file.name,revision,file});
  };
  const standalonePDF=api.mount({...panelSettings,host:byId("standalone-pdf"),project:()=>standaloneState?.project || standaloneProject,
    onLinks:snapshot=>{
      saveProject(standaloneState ? EDWallLinks.merge(standaloneState,snapshot) : snapshot);
      standalone.refresh();
    }});
  const standalone=RegisterBridge.mount({host:byId("standalone-links"),onFile:scanFile(standalonePDF),
    get:()=>standaloneState,set:saveProject});
  const casePDF=api.mount({...panelSettings,host:$("pdf"),project:()=>book?.links.project || "",
    async onLinks(snapshot) {
      if(!book) throw new Error("changed");
      const permitted=EDWallLinks.select(snapshot,book.rows.keys());
      if(!permitted.events.length) throw new Error("project");
      await storeLinks(permitted);
      links.refresh();
      if(permitted.events.length!==snapshot.events.length) notify("notice","caseLinkFiltered");
    }
  });
  const links=RegisterBridge.mount({host:$("links"),get:()=>book?.links ?? null,
    onFile:scanFile(casePDF),set:storeLinks});
  async function storeLinks(snapshot) {
      if (locked || !book || $("pane").hidden) throw new Error("changed");
      const prior=book.links,next=EDWallLinks.merge(prior,snapshot);
      const added=next.events.slice(prior.events.length);
      if(!added.length) return;
      if(!added.every(item=>book.rows.has(item.tag))) {
        notify("notice","caseLinkScope",true);
        throw new Error("project");
      }
      const operator=$("author").value.trim() ||
        (added.at(-1).module==="Handover" ? added.at(-1).author : "");
      if(!operator || operator.length>120) {
        notify("notice","caseAuthorNeeded",true);
        throw new Error("author");
      }
      await CaseBook.apply(book,{action:"links",added,by:operator,at:new Date().toISOString(),reason:text("caseLinkChange")});
      dirty=true;
      refresh();
  }
  async function scanEvidence(doc) {
    if(!/\.pdf$/i.test(doc.name)) return;
    const link=book.links.events.findLast(item=>item.document===doc.name && item.sha256===doc.sha256 &&
      item.id.startsWith("Handover:attachment:"));
    try {
      await casePDF.scan({name:doc.name,revision:link?.revision || "",sha256:doc.sha256,bytes:CaseBook.decode(doc.body)});
    } catch {
      notify("pdf-notice","casePDFError",true);
    }
  }
  const replyLinks=RegisterBridge.mount({host:$("reply-links"),readOnly:true,
    get:()=>request?.payload.documentLinks?.registry ?? null});
  on("tag-links",()=>links.show(selected));
  const currentIssue = () => book?.issues[Number($("edition").value)-1];
  const currentParty = () => currentIssue()?.recipients.get($("party").value);
  const sample = () => book.source.format!==CaseBook.reviewFormat;
  const title = value => sample() ? trainingLabel(value) : value;
  const project = () => join([title(book.source.project),sample() ? editionLabel(book.source.revision) : book.source.revision]);
  function choices(select,items) {
    const val=select.value;
    select.replaceChildren(...items.map(([v,t])=>option(v,t)));
    if (items.some(([v])=>String(v)===val)) select.value=val;
  }
  function mode(value) {
    if(value!=="reply" && request) {
      request=null;
      $("contact").value=$("comment").value=$("reply-expiry").value="";
      $("reply-summary").replaceChildren();$("reply-documents").replaceChildren();
      $("reply-links").hidden=true;replyLinks.refresh();
    }
    byId("training").dataset.mode=value;
    $("pane").hidden=value!=="work";
    $("reply").hidden=value!=="reply";
    byId("global-nav").dataset.mode=value;
    $("copy").hidden=value!=="sample";
    switcher.hidden=byId("standalone-pdf").hidden=byId("standalone-links").hidden=value!=="sample";
    $("resume").hidden=!book || value==="work";
    if (!byId("audit-review").hidden) AuditReview.show(false);
    if (value==="work") $("title").focus();
    else if (value==="reply") $("reply-title").focus();
    else $("copy").focus();
  }
  function notify(id,key,problem=false) {
    const e=$(id);
    e.textContent=key ? text(key) : "";
    e.classList.toggle("audit-error",problem);
  }
  function warn(key) { throw new Error(key); }
  async function task(id,job) {
    if (locked) return;
    locked=true;
    const active=document.activeElement;
    for (const name of ["notice","rule-notice","issue-notice","delivery-notice","reply-notice","alert"]) notify(name,"");
    notify(id,"caseBusy");
    try {
      $("pane").inert=$("reply").inert=true;
      const result=await job();
      notify(id,result || "");
    } catch (err) {
      const key=Object.hasOwn(messages.en,err.message) && err.message.startsWith("case") ? err.message : "caseUnavailable";
      notify(id,err.name==="AbortError" ? "" : key,true);
    } finally {
      $("pane").inert=$("reply").inert=false;
      locked=false;
      if (active && active.isConnected && active.getClientRects().length && !active.disabled) active.focus({preventScroll:true});
    }
  }
  function download(content,name,type="application/json") {
    const blob=content instanceof Blob ? content : new Blob([content],{type});
    const url=URL.createObjectURL(blob);
    const a=el("a",{href:url,download:name});
    document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  }
  function identity() {
    const name=$("author").value.trim();
    if (!name) warn("caseAuthorNeeded");
    return {by:name,at:new Date().toISOString()};
  }
  function reason(id) {
    const value=$(id).value.trim();
    if (!value) warn("caseReasonNeeded");
    return value;
  }
  function status() {
    $("state").textContent=text(dirty ? "caseDirty" : sample() ? "caseSample" : "caseLocal");
    $("state").title=text("caseSaveReminder");
  }
  function pending() {
    return dirty || drafts.size>0 || ["basis","response","names","because","property","allowed","unit","lower","upper"].some(key=>$(key).value.trim());
  }
  function mayReplace() {
    return !book || !pending() || confirm(text("caseReplace"));
  }
  function install(next) {
    casePDF.clear();
    notify("pdf-notice","");
    $("file").value="";
    book=next;
    dirty=false;
    selected=book.rows.keys().next().value;
    currentRecord=undefined;
    selection.clear(); drafts.clear();
    for (const id of ["search","filter","class","author","response","reason","names","basis","expiry","edition","party","because","property","allowed","unit","lower","upper"])
      $(id).value="";
    $("criterion").value="property";$("limits").hidden=false;
    start=0;
    mode("work");refresh();links.refresh();
    AuditHub.closeCase();
    $("title").focus();
  }
  function header() {
    $("id").textContent=project();
    status();
    const data=book.source;
    const fields=[["project",title(data.project)],["revision",CaseExchange.revision(data)]];
    if (!sample()) fields.push(["caseStandard",data.standard],["caseStage",data.stage],["caseIssued",reviewTime(data.issuedAt)],
      ["caseReviewer",data.reviewer],["caseBasis",data.reason]);
    fields.push(["caseHash",book.identity]);
    $("origin").replaceChildren(...fields.map(([name,value])=>el("div",null,el("dt",null,text(name)),el("dd",null,value))));
    const classes=[...new Set([...book.rows.values()].map(r=>r.classId))];
    choices($("class"),[["",text("caseAll")],...classes.map(c=>[c,title(c)])]);
  }
  const matches = () => {
    const q=$("search").value.trim().toLowerCase(), filter=$("filter").value;
    return [...book.rows.values()].filter(r=>
      (!$("class").value || $("class").value===r.classId) &&
      (!filter || (filter==="open" ? r.findings.size || r.unresolved || r.gaps.length : r.state===filter)) &&
      (!q || RegisterBridge.matches(book.links,r.tag,v=>v.toLowerCase().includes(q)) ||
        [r.tag,r.objectId,r.classId,...r.properties.flatMap(f=>[f.property,f.value])]
        .some(v=>esc(v).toLowerCase().includes(q))));
  };
  // A bulk selection may span pages, but never cross the current filter.
  function restrictSelection(list) {
    const eligible=new Set(list.filter(row=>CaseBook.eligible(row)).map(row=>row.tag));
    for (const tag of selection) if (!eligible.has(tag)) selection.delete(tag);
  }
  function totals() {
    const all=[...book.rows.values()];
    $("chosen").textContent=text("caseCount")+" "+selection.size+" / "+book.rows.size;
    $("scope-tags").textContent=[...selection].join(", ") || text("caseEmpty");
    $("totals").textContent=join([$("chosen").textContent,
      text("caseApproved")+" "+all.filter(CaseBook.eligible).length,
      text("caseOpenFindings")+" "+all.reduce((n,r)=>n+r.findings.size+r.gaps.length+Number(r.unresolved),0),
      text("caseReturned")+" "+all.filter(r=>r.state==="returned").length]);
    $("seal").disabled=!selection.size;
    $("send-links").disabled=![...selection].some(tag=>RegisterBridge.byTag(book.links).has(tag));
    $("clear").disabled=!selection.size;
  }
  function rows() {
    const list=matches();
    restrictSelection(list);
    if (start>=list.length) start=0;
    const visible=list.slice(start,start+pageSize);
    if (!visible.some(r=>r.tag===selected)) selected=visible[0]?.tag;
    $("count").textContent=list.length+" / "+book.rows.size;
    $("pagination").hidden=list.length<=pageSize;
    $("prev").disabled=start===0;
    $("next").disabled=start+pageSize>=list.length;
    $("range").textContent=(start+1)+"–"+(start+visible.length)+" / "+list.length;
    $("entries").replaceChildren(...visible.map(row=>{
      const b=makeButton(row.tag,()=>{
        expandPassport(document.querySelector('button[aria-controls="case-passport"]'),true);
        selected=row.tag;rows();
        $("tag").focus({preventScroll:innerWidth>880});
      });
      b.setAttribute("aria-pressed",String(selected===row.tag));
      const choose=el("input",{type:"checkbox","aria-label":text("caseInclude")+" "+row.tag,
        disabled:!CaseBook.eligible(row)});
      choose.checked=CaseBook.eligible(row)&&selection.has(row.tag);
      choose.onchange=()=>{if(choose.checked)selection.add(row.tag);else selection.delete(row.tag);totals();};
      const state=join([label(row.state),row.findings.size||row.unresolved||row.gaps.length ? text("caseOpenProblem") : ""]);
      return el("tr",{class:row.tag===selected ? "selected" : ""},cell(b),cell(title(row.classId)),cell(state),cell(choose));
    }));
    $("pick").disabled=!list.some(CaseBook.eligible);
    totals();passport();checks();
  }
  function line(event,issue) {
    const detail=event.action==="document" ? issue.docs[event.index] : null;
    const rule=event.action==="require" ? event : event.action==="remove" ? book.events[event.rule-1] : null;
    const activity=join([label(event.action),rule && ruleText(rule),event.recipient,event.status && label(event.status),
      detail?.tag,detail && (detail.name || text("passport")),event.doc?.name,event.finding && "#"+event.finding,
      event.expires && text("exceptionExpiry")+" "+event.expires.slice(0,10)]);
    return el("li",null,el("strong",null,activity),el("p",{class:"muted"},join([event.by,reviewTime(event.at)])),
      el("p",null,event.reason));
  }
  function passport() {
    const row=book.rows.get(selected);
    document.querySelector('a[href="#case-passport"]').hidden=!row;
    $("passport").hidden=!row;
    if (!row) return;
    $("tag").textContent=join([text("passport"),row.tag]);
    const info=el("div",null, el("p",{class:"identifier"},join([project(),title(row.classId),label(row.state)])),
      el("p",{class:"print-only"},text("caseScope")));
    if (!sample()) info.append(el("p",{class:"muted"},join([book.source.standard,book.source.stage,book.source.reviewer])));
    if (sample()) info.append(...CaseExchange.modelInfo(row));
    if (row.related?.length) info.append(el("p",null,text("caseRelated")+" · "+row.related.join(", ")));
    if (row.properties.length) {
      const one=f=>el("tr",null,cell(title(f.property)),cell([f.value,f.unit].filter(Boolean).join(" ")),cell(join([f.source,f.sheet,f.cell])));
      info.append(el("div",{class:"table-wrap"},el("table",null,el("thead",null,el("tr",null,
        ...["attribute","value","caseRecordRef"].map(k=>el("th",null,text(k))))),el("tbody",null,...row.properties.map(one)))));
    }
    if (row.unresolved) info.append(el("p",{class:"audit-warning"},text("caseUnverified")));
    for (const gap of row.gaps) {
      info.append(el("p",{class:"audit-warning"},join([text(gap.key),ruleText(book.rules.get(gap.id))])));
    }
    for (const [id,finding] of row.findings) {
      const button=makeButton(text("caseResolve"),()=>record("resolve",{finding:id}));
      info.append(el("p",{class:"audit-warning"},"#"+id+" · "+finding.reason," ",button));
    }
    for (const doc of row.documents.values()) {
      const ext=doc.name.split(".").at(-1).toLowerCase();
      info.append(el("p",{class:"case-attachment"},makeButton(doc.name,()=>download(CaseBook.decode(doc.body),
        "document-"+doc.sha256.slice(0,12)+"."+ext,"application/octet-stream")),
        el("code",null,doc.sha256)));
    }
    const references=RegisterBridge.byTag(book.links).get(row.tag);
    if(references?.length) info.append(RegisterBridge.list(references,30));
    $("facts").replaceChildren(info);
    $("reason").value=drafts.get(row.tag)||"";
    $("approve").disabled=row.unresolved || !!row.findings.size || !!row.gaps.length;
    $("events").replaceChildren(...row.history.slice().reverse().map(i=>line(book.events[i-1])));
    if (!row.history.length) $("events").append(el("li",null,text("caseEmpty")));
    currentRecord=row.tag;
  }
  function ruleText(rule) {
    const target=rule.kind==="file" ? rule.tag : title(book.rows.get(rule.tag).classId);
    return join([target,rule.kind==="file" ? rule.property : title(rule.property),rule.unit,rule.allowed.replaceAll("\n",", "),rule.lower && "≥ "+rule.lower,rule.upper && "≤ "+rule.upper]);
  }
  function checks() {
    const row=book.rows.get(selected);
    $("target").textContent=row ? join([text("passport"),row.tag,title(row.classId)]) : text("caseEmpty");
    $("rule-add").disabled=!row;
    $("rule-export").disabled=!book.rules.size;
    $("rule-list").replaceChildren(...[...book.rules].map(([id,rule])=>{
      let total=0,failed=0;
      for (const row of book.rows.values()) {
        if (!CaseBook.applies(book,rule,row)) continue;
        total++;
        if (CaseBook.checkRule(rule,row)) failed++;
      }
      return el("li",null,el("p",null,join([ruleText(rule),text("caseFailures")+" "+failed+" / "+total])),
        el("p",{class:"muted"},join([rule.by,rule.reason])),
        makeButton(text("caseRuleDelete"),()=>editRule({action:"remove",rule:id})));
    }));
  }
  function editRule(change) {
    return task("rule-notice",async()=>{
      await CaseBook.apply(book,{...identity(),reason:reason("because"),...change});
      dirty=true;
      for(const name of ["property","allowed","unit","lower","upper","because"]) $(name).value="";
      refresh();
      return "caseDone";
    });
  }
  $("criterion").onchange=()=>{$("limits").hidden=$("criterion").value==="file";};
  on("rule-add",()=>{
    const kind=$("criterion").value;
    const val=name=>kind==="file" ? "" : $(name).value.trim();
    let property=$("property").value.trim();
    if (kind==="property" && sample()) {
      const source=book.rows.get(selected).properties.find(f=>title(f.property)===property);
      if (source) property=source.property;
    }
    editRule({action:"require",tag:selected,kind,property,
      unit:val("unit"),allowed:val("allowed").split("\n").map(x=>x.trim()).filter(Boolean).join("\n"),lower:val("lower"),upper:val("upper")});
  });
  on("rule-export",()=>{
    const lines=[["Tag","Class","Kind","Required","Allowed values","Unit","Minimum","Maximum","Result","By","Reason"]];
    for (const rule of book.rules.values()) {
      for (const row of book.rows.values()) {
        if (!CaseBook.applies(book,rule,row)) continue;
        const key=CaseBook.checkRule(rule,row);
        lines.push([row.tag,row.classId,rule.kind,rule.property,rule.allowed,rule.unit,rule.lower,rule.upper,
          key ? text(key) : text("casePassed"),rule.by,rule.reason]);
      }
    }
    download(CaseExchange.csv(lines),"Handover-checks.csv","text/csv;charset=utf-8");
  });
  function refresh() {
    header();rows();delivery();
  }
  function record(action,extra={}) {
    return task("notice",async()=>{
      const event={action,...identity(),tag:selected,reason:reason("reason"),...extra};
      await CaseBook.apply(book,event);
      drafts.delete(selected);dirty=true;refresh();
      return "caseDone";
    });
  }
  function delivery() {
    document.querySelector('a[href="#case-delivery"]').hidden=!book.issues.length;
    $("delivery").hidden=!book.issues.length;
    if (!book.issues.length) return;
    choices($("edition"),book.issues.map(item=>[item.id,text("caseIssueNo")+" "+item.id]));
    const issue=currentIssue();
    choices($("party"),[...issue.recipients.keys()].map(name=>[name,name]));
    const party=currentParty();
    const live=!issue.withdrawn && issue===book.issues.at(-1);
    const open=live && !party.decision, canReview=open && party.state==="received";
    const state=party.state==="pending" ? text("casePrepared") : label(party.state);
    $("edition-info").textContent=join([reviewTime(issue.event.at),issue.event.by,issue.event.reason,
      text("caseExported")+" "+issue.tags.length]);
    $("delivery-state").textContent=join([!live && (issue.withdrawn ? text("caseWithdrawn") : text("caseSuperseded")) || "",
      state, party.decision ? label(party.decision.status) : text("caseUnreviewed")]);
    const expires=party.decision?.expires;
    $("decision-info").textContent=party.decision ? join([party.decision.reason,
      expires && text("exceptionExpiry")+" "+expires.slice(0,10),
      expires && Date.parse(expires)<Date.now() ? text("caseExpired") : ""]) : "";
    $("zip").disabled=issue.withdrawn;
    $("load-response").disabled=!open || party.state==="pending";
    $("sent").disabled=!open || party.state!=="pending";
    $("seen").disabled=!open || party.state!=="sent";
    $("received").disabled=!open || !["sent","seen"].includes(party.state);
    $("withdraw").disabled=!live;
    $("conclude").disabled=!canReview;
    $("outcome").disabled=!canReview;
    choices($("outcome"),CaseBook.decisions.map(name=>[name,text(outcomes[name])]));
    $("expiry-label").hidden=$("outcome").value!=="conditional";
    $("docs").replaceChildren(...issue.docs.map((doc,index)=>{
      const item=party.documents[index];
      const action=status=>eventForRecipient("document",{index,status});
      return el("tr",null,cell(doc.tag),cell(doc.name||text("passport")),
        cell(item.kept ? text("caseCarry") : item.state==="approved" ? text("accepted") : label(item.state)),
        cell(el("div",{class:"case-actions"},makeButton(text("caseDocOk"),()=>action("approved"),!canReview),
          makeButton(text("caseDocBack"),()=>action("returned"),!canReview))));
    }));
    $("ops").replaceChildren(...issue.history.slice().reverse().map(item=>line(item,issue)));
  }
  function eventForRecipient(action,detail={}) {
    return task("delivery-notice",async()=>{
      const issue=currentIssue();
      const note=["withdraw","conclude"].includes(action) || detail.status==="returned" ? reason("response") : $("response").value.trim();
      const event={action,by:identity().by,at:new Date().toISOString(),reason:note,issue:issue.id,...detail};
      if (action==="withdraw") {
        if (!confirm(text("caseReturnConfirm"))) return;
      } else event.recipient=$("party").value;
      await CaseBook.apply(book,event);
      dirty=true;$("response").value="";status();delivery();
      return "caseDone";
    });
  }
  function requestView(req) {
    const p=req.payload;
    $("reply-links").hidden=!p.documentLinks;
    replyLinks.refresh();
    $("reply-summary").textContent=join([p.project,p.revision,text("caseIssueNo")+" "+p.edition,p.recipient,p.reason]);
    choices($("answer"),["received",...CaseBook.decisions].map(name=>[name,text(outcomes[name])]));
    const old=[...$("reply-documents").querySelectorAll("select")].map(v=>v.value);
    $("reply-documents").replaceChildren(...p.docs.map((doc,i)=>{
      const control=el("select",{"aria-label":join([doc.tag,doc.name || text("passport")])},
        option("pending",text("casePending")),option("approved",text("caseAccept")),option("returned",text("caseDocBack")));
      control.value=old[i]||"pending";
      return el("tr",null,cell(doc.tag),cell(doc.name||text("passport")),cell(control));
    }));
    $("answer").onchange();
  }
  async function handle(data) {
    if (data?.format===IntakePreview.format) {
      await IntakePreview.open(data);
      return;
    }
    if (data?.format===CaseExchange.requestFormat) {
      request=await CaseExchange.validateRequest(data);
      $("contact").value=$("comment").value=$("reply-expiry").value="";
      $("reply-documents").replaceChildren();$("answer").value="received";
      requestView(request);mode("reply");return;
    }
    if (!mayReplace()) return;
    const candidate=await CaseBook.open(data,snapshots,readinessMetrics);
    install(candidate);
    // Replay a restored case once per revision. Never enqueue another tag’s
    // duplicate attachment as a new edition of the same document.
    const loaded=new Set();
    for(const event of candidate.events) if(event.action==="attach"){
      const id=JSON.stringify([event.doc.name,event.doc.sha256]);
      if(!loaded.has(id)) await scanEvidence(event.doc);
      loaded.add(id);
    }
  }
  async function read(file) {
    if (!file || file.size>CaseBook.archiveLimit) warn("caseSize");
    try {
      const raw=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
      const data=JSON.parse(raw);
      // Both applications export compact JSON. Reject duplicate keys and lossy conversions.
      if (JSON.stringify(data)!==raw.trim()) warn("caseInvalid");
      return data;
    } catch {warn("caseInvalid");}
  }
  function guard(data) {
    return [CaseBook.reviewFormat,CaseBook.archiveFormat,CaseExchange.requestFormat].includes(data?.format);
  }
  function load(data) {
    return task("alert",async()=>{await handle(data);return "caseOpened";});
  }
  function fileAction(button,input,id,job) {
    on(button,()=>$(input).click());
    $(input).onchange=()=>{
      const file=$(input).files[0];$(input).value="";
      if(file) task(id,()=>job(file));
    };
  }
  fileAction("open","input","alert",async file=>{const data=await read(file);await handle(data);return data?.format===IntakePreview.format ? "previewOnly" : "caseOpened";});
  on("copy",()=>task("alert",async()=>{
    if (!mayReplace()) return;
    install(await CaseBook.start(CaseBook.sample(activeSnapshot()),snapshots,readinessMetrics));
    return "caseOpened";
  }));
  fileAction("attach","file","notice",async file=>{
    const event={action:"attach",tag:selected,...identity(),reason:$("reason").value.trim()};
    event.doc=await CaseBook.attachment(file);
    await CaseBook.apply(book,event);
    dirty=true;drafts.delete(selected);refresh();
    await scanEvidence(event.doc);
    return "caseFileSaved";
  });
  fileAction("load-response","response-file","delivery-notice",async file=>{
    const value=await read(file);
    book=await CaseExchange.merge(book,currentIssue(),$("party").value,value);
    dirty=true;refresh();return "caseReplyAccepted";
  });
  function fileTitle(){return "Handover-"+book.identity.slice(0,12)+"-"+book.events.length+".json";}
  on("save",()=>task("notice",async()=>{
    download(CaseBook.bytes(await CaseBook.save(book)),fileTitle());
    dirty=false;status();return "caseDownloaded";
  }));
  $("folder").hidden=typeof showDirectoryPicker!=="function";
  on("folder",()=>task("notice",async()=>{
    const directory=await showDirectoryPicker({mode:"readwrite"});
    const filename=Date.now()+"-"+crypto.randomUUID().slice(0,8)+"-"+fileTitle();
    const data=CaseBook.bytes(await CaseBook.save(book));
    const file=await directory.getFileHandle(filename,{create:true});
    const stream=await file.createWritable();
    try {await stream.write(data);await stream.close();}
    catch(error){await stream.abort().catch(()=>{});throw error;}
    const stored=await file.getFile();
    if (await CaseBook.hash(new Uint8Array(await stored.arrayBuffer()))!==await CaseBook.hash(data))warn("caseDamaged");
    dirty=false;status();return "caseFolderSaved";
  }));
  on("register-save",()=>download(CaseExchange.register(book,book.rows.keys()),"Handover-register.csv","text/csv;charset=utf-8"));
  on("print",()=>window.print());
  on("return",()=>mode("sample"));
  on("resume",()=>mode("work"));
  on("cancel-reply",()=>mode(book ? "work" : "sample"));
  on("submit-reply",()=>task("reply-notice",async()=>{
    const docs=[...$("reply-documents").querySelectorAll("select")].map(s=>s.value);
    const expires=$("answer").value==="conditional" ? $("reply-expiry").value+"T23:59:59Z" : null;
    const result=await CaseExchange.reply(request,$("contact").value.trim(),$("answer").value,$("comment").value.trim(),docs,expires);
    download(CaseBook.bytes(result),"Handover-reply-"+request.sha256.slice(0,12)+".json");
    return "caseDownloaded";
  }));
  $("answer").onchange=()=>{
    $("reply-expiry-label").hidden=$("answer").value!=="conditional";
    for (const s of $("reply-documents").querySelectorAll("select")) s.disabled=$("answer").value==="received";
  };
  $("reason").oninput=()=>{
    if ($("reason").value)drafts.set(currentRecord,$("reason").value);
    else drafts.delete(currentRecord);
  };
  for (const name of ["filter","search","class"]) $(name).oninput=()=>{start=0;rows();};
  on("next",()=>{start+=pageSize;rows();});
  on("prev",()=>{start=Math.max(0,start-pageSize);rows();});
  on("pick",()=>{for(const row of matches())if(CaseBook.eligible(row)) selection.add(row.tag);rows();});
  on("clear",()=>{selection.clear();rows();});
  for(const name of ["note","finding","approve","returned"])on(name,()=>record(name==="returned" ? "return" : name));
  on("send-links",()=>task("issue-notice",async()=>{
    restrictSelection(matches());
    const tags=[...selection];
    if(!tags.length || tags.some(tag=>!CaseBook.eligible(book.rows.get(tag)))) warn("caseLinksNone");
    const state=EDWallLinks.select(book.links,tags);
    if(!state.events.length) warn("caseLinksNone");
    const documentLinks=await EDWallLinks.seal(state);
    const body={scope:state.project,asOf:new Date().toISOString(),tags,documentLinks};
    AuditHub.fromCase({...body,schema:"edwall.handover.catalog.v3",source:"Handover",sha256:await CaseBook.hash(body)});
  }));
  on("seal",()=>task("issue-notice",async()=>{
    restrictSelection(matches());
    const names=$("names").value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
    if (!names.length || !selection.size)warn("caseChoose");
    await CaseBook.apply(book,{action:"issue",...identity(),reason:reason("basis"),tags:[...selection],names,includeLinks:true});
    dirty=true;$("basis").value=$("names").value=$("response").value="";
    status();delivery();$("edition").value=String(book.issues.length);delivery();
    return "caseSealed";
  }));
  for(const name of ["edition","party"]) $(name).onchange=()=>{
    $("response").value= $("expiry").value="";delivery();
  };
  $("outcome").onchange=()=>{$("expiry-label").hidden=$("outcome").value!=="conditional";};
  for (const name of ["sent","seen","received","withdraw"])on(name,()=>eventForRecipient(name));
  on("conclude",()=>{
    const status=$("outcome").value;
    if (status==="conditional"&&!$("expiry").value) return notify("delivery-notice","caseExpiry",true);
    eventForRecipient("conclude",{status,expires:status==="conditional" ? $("expiry").value+"T23:59:59Z" : null});
  });
  on("zip",()=>task("delivery-notice",async()=>{
    const issue=currentIssue();
    const pack=await CaseExchange.delivery(book,issue,$("party").value);
    download(pack,"Handover-"+issue.id+"-"+($("party").selectedIndex+1)+".zip");return "caseDownloaded";
  }));
  byId("language").addEventListener("change",()=>{
    links.refresh();replyLinks.refresh();standalone.refresh();
    casePDF.refresh();standalonePDF.refresh();
    if($("pdf-notice").textContent)notify("pdf-notice","casePDFError",true);
    if(book)refresh();
    if(request)requestView(request);
    for(const name of ["notice","rule-notice","issue-notice","delivery-notice","reply-notice","alert"]) notify(name,"");
  });
  document.addEventListener("keydown",event=>{
    if ((event.ctrlKey || event.metaKey) && event.code==="KeyK" && $("search").getClientRects().length) {
      event.preventDefault();$("search").focus();$("search").select();
    }
  });
  window.addEventListener("beforeunload",event=>{
    if (book && pending()) {event.preventDefault();event.returnValue="";}
  });
  return {guard,load};
})();
