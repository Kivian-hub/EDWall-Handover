// Read-only training snapshot. An imported review is never a source for issuance.
const summaries = new WeakMap();
const reportPageSize = 50;
let shownReport, reportLanguage, reportGroup = 0, reportStart = 0;

function readinessMetrics(snapshot) {
  const groups = ["readinessData","readinessDocuments","readinessRelations","readinessGeometry","readinessCritical"]
    .map(label => ({label, met:[], missing:[], unknown:[], excluded:[]}));
  const relations = new Set(), concerns = new Map();
  for (const row of snapshot.entries) {
    function record(group, detail, met, reason, subject = "") {
      const applicable = Object.hasOwn(detail,"applicability") ? detail.applicability : "required";
      const state = applicable === "not-applicable" && detail.reason?.trim() ? "excluded"
        : applicable !== "required" ? "unknown" : met ? "met" : "missing";
      const item = {row, detail, subject, reason:state === "missing" ? reason : "report" + state};
      groups[group][state].push(item);
      if (state === "missing" || state === "unknown") {
        if (!concerns.has(row)) concerns.set(row, []);
        concerns.get(row).push(item);
      }
    }
    for (const data of row.properties || []) {
      record(0, data, String(data.value ?? "").trim() !== "", "missingValue", data.attributeId);
    }
    for (const doc of row.documents || []) {
      record(1, doc, ["accepted","approved"].includes(doc.status),
        doc.status === "returned" ? "returnedDocument" : "missingDocument", doc.path);
    }
    for (const link of row.relations || []) {
      if (relations.has(link.relationId)) continue;
      relations.add(link.relationId);
      record(2, link, !!link.decisionId, "missingLinkDecision", link.relationId);
    }
    const model = row.modelApplicability || {};
    record(3, {...model,applicability:model.status}, !!row.bindings?.length, "missingModel");
    for (const issue of row.criticalIssues || []) {
      record(4, issue, issue.met === true || ["met","accepted"].includes(issue.status),
        issue.reviewRequired ? "expiredException" : "openFinding", issue.id);
    }
  }
  for (const group of groups) group.items = [...group.missing,...group.unknown,...group.excluded,...group.met];
  return {groups,concerns};
}

function reportReason({detail,subject,reason}) {
  const parts = [trainingLabel(subject), text(reason), trainingLabel(detail.reason)];
  if (reason !== "reportmet" && reason !== "reportexcluded") {
    parts.push(text("responsible") + " · " + (detail.owner || text("hubUnknown")),
      text("reviewDue") + " · " + (detail.dueAt ? reviewTime(detail.dueAt) : text("hubUnknown")));
  }
  if (detail.author) parts.push(text("exceptionAuthor") + " · " + trainingLabel(detail.author));
  if (detail.expires) parts.push(text("exceptionExpiry") + " · " + reviewTime(detail.expires));
  if (detail.reviewRequired && activeSnapshot().decisionReviewAt)
    parts.push(text("reviewRequired") + " " + reviewTime(activeSnapshot().decisionReviewAt));
  return parts.filter(Boolean).join("\n");
}

function reportObject(row) {
  return [row.tag,row.objectId,row.objectRevision].join(" · ");
}

function groupResult(group) {
  const required = group.met.length + group.missing.length;
  if (!group.items.length) return text("noRequirements");
  if (!required && !group.unknown.length) return text("notApplicable");
  const amount = group.met.length + " / " + required;
  const items = [group.unknown.length ? text("knownOnly") + " " + amount : amount];
  for (const name of ["missing","unknown","excluded"]) {
    if (group[name].length) items.push(text("count" + name) + " " + group[name].length);
  }
  return items.join(" · ");
}

function showReportGroup(groupIndex, start = 0) {
  const {groups} = summaries.get(activeSnapshot());
  reportGroup = groupIndex;
  reportStart = start;
  for (const button of byId("readiness-rows").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(Number(button.dataset.group) === groupIndex));
  }
  const group = groups[groupIndex];
  const end = Math.min(start + reportPageSize, group.items.length);
  byId("readiness-detail").hidden = !end;
  byId("readiness-detail-title").textContent = text(group.label) + " · " + (start + 1) + "–" + end + " / " + group.items.length;
  byId("readiness-items").replaceChildren(...group.items.slice(start,end).map((item,index) =>
    el("li", null, el("a", {href:addressFor(item.row),"data-position":start+index}, reportObject(item.row)),
      el("p", null, reportReason(item)))));
  byId("readiness-prev").hidden = !start;
  byId("readiness-next").hidden = end === group.items.length;
}
function focusReportGroup(group, start) {
  showReportGroup(group,start);
  byId("readiness-detail-title").focus();
}
function initializeReport() {
  byId("readiness-prev").onclick = () => focusReportGroup(reportGroup, reportStart - reportPageSize);
  byId("readiness-next").onclick = () => focusReportGroup(reportGroup, reportStart + reportPageSize);
  byId("readiness-save").onclick = saveReadiness;
}

function renderReadiness(snapshot) {
  const language = byId("language").value;
  if (shownReport === snapshot && language === reportLanguage) return;
  if (!summaries.has(snapshot)) summaries.set(snapshot, readinessMetrics(snapshot));
  const {groups} = summaries.get(snapshot);
  byId("readiness-rows").replaceChildren(...groups.map((group,i) => {
    const label = text(group.label);
    const button = el("button", {type:"button","data-group":i}, label);
    button.onclick = () => focusReportGroup(i,0);
    const warn = group.missing.length || group.unknown.length;
    return el("tr", null, el("td", null, group.items.length ? button : label),
      el("td", {class:warn ? "attention" : ""}, groupResult(group)));
  }));
  if (shownReport !== snapshot) {
    const first = groups.findIndex(group => group.missing.length || group.unknown.length);
    reportGroup = first < 0 ? Math.max(0,groups.findIndex(group => group.items.length)) : first;
    reportStart = 0;
  }
  shownReport = snapshot;
  reportLanguage = language;
  showReportGroup(reportGroup,reportStart);
  const excluded = groups.flatMap(group => group.excluded);
  byId("readiness-excluded").replaceChildren(...(excluded.length
    ? excluded.map(item => el("li", null,
      el("a", { href: addressFor(item.row) }, reportObject(item.row)),
      " — " + trainingLabel(item.detail.reason)))
    : [el("li", null, text("readinessEmpty"))]));
  const latest = snapshot.decisions?.at(-1);
  const state = text(({accepted:"accepted", partial:"partiallyAccepted",
    conditional:"conditionallyAccepted"})[latest?.status] || "noDecision");
  byId("readiness-stamp").textContent = trainingLabel(snapshot.projectId) + " · " + editionLabel(snapshot.revision) + " · " + snapshot.effectiveOn + " · " + state;
  const source = snapshot.sources?.find(item => item.flow === "E04");
  byId("readiness-context").textContent = text("readinessProfile") + ": "
    + (source ? sourceTitle(source) + " · " + editionLabel(source.revision) : "—")
    + " · " + text("readinessDecision") + ": " + (latest ? trainingLabel(latest.decisionId) + " · " + state : text("noDecision"));
}

// A static copy with no scripts, actions, current tab addresses or review data.
function saveReadiness() {
  if (byId("training").hidden) return;
  const snapshot = activeSnapshot();
  const {groups} = summaries.get(snapshot);
  const page = document.implementation.createHTMLDocument(text("readinessTitle"));
  page.documentElement.lang = reportLanguage;
  page.head.prepend(el("meta",{charset:"utf-8"}),el("meta",{"http-equiv":"Content-Security-Policy",
    content:"default-src 'none'; style-src 'unsafe-inline'"}));
  page.head.append(el("meta",{name:"viewport",content:"width=device-width, initial-scale=1"}),
    el("style",null,
      "body{max-width:55rem;margin:auto;padding:1rem;overflow-wrap:anywhere;font:1rem/1.45 system-ui;color:#142331}"+
      "h1{font-size:1.5rem}h2{font-size:1.15rem}h1,h2,h3{break-after:avoid}"+
      "table{width:100%;table-layout:fixed;border-collapse:collapse}th,td{vertical-align:top;text-align:left;padding:.5rem;border:1px solid #81929d}"+
      "thead{display:table-header-group}tr,li{break-inside:avoid}td{white-space:pre-line}th{background:#edf3f5}"+
      "@page{size:A4;margin:17mm 14mm;@bottom-center{content:counter(page) ' / ' counter(pages)}}"+
      "@media print{body{padding:0;font-size:10pt}}"));
  const stamp = byId("readiness-stamp").textContent;
  page.body.append(el("h1",null,text("readinessTitle")),el("p",null,stamp),
    el("p",null,byId("readiness-context").textContent),el("p",null,text("readinessBasis")));
  function table(title,left,right,rows) {
    const body = el("tbody");
    for (const pair of rows) body.append(el("tr",null,el("td",null,pair[0]),el("td",null,pair[1])));
    return el("table",null,el("thead",null,
      el("tr",null,el("th",{colspan:"2"},title + " · " + editionLabel(snapshot.revision))),
      el("tr",null,el("th",null,left),el("th",null,right))),body);
  }
  page.body.append(table(text("readinessTitle"),text("readinessGroup"),text("readinessMet"),
    groups.map(g => [text(g.label),groupResult(g)])));
  for (const group of groups) if (group.items.length) {
    page.body.append(el("h2",null,text(group.label)),table(text(group.label),text("reportSource"),text("helpReason"),
      group.items.map(item => [reportObject(item.row),reportReason(item)])));
  }
  page.body.append(el("h2",null,text("inputs")),el("ul",null,...sourceNodes(snapshot.sources)));
  const file = new Blob(["<!doctype html>",page.documentElement.outerHTML],{type:"text/html;charset=utf-8"});
  const url = URL.createObjectURL(file);
  const link = el("a",{href:url,download:reportLanguage === "ru" ? "Готовность к выдаче.html" : "Issuance readiness.html"});
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url),30000);
}
