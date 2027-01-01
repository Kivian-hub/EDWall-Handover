// A preview never enters the editable case or the recipient ZIP.
const IntakePreview = (() => {
  const format = "edwall.handover.preview/1";
  const isText = value => typeof value === "string" && value.trim().length > 0;
  const digest = value => isText(value) && /^[0-9a-f]{64}$/.test(value);
  function check(valid) { if (!valid) throw new Error("caseInvalid"); }
  function validate(data) {
    const p = data?.position;
    check([data?.project,data?.standardProjectId,p?.objectId,p?.tag,p?.classId,p?.revision,p?.globalId,p?.package].every(isText));
    check(digest(data.standard) && digest(data.audit) &&
      (data.model === null && data.installation === null || digest(data.model) && isText(data.installation)));
    check(Array.isArray(data.values) && data.values.length > 0 && data.values.length <= 10000);
    check(Array.isArray(data.history) && (data.history.length===0 || data.history.length===6 && digest(data.evidence)));
    const steps=["prepare","technical_decision","review","approve","release","accept"];
    const actors=new Set();
    data.history.forEach((event,i)=>{
      check([event?.id,event?.at,event?.actor,event?.reason,event?.status].every(isText) &&
        event.action===steps[i] && event.version===i+1 && event.object===p.package && event.project===data.project &&
        event.previous===(i ? data.history[i-1].status : "registered") && digest(event.sourceSha256));
      actors.add(event.actor);
    });
    if(data.model!==null) {
      const origin=data.origin;
      check(actors.size===5 && data.installation==="match" && digest(origin?.snapshotSha256) &&
        digest(origin?.modelEvidenceSha256) && origin.snapshot?.elementId===p.globalId &&
        origin.snapshot?.tag===p.tag && origin.binding?.projectCode===data.project &&
        origin.binding.e04?.projectId===data.standardProjectId &&
        origin.references?.E04?.manifestSha256===data.standard &&
        origin.references?.E16?.manifestSha256===data.audit &&
        origin.references?.E17?.manifestSha256===data.model);
    }
    const slots = new Set();
    for (const v of data.values) {
      check([v?.slot,v?.propertyId,v?.value,v?.document,v?.edition,v?.decisionId,v?.author,v?.reviewer,
        v?.approver,v?.reason,v?.at].every(isText) && !slots.has(v.slot));
      slots.add(v.slot);
      check(digest(v.sha256) && Number.isSafeInteger(v.page) && v.page>0 && (v.unit===null || isText(v.unit)));
      check(new Set([v.author,v.reviewer,v.approver]).size===3 && Number.isFinite(Date.parse(v.at)));
      check(v.correctionId===null || [v.correctionId,v.previous,v.correctionReason].every(isText));
    }
  }
  function evidence(v) {
    const box=el("details",null,
      el("summary",null,[v.document,v.edition,text("linkPage")+" "+v.page,v.correctionId].filter(Boolean).join(" · ")),
      el("p",null,v.propertyId+" · "+v.decisionId),
      el("p",null,[v.author,v.reviewer,v.approver].join(" → ")+" · "+v.at),
      el("p",null,v.reason),el("code",null,"SHA-256 "+v.sha256));
    if (v.correctionId) box.append(el("p",null,v.correctionId+" · "+v.previous+" → "+v.value+" · "+[v.previousSource,v.correctionDate,v.correctionReason].filter(Boolean).join(" · ")));
    return box;
  }
  function register(data) {
    const info=data.register, chosen=info.instances.find(r=>r.instanceId===info.activeInstance);
    check(chosen && digest(info.sourceSha256) && info.site.objectId===data.position.objectId &&
      info.site.equipment===chosen.equipment && info.site.asOf===info.asOf && info.site.project===data.project);
    const site=info.site, reasons=[...site.missing,...site.eamDifferences];
    const summary=el("summary",null,[text("instance"),info.asOf,chosen.equipment,chosen.serial].join(" · "));
    return el("details",{id:"instance-log",open:""},summary,
      el("p",null,[site.scope,text("siteState"),text("inspection_"+site.state),site.confirmed].filter(Boolean).join(" · ")),
      el("p",null,site.eligible ? text("eamReady") : text("eamBlocked")+" "+reasons.join(", ")),
      el("ul",null,...info.instances.map(i=>el("li",null,
        [i.instanceId,i.serial,i.from+" — "+(i.until||"…"),i.author,i.reason].join(" · ")))));
  }
  async function open(file) {
    check(file.format===format && digest(file.sha256) && isText(file.payload));
    check(await CaseBook.hash(new TextEncoder().encode(file.payload))===file.sha256);
    const data=JSON.parse(file.payload);
    check(JSON.stringify(data)===file.payload);
    validate(data);
    const p=data.position, close=el("button",{type:"button"},text("previewClose"));
    const title=el("h2",{id:"intake-title"},text("passport")+" · "+p.tag);
    const dialog=el("dialog",{id:"intake-preview","aria-labelledby":"intake-title"},
      el("header",null,title,close),
      el("p",{class:"audit-warning"},text("previewOnly")),
      el("p",null,[data.project,p.package,p.objectId,p.revision,p.classId].join(" · ")),
      el("p",null,"GlobalId "+p.globalId+" · "+text(data.installation ? "previewModel" : "previewPending")),
      ...(data.register ? [register(data)] : []),
      el("div",{class:"table-wrap"},el("table",null,
        el("thead",null,el("tr",null,...["attribute","value","caseRecordRef"].map(k=>el("th",{scope:"col"},text(k))))),
        el("tbody",null,...data.values.map(v=>el("tr",null,el("th",{scope:"row"},v.slot),
          el("td",null,[v.value,v.unit].filter(Boolean).join(" ")),el("td",null,evidence(v))))))),
      ...(data.history.length ? [el("details",{id:"intake-history"},el("summary",null,text("previewHistory")),
        el("ol",null,...data.history.map(e=>el("li",null,
          el("strong",null,[e.at,e.actor,e.action].join(" · ")),
          el("p",null,[e.previous+" → "+e.status,e.reason].join(" · ")),
          el("code",null,e.id+" · "+e.sourceSha256)))))] : []),
      el("details",null,el("summary",null,text("previewHashes")),
        ...(data.origin ? [el("p",null,"Handover · "+data.origin.binding.localProjectId),
          el("p",null,"Audit · "+data.origin.auditProjectId+" · "+data.evidence),
          el("p",null,"3D · "+data.origin.modelProjectId+" · "+data.origin.modelEvidenceSha256),
          el("p",null,[data.origin.snapshot.modelRevision,data.origin.snapshot.position.join(", "),
            data.origin.confirmation.actor,data.origin.confirmation.at,data.origin.snapshotSha256].join(" · "))] : []),
        el("p",null,"Standard · "+data.standardProjectId),
        ...[["E04",data.standard],["E16",data.audit],["E17",data.model]].filter(x=>x[1])
          .map(([name,id])=>el("p",null,el("code",null,name+" · "+id)))));
    dialog.onclose=()=>{dialog.remove();byId("case-open").focus();};
    close.onclick=()=>dialog.close();
    document.body.append(dialog);
    dialog.showModal();
    close.focus();
  }
  return {format,open};
})();
