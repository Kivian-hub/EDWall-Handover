// A local operator can record a review, never an authenticated server decision.
// Replay the entire journal on load. Files from another project cannot mutate a case.
const CaseBook = (() => {
  const reviewFormat = "edwall.audit.review.v1";
  const archiveFormat = "edwall.handover.case.v1";
  const bytes = value => new TextEncoder().encode(JSON.stringify(value));
  const fileLimit = 8 * 1024 * 1024, archiveLimit = 48 * 1024 * 1024;
  const decisions = ["accepted", "partial", "conditional", "rejected"];
  function requireThat(value, message = "caseInvalid") {
    if (!value) throw new Error(message);
  }
  function exact(value, fields) {
    requireThat(value && typeof value === "object" && !Array.isArray(value) &&
      Object.keys(value).length === fields.length && fields.every(name => Object.hasOwn(value, name)));
  }
  function string(value, length = 512, empty = false) {
    requireThat(typeof value === "string" && value.length <= length && (empty || value.trim()) &&
      !/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f\uD800-\uDFFF]/u.test(value));
    return value;
  }
  function timestamp(value) {
    requireThat(typeof value === "string" &&
      /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)$/.test(value) &&
      Number.isFinite(Date.parse(value)) && new Date(value.slice(0,10)).toISOString().slice(0,10) === value.slice(0,10));
  }
  async function hash(raw) {
    const input = raw instanceof Uint8Array ? raw : bytes(raw);
    const digest = await crypto.subtle.digest("SHA-256", input);
    return [...new Uint8Array(digest)].map(v => v.toString(16).padStart(2,"0")).join("");
  }
  function items(values, max = 10000) {
    requireThat(Array.isArray(values) && values.length > 0 && values.length <= max);
  }
  function fromReview(data) {
    exact(data, ["format","project","revision","standard","stage","issuedAt","decision","reason","reviewer","values",
      ...(Object.hasOwn(data,"documentLinks") ? ["documentLinks"] : [])]);
    requireThat(data.format === reviewFormat && data.decision === "reviewed");
    for (const name of ["project","revision","standard","stage","reviewer"]) string(data[name]);
    string(data.reason,4096);
    timestamp(data.issuedAt);
    items(data.values);
    requireThat(bytes(data).length <= fileLimit, "caseSize");
    const rows = new Map();
    for (const entry of data.values) {
      exact(entry, ["tag","classId","property","value","unit","source","sheet","cell"]);
      for (const name of ["tag","classId","property","source","cell"]) string(entry[name]);
      string(entry.value,4096);
      string(entry.unit,512,true);
      string(entry.sheet,512,true);
      if (!rows.has(entry.tag)) rows.set(entry.tag, {
        tag:entry.tag, classId:entry.classId, attributes:new Map(), properties:[], unresolved:false
      });
      const row = rows.get(entry.tag);
      requireThat(row.classId === entry.classId, "caseConflict");
      const prior = row.attributes.get(entry.property);
      requireThat(!prior || prior.value === entry.value && prior.unit === entry.unit, "caseConflict");
      row.attributes.set(entry.property,entry);
      row.properties.push(entry);
    }
    return rows;
  }
  function fromSample(source, snapshots, metrics) {
    exact(source, ["format","project","revision","sources"]);
    const data = snapshots.find(row => row.projectId === source.project && row.revision === source.revision);
    requireThat(data && JSON.stringify(data.sources) === JSON.stringify(source.sources));
    const problems = metrics(data).concerns;
    const rows = new Map();
    for (const row of data.entries) {
      requireThat(!rows.has(row.tag), "caseConflict");
      rows.set(row.tag,{tag:row.tag,classId:row.classId,objectId:row.objectId,
        revision:row.objectRevision,bindings:row.bindings,applicability:row.modelApplicability,
        unresolved:problems.has(row),properties:row.properties.map(field => ({
          property:field.attributeId, value:String(field.value ?? ""), unit:field.unit ?? "",
          source:field.evidenceId, sheet:"", cell:field.decisionId || ""
        })), related:row.relations.map(link => link.tag)});
    }
    return rows;
  }
  function sample(snapshot) {
    return {format:"edwall.handover.sample.v1", project:snapshot.projectId,
      revision:snapshot.revision, sources:snapshot.sources};
  }
  function decode(data) {
    return Uint8Array.from(atob(data), c => c.charCodeAt(0));
  }
  function encode(raw) {
    let binary = "";
    for (let at=0; at<raw.length; at+=8192) binary += String.fromCharCode(...raw.subarray(at,at+8192));
    return btoa(binary);
  }
  function documentName(name) {
    string(name,160);
    requireThat(!/[/\\:<>|"?*\r\n\u202a-\u202e\u2066-\u2069]/u.test(name) &&
      /\.(?:pdf|txt|csv|xlsx|docx|png|jpe?g)$/i.test(name), "caseFileType");
  }
  async function attachment(file) {
    documentName(file.name);
    requireThat(file.size > 0 && file.size <= fileLimit,"caseSize");
    const raw = new Uint8Array(await file.arrayBuffer());
    return {name:file.name,sha256:await hash(raw),body:encode(raw)};
  }
  async function start(source, snapshots, metrics) {
    const rows = source.format === "edwall.handover.sample.v1" ?
      fromSample(source,snapshots,metrics) : fromReview(source);
    for (const row of rows.values()) {
      row.documents = new Map();
      row.findings = new Map();
      row.history = [];
      row.gaps = [];
      row.state = "pending";
    }
    const project=source.format===reviewFormat ? source.project :
      trainingLabels.get(source.project)?.[0] || source.project;
    const links=Object.hasOwn(source,"documentLinks") ?
      await RegisterBridge.open(source.documentLinks,rows,project) : EDWallLinks.empty(project);
    return {rows,source,links,rules:new Map(),identity:await hash(source),events:[],issues:[],volume:0,
      sourceBytes:bytes(source).length};
  }
  const eligible = row => row.state === "approved" && !row.unresolved && !row.findings.size && !row.gaps.length;
  function number(value) {
    if (typeof value!=="string" || !/^[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)$/.test(value)) return NaN;
    const parsed=Number(value.replace(",","."));
    return Number.isFinite(parsed) ? parsed : NaN;
  }
  function checkRule(rule,row) {
    if (rule.kind==="file") return row.documents.has(rule.property) ? "" : "caseNoFile";
    const fact=row.properties.find(f=>f.property===rule.property);
    if (!fact || !fact.value.trim()) return "caseMissing";
    if (rule.unit && fact.unit!==rule.unit) return "caseWrongUnit";
    if (rule.allowed && !rule.allowed.split("\n").includes(fact.value)) return "caseChoice";
    if (!rule.lower && !rule.upper) return "";
    const value=number(fact.value);
    if (!Number.isFinite(value)) return "caseNumber";
    return (rule.lower && value<number(rule.lower)) || (rule.upper && value>number(rule.upper))
      ? "caseOutside" : "";
  }
  function applies(book,rule,row) {
    return rule.kind==="file" ? row.tag===rule.tag : row.classId===book.rows.get(rule.tag).classId;
  }
  function inspect(book,row) {
    row.gaps=[];
    for (const [id,rule] of book.rules) {
      if (!applies(book,rule,row)) continue;
      const key=checkRule(rule,row);
      if (key) row.gaps.push({id,key});
    }
  }
  function changeRule(book,event) {
    const id=book.events.length+1;
    let rule;
    if (event.action==="require") {
      requireThat(book.rows.has(event.tag) && ["file","property"].includes(event.kind));
      string(event.property);
      string(event.unit,512,true);
      string(event.allowed,2048,true);
      for (const bound of [event.lower,event.upper]) {
        string(bound,64,true);
        requireThat(!bound || Number.isFinite(number(bound)),"caseRangeError");
      }
      requireThat(!event.lower || !event.upper || number(event.lower)<=number(event.upper),"caseRangeError");
      if (event.kind==="file") {
        documentName(event.property);
        requireThat(!event.unit && !event.allowed && !event.lower && !event.upper);
      }
      requireThat(book.rules.size<100 && book.rows.size*(book.rules.size+1)<=100000,"caseSize");
      requireThat(![...book.rules.values()].some(other=>other.kind===event.kind &&
        applies(book,other,book.rows.get(event.tag)) && other.property===event.property),"caseDuplicateRule");
      rule=event;
      book.rules.set(id,rule);
    } else {
      rule=book.rules.get(event.rule);
      requireThat(rule,"caseNotOpen");
      book.rules.delete(event.rule);
    }
    for (const row of book.rows.values()) {
      if (!applies(book,rule,row)) continue;
      inspect(book,row);
      if (row.state==="approved") row.state="pending";
      row.history.push(id);
    }
  }
  const current = book => book.issues.at(-1);
  function checkedRecipient(issue, name) {
    const recipient = issue.recipients.get(name);
    requireThat(recipient && !issue.withdrawn && !recipient.decision, "caseNotOpen");
    return recipient;
  }
  function checkIssue(book,event) {
    items(event.tags);items(event.names,50);
    const scope = new Set(event.tags), recipients = new Set(event.names);
    requireThat(scope.size === event.tags.length && recipients.size === event.names.length,"caseDuplicate");
    for (const value of recipients) string(value,120);
    for (const tag of scope) {
      const row = book.rows.get(tag);
      requireThat(row && eligible(row), "caseBlocked");
      requireThat(!row.related?.some(item => !scope.has(item)),"caseDependency");
    }
  }
  function addIssue(book,event) {
    checkIssue(book,event);
    const previous = current(book), id = book.issues.length + 1;
    const docs = [], tags = [];
    for (const tag of event.tags) {
      const row = book.rows.get(tag);
      tags.push({tag, approval:row.approval});
      docs.push({tag, name:null, approval:row.approval});
      for (const doc of row.documents.values()) docs.push({tag, name:doc.name, sha256:doc.sha256, doc});
    }
    requireThat(docs.length <= 9500 && book.issues.length < 200 && docs.length * event.names.length +
      book.issues.reduce((n,item) => n + item.docs.length * item.recipients.size,0) <= 200000, "caseSize");
    const recipients = new Map();
    for (const name of event.names) {
      const earlier = !previous?.withdrawn && previous?.recipients.get(name);
      const retained = new Set(earlier ? earlier.documents.filter(d => d.state === "approved").map(d => d.key) : []);
      const documents = docs.map(doc => {
        const key = JSON.stringify([doc.tag,doc.name,doc.sha256 || doc.approval]);
        const kept = retained.has(key);
        return {key, state:kept ? "approved" : "pending", kept};
      });
      recipients.set(name, {state:"pending",documents});
    }
    // Pin links to this edition, not the live case. Old issues without the flag
    // retain their original request digest, including replies already in transit.
    const links=event.includeLinks ? EDWallLinks.select(book.links,event.tags) : null;
    if (links) requireThat(bytes(links).length<=fileLimit,"caseSize");
    return {id,tags,docs,links,recipients,event,withdrawn:false,history:[event]};
  }
  const fields = {
    require:["tag","kind","property","unit","lower","upper","allowed"], remove:["rule"],
    note:["tag"], finding:["tag"], resolve:["tag","finding"], approve:["tag"], return:["tag"],
    links:["added"], attach:["tag","doc"], issue:["tags","names"], withdraw:["issue"], sent:["issue","recipient"],
    seen:["issue","recipient"], received:["issue","recipient"],
    document:["issue","recipient","index","status"], conclude:["issue","recipient","status","expires"]
  };
  async function apply(book,event) {
    requireThat(book.events.length < 100000 && event && typeof event.action==="string" && Object.hasOwn(fields,event.action));
    const action = event.action;
    const versioned=action==="issue" && event.includeLinks===true;
    exact(event,["action","by","at","reason",...fields[action],...(versioned ? ["includeLinks"] : [])]);
    timestamp(event.at);
    string(event.by,120);
    string(event.reason,4096,["attach","sent","seen","received","document"].includes(action));
    const size=bytes(event).length;
    requireThat(book.sourceBytes + size < archiveLimit - 110000, "caseSize");
    if (action==="links") {
      items(event.added,150000);
      const affected=new Set(event.added.map(link=>link.tag));
      requireThat([...affected].every(tag=>book.rows.has(tag)),"caseLinkScope");
      const next=EDWallLinks.validate({...book.links,events:book.links.events.concat(event.added)});
      book.links=next;
      for(const tag of affected) {
        const row=book.rows.get(tag);
        if(row.state==="approved") row.state="pending";
        row.history.push(book.events.length+1);
      }
    } else if (action==="require" || action==="remove") changeRule(book,event);
    else if (action === "issue") {
      book.issues.push(addIssue(book,event));
    } else if (Object.hasOwn(event,"tag")) {
      const row = book.rows.get(event.tag);
      requireThat(row);
      if (action === "finding") row.findings.set(book.events.length+1,event);
      if (action === "resolve") requireThat(row.findings.delete(event.finding),"caseNotOpen");
      if (action === "approve") {
        requireThat(!row.findings.size && !row.unresolved && !row.gaps.length,"caseBlocked");
        row.approval=book.events.length+1;
      }
      if (action === "attach") {
        const doc=event.doc;
        exact(doc,["name","body","sha256"]);
        documentName(doc.name);
        requireThat(typeof doc.body === "string" && doc.body.length <= Math.ceil(fileLimit/3)*4,"caseSize");
        const raw=decode(doc.body);
        requireThat(raw.length > 0 && raw.length <= fileLimit && book.volume+raw.length <= 16*1024*1024,"caseSize");
        requireThat(await hash(raw) === doc.sha256,"caseDamaged");
        requireThat(row.documents.get(doc.name)?.sha256 !== doc.sha256,"caseDuplicate");
        // Same name and bytes share a revision across tags. Do not copy a
        // passport comment into a customer-facing link or conflate a mention
        // from another application with the explicit evidence attachment.
        const versions=new Set(book.links.events.filter(item=>item.document===doc.name &&
          item.id.startsWith("Handover:attachment:") && item.sha256).map(item=>item.sha256));
        versions.add(doc.sha256);
        book.links=EDWallLinks.add(book.links,{
          id:"Handover:attachment:"+book.identity+":"+book.events.length+":"+doc.sha256,
          tag:row.tag, document:doc.name, revision:String([...versions].indexOf(doc.sha256)+1),
          sha256:doc.sha256, origin:"manual", module:"Handover", author:event.by, at:event.at
        });
        row.documents.set(doc.name,doc);
        inspect(book,row);
        book.volume += raw.length;
      }
      if (action !== "note") row.state = action === "approve" ? "approved" : action === "return" ? "returned" : "pending";
      row.history.push(book.events.length+1);
    } else {
      const issue = current(book);
      requireThat(issue && issue.id===event.issue && !issue.withdrawn, "caseNotOpen");
      if (action === "withdraw") issue.withdrawn = true;
      else {
        const party = checkedRecipient(issue,event.recipient);
        if (["sent","seen","received"].includes(action)) {
          const allowed={sent:["pending"],seen:["sent"],received:["sent","seen"]};
          requireThat(allowed[action].includes(party.state),"caseNotOpen");
          party.state=action;
        } else {
          requireThat(party.state==="received","caseNeedReceipt");
          if (action === "document") {
            requireThat(Number.isSafeInteger(event.index) && party.documents[event.index] &&
              ["approved","returned"].includes(event.status));
            if (event.status==="returned") string(event.reason,4096);
            party.documents[event.index]={...party.documents[event.index],state:event.status,kept:false};
          } else {
            requireThat(decisions.includes(event.status));
            if (event.status==="conditional") {
              timestamp(event.expires);
              requireThat(Date.parse(event.expires)>Date.parse(event.at),"caseExpiry");
            } else requireThat(event.expires===null);
            const count=party.documents.filter(d => d.state==="approved").length;
            if (event.status==="accepted") requireThat(count===party.documents.length,"caseAllDocs");
            if (event.status==="partial") requireThat(count>0 && count<party.documents.length,"casePartDocs");
            party.decision=event;
          }
        }
      }
      issue.history.push(event);
    }
    book.events.push(event);
    book.sourceBytes+=size;
  }
  async function save(book) {
    const payload={source:book.source,events:book.events};
    return {format:archiveFormat,payload,sha256:await hash(payload)};
  }
  async function open(data, snapshots, metrics) {
    if (data?.format===reviewFormat) return start(data,snapshots,metrics);
    exact(data,["format","payload","sha256"]);
    requireThat(data.format===archiveFormat);
    exact(data.payload,["source","events"]);
    requireThat(Array.isArray(data.payload.events) && data.payload.events.length<=100000);
    requireThat(await hash(data.payload)===data.sha256,"caseDamaged");
    const book=await start(data.payload.source,snapshots,metrics);
    for (const event of data.payload.events) await apply(book,event);
    return book;
  }
  return {start,sample,checkRule,applies,apply,save,open,reviewFormat,archiveFormat,eligible,hash,attachment,
    decode,bytes,archiveLimit,fileLimit,decisions};
})();
