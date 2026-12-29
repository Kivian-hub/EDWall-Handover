// Portable issue copy. The download contains the selected rows and one recipient.
// Full operator archives are a separate format and never included in a delivery.
const CaseExchange = (() => {
  const requestFormat="edwall.handover.review.v1", replyFormat="edwall.handover.reply.v1";
  const utf8 = value => new TextEncoder().encode(value);
  function check(value, error="caseInvalid") {
    if (!value) throw new Error(error);
  }
  function field(value, max=512) {
    return typeof value==="string" && value.length<=max && !!value.trim() && !/[\0\uD800-\uDFFF]/u.test(value);
  }
  function csv(table) {
    const quote = v => {
      const s=String(v ?? "");
      return '"' + (/^[\s\uFEFF]*[=+@-]/.test(s) ? "'" : "") + s.replaceAll('"','""') + '"';
    };
    return "\uFEFF"+table.map(row => row.map(quote).join(",")).join("\r\n")+"\r\n";
  }
  function revision(source) {
    return source.format===CaseBook.reviewFormat ? source.revision : source.revision.replace(/^AU-/,"");
  }
  function register(book, tags) {
    const lines=[["Tag","Class","Revision","Property","Value","Unit","Source","Sheet","Cell","Local review"]];
    for (const tag of tags) {
      const row=book.rows.get(tag);
      for (const fact of row.properties.length ? row.properties : [{}]) {
        lines.push([row.tag,row.classId,revision(book.source),fact.property,fact.value,fact.unit,
          fact.source,fact.sheet,fact.cell,row.state]);
      }
    }
    return csv(lines);
  }
  // Store already compressed evidence without re-encoding or fetching a ZIP library.
  const crcTable=Uint32Array.from({length:256}, (_,i) => {
    for (let n=0;n<8;n++) i=(i>>>1)^((i&1) ? 0xedb88320 : 0);
    return i;
  });
  function crc32(bytes) {
    let result=0xffffffff;
    for (const b of bytes) result=(result>>>8)^crcTable[(result^b)&255];
    return (result^0xffffffff)>>>0;
  }
  function zip(entries) {
    const files=[], index=[];
    let offset=0, length=0;
    for (const [name,raw] of entries) {
      const filename=utf8(name), crc=crc32(raw);
      const local=new Uint8Array(30), info=new DataView(local.buffer);
      info.setUint32(0,0x04034b50,true);
      info.setUint16(4,20,true);
      info.setUint16(6,0x0800,true);
      info.setUint16(12,33,true);
      info.setUint32(14,crc,true);
      info.setUint32(18,raw.length,true);
      info.setUint32(22,raw.length,true);
      info.setUint16(26,filename.length,true);
      const central=new Uint8Array(46), record=new DataView(central.buffer);
      record.setUint32(0,0x02014b50,true);
      record.setUint16(4,20,true);
      central.set(local.subarray(4,30),6);
      record.setUint32(42,offset,true);
      files.push(local,filename,raw);
      index.push(central,filename);
      offset+=local.length+filename.length+raw.length;
      length+=central.length+filename.length;
    }
    const end=new Uint8Array(22), tail=new DataView(end.buffer);
    tail.setUint32(0,0x06054b50,true);
    tail.setUint16(8,entries.length,true);
    tail.setUint16(10,entries.length,true);
    tail.setUint32(12,length,true);
    tail.setUint32(16,offset,true);
    return new Blob([...files,...index,end],{type:"application/zip"});
  }
  function fileName(item,index) {
    return "evidence/"+String(index+1).padStart(4,"0")+"."+item.name.split(".").at(-1).toLowerCase();
  }
  function modelInfo(row) {
    const info=[el("p",null,[text("object"),row.objectId,text("revision"),row.revision].join(" · "))];
    for (const b of row.bindings || []) info.push(el("p",null,[text("element"),b.elementId,
      text("modelRevision"),b.modelRevision,text("evidence"),b.evidenceId].join(" · ")));
    if (row.applicability?.status==="not-applicable") {
      info.push(el("p",null,text("modelNotApplicable")+" · "+trainingLabel(row.applicability.reason)));
    }
    return info;
  }
  async function request(book,issue,recipient) {
    const docs=issue.docs.map((item,index) => ({
      tag:item.tag,name:item.name,
      file:item.name ? fileName(item,index) : "index.html",
      sha256:item.sha256 || null
    }));
    const project=book.source.format===CaseBook.reviewFormat ? book.source.project :
      trainingLabels.get(book.source.project)?.[0] || book.source.project;
    const payload={project,revision:revision(book.source),edition:issue.id,
      source:book.identity,at:issue.event.at,by:issue.event.by,reason:issue.event.reason,recipient,docs};
    if(issue.links?.events.length) payload.documentLinks=await EDWallLinks.seal(issue.links);
    return {format:requestFormat,payload,sha256:await CaseBook.hash(payload)};
  }
  function html(book,issue,recipient,requestData) {
    const page=document.implementation.createHTMLDocument(text("caseTitle"));
    page.documentElement.lang=byId("language").value;
    page.head.prepend(el("meta",{charset:"utf-8"}),el("meta",{"http-equiv":"Content-Security-Policy",
      content:"default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"}));
    page.head.append(el("meta",{name:"viewport",content:"width=device-width,initial-scale=1"}),
      el("style",null,"body{margin:2rem auto;padding:0 1rem;max-width:65rem;color:#172d28;font:16px/1.48 system-ui;overflow-wrap:anywhere}"+
        "h2,h3{break-after:avoid}table{border-collapse:collapse;width:100%;table-layout:fixed}tr{break-inside:avoid}"+
        "td,th{border:1px solid #879c95;padding:.45rem;vertical-align:top;text-align:left;white-space:pre-wrap}"+
        "th{background:#e8f1ed}a{color:#005d50}@media print{body{font-size:10pt}section{break-before:page}}"));
    const source=book.source;
    const display=value=>source.format===CaseBook.reviewFormat ? value : trainingLabel(value);
    const title=display(source.project);
    const head=(tag,detail) => el("p",null,el("strong",null,tag+" · "),detail);
    page.body.append(el("h1",null,title+" · "+text("caseIssueNo")+" "+issue.id),
      head(text("revision"),revision(source)),head(text("caseRecipient"),recipient),
      head(text("caseIssueReason"),issue.event.reason),head(text("caseOperator"),issue.event.by+" · "+reviewTime(issue.event.at)),
      head(text("caseSources"),book.identity),el("p",null,text("caseReturnFile")),el("p",null,text("caseScope")),
      el("p",null,text("caseProtected")));
    if (source.format===CaseBook.reviewFormat) page.body.append(
      head(text("caseStandard"),source.standard),head(text("caseStage"),source.stage),
      head(text("caseReviewer"),source.reviewer+" · "+reviewTime(source.issuedAt)),
      head(text("caseBasis"),source.reason));
    else page.body.append(el("p",null,text("caseSample")));
    const contents=el("ul"), sections=[];
    let n=0;
    const references=RegisterBridge.byTag(issue.links);
    const grouped=new Map();
    for (const file of requestData.payload.docs) {
      if (!grouped.has(file.tag)) grouped.set(file.tag,[]);
      if (file.name) grouped.get(file.tag).push(file);
    }
    for (const {tag,approval} of issue.tags) {
      const row=book.rows.get(tag),event=book.events[approval-1];
      const id="record-"+(++n);
      contents.append(el("li",null,el("a",{href:"#"+id},tag+" · "+display(row.classId))));
      const section=el("section",{id},el("h2",null,text("passport")+" · "+tag),
        head(text("class"),display(row.classId)), head(text("caseApproved"),event.by+" · "+reviewTime(event.at)+" · "+event.reason));
      if (row.objectId) section.append(...modelInfo(row));
      if (row.related?.length) section.append(head(text("caseRelated"),row.related.join(", ")));
      const tbody=el("tbody");
      for (const fact of row.properties) tbody.append(el("tr",null,el("td",null,display(fact.property)),
        el("td",null,[fact.value,fact.unit].filter(Boolean).join(" ")),el("td",null,[fact.source,fact.sheet,fact.cell].filter(Boolean).join(" · "))));
      if (row.properties.length) section.append(el("table",null,el("thead",null,el("tr",null,
        ...["attribute","value","caseRecordRef"].map(label=>el("th",null,text(label))))),tbody));
      for (const entry of grouped.get(tag)) section.append(el("p",null,el("a",{href:entry.file,download:""},entry.name)," · ",entry.sha256));
      const links=references.get(tag);
      if(links?.length) section.append(RegisterBridge.list(links));
      sections.push(section);
    }
    page.body.append(el("h2",null,text("caseExported")+" · "+n),contents,...sections);
    return utf8("<!doctype html>"+page.documentElement.outerHTML);
  }
  async function delivery(book,issue,recipient) {
    check(!issue.withdrawn && issue.recipients.has(recipient),"caseNotOpen");
    const req=await request(book,issue,recipient);
    const entries=[["index.html",html(book,issue,recipient,req)],["review.json",CaseBook.bytes(req)]];
    for (const [index,item] of issue.docs.entries()) {
      if (item.doc) entries.push([fileName(item,index),CaseBook.decode(item.doc.body)]);
    }
    if(req.payload.documentLinks) entries.push(["Document-links.json",CaseBook.bytes(req.payload.documentLinks)]);
    const hashes=[];
    for (const [name,raw] of entries) hashes.push(await CaseBook.hash(raw)+"  "+name);
    entries.push(["SHA256SUMS.txt",utf8(hashes.join("\n")+"\n")]);
    return zip(entries);
  }
  async function validateRequest(data) {
    const p=data?.payload;
    check(data?.format===requestFormat && p && data.sha256===await CaseBook.hash(p),"caseDamaged");
    check(Number.isSafeInteger(p.edition) && p.edition>0 && field(p.project) && field(p.revision) &&
      field(p.recipient,120) && field(p.reason,4096) && field(p.by,120) && field(p.at,64) &&
      Array.isArray(p.docs) && p.docs.length>0 && p.docs.length<=20000);
    for (const d of p.docs) check(field(d.tag) && (d.name===null || field(d.name,160)) && field(d.file));
    if(Object.hasOwn(p,"documentLinks"))
      await RegisterBridge.open(p.documentLinks,new Set(p.docs.map(item=>item.tag)),p.project);
    return data;
  }
  async function reply(data,by,status,reason,docs,expires=null) {
    check(field(by,120),"caseAuthorNeeded");
    check(["received",...CaseBook.decisions].includes(status));
    if (status==="conditional") check(typeof expires==="string" && Date.parse(expires)>Date.now(),"caseExpiry");
    else check(expires===null);
    check(status==="received" || field(reason,4096),"caseReasonNeeded");
    check(docs.length===data.payload.docs.length && docs.every(d=>["pending","approved","returned"].includes(d)));
    const count=docs.filter(d=>d==="approved").length;
    if (status==="accepted") check(count===docs.length,"caseAllDocs");
    if (status==="partial") check(count>0 && count<docs.length,"casePartDocs");
    const payload={package:data.sha256,recipient:data.payload.recipient,by,status,reason,expires,
      docs:status==="received" ? [] : docs,at:new Date().toISOString()};
    return {format:replyFormat,payload,sha256:await CaseBook.hash(payload)};
  }
  async function merge(book,issue,recipient,value) {
    const p=value?.payload;
    check(value?.format===replyFormat && p && value.sha256===await CaseBook.hash(p),"caseDamaged");
    check(issue===book.issues.at(-1) && !issue.withdrawn && recipient===p.recipient &&
      p.package===(await request(book,issue,recipient)).sha256,"caseWrongReply");
    const state=issue.recipients.get(recipient);
    check(!state.decision && ["sent","seen","received"].includes(state.state), "caseWrongReply");
    check(Array.isArray(p.docs) && (p.status==="received" ? !p.docs.length && state.state!=="received"
      : CaseBook.decisions.includes(p.status) && p.docs.length===issue.docs.length),"caseWrongReply");
    const candidate=await CaseBook.open(await CaseBook.save(book),snapshots,readinessMetrics);
    const enter=(action,detail={})=>CaseBook.apply(candidate,{action,issue:issue.id,recipient,
      by:p.by,at:p.at,reason:p.reason,...detail});
    if (state.state!=="received") await enter("received");
    if (p.status!=="received") {
      for (const [index,status] of p.docs.entries()) {
        if (status!=="pending") await enter("document",{index,status});
      }
      await enter("conclude",{status:p.status,expires:p.expires});
    }
    return candidate;
  }
  return {request,requestFormat, replyFormat, revision, modelInfo, csv, register, delivery, validateRequest, reply, merge};
})();
