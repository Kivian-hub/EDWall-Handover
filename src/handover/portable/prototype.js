const snapshots = JSON.parse(document.getElementById("snapshot-data").textContent);
const byId = id => document.getElementById(id);
const text = key => messages[byId("language").value][key];
const escape = value => String(value).replace(/[&<>"']/g, char => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[char]);
const code = value => "<code>" + escape(value) + "</code>";
const activeSnapshot = () => snapshots[Number(byId("snapshot").value)];
const key = row => JSON.stringify([row.objectId, row.objectRevision]);
const print = () => window.print();

function option(value, label) {
  return new Option(label, value);
}

function defaultEntry(entries) {
  return entries.find(entry => entry.properties.length) ?? entries[0];
}

function filteredEntries() {
  const search = byId("search").value.trim().toLowerCase();
  const classId = byId("class").value;
  return activeSnapshot().entries.filter(row => (!classId || classId === row.classId)
    && [row.tag, row.objectId].some(value => value.toLowerCase().includes(search)));
}

function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  if (attrs) {
    for (const [name, value] of Object.entries(attrs)) {
      if (name === "class") node.className = value;
      else if (value !== undefined && value !== null && value !== false) node.setAttribute(name, value === true ? "" : String(value));
    }
  }
  for (const child of children) {
    if (child === undefined || child === null || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

const codeNode = value => el("code", null, value);

function sourceNodes(sources) {
  return sources.map(source => el("li", null,
    codeNode(source.flow), " · ", codeNode(source.packageId), " · ", codeNode(source.revision),
    el("br"), codeNode(source.sha256)));
}

function sectionNode(label, content) {
  return el("section", null, el("h3", null, text(label)), content);
}

function evidenceNode(row) {
  const nodes = [];
  if (row.decisionId) nodes.push(text("decision") + " ", codeNode(row.decisionId), " · ");
  nodes.push(text("evidence") + " ", codeNode(row.evidenceId));
  return el("span", { class: "decision" }, ...nodes);
}

function propertiesNode(rows) {
  if (!rows.length) return el("p", { class: "muted" }, text("noFacts"));
  const body = rows.map(row => el("tr", null,
    el("td", null, codeNode(row.attributeId)),
    el("td", null, codeNode([row.value, row.unit].filter(Boolean).join(" ")), evidenceNode(row))));
  return el("div", { class: "table-wrap" },
    el("table", null,
      el("thead", null, el("tr", null,
        el("th", { scope: "col" }, text("attribute")),
        el("th", { scope: "col" }, text("value")))),
      el("tbody", null, ...body)));
}

function recordListNode(rows, renderItem, emptyLabel) {
  if (!rows.length) return el("p", { class: "muted" }, text(emptyLabel));
  return el("ul", { class: "records" }, ...rows.map((row, index) => el("li", null, ...[].concat(renderItem(row, index)))));
}

function passportDecisionsNode(snapshot, row) {
  const decisions = (snapshot.decisions ?? []).filter(entry =>
    entry.selected.some(selected => JSON.stringify(selected) === key(row)));
  if (!decisions.length) return null;
  const entries = recordListNode(decisions, entry => {
    const label = { accepted: "accepted", partial: "partiallyAccepted", conditional: "conditionallyAccepted" }[entry.status];
    const exception = entry.exception;
    const nodes = [el("strong", null, text(label)), " · ", codeNode(entry.decisionId), " · ", codeNode(entry.at)];
    if (exception) {
      nodes.push(
        el("p", null, text("decisionBasis") + " " + exception.reason),
        el("span", { class: "decision" },
          text("exceptionPolicy") + " ", codeNode(exception.policy),
          " · " + text("exceptionAuthor") + " ", codeNode(exception.author),
          " · " + text("exceptionExpiry") + " ", codeNode(exception.expires)));
    } else {
      nodes.push(el("p", null, text("syntheticDecisionBasis")));
    }
    if (entry.reviewRequired) {
      nodes.push(el("p", { class: "stamp" }, text("reviewRequired") + " · ", codeNode(snapshot.decisionReviewAt)));
    }
    return nodes;
  }, "select");
  return sectionNode("decisionHistory", entries);
}

function renderPassport(row) {
  const snapshot = activeSnapshot();
  const passport = byId("passport");
  if (!row) {
    passport.replaceChildren(el("h2", { id: "passport-title" }, text("passport")), el("p", null, text("select")));
    return;
  }
  const sheetFields = {
    project: snapshot.projectId, snapshot: snapshot.revision + " · " + snapshot.effectiveOn,
    tag: row.tag, class: row.classId, object: row.objectId, revision: row.objectRevision,
  };
  const facts = Object.entries(sheetFields).map(([field, value]) =>
    el("div", null, el("dt", null, text(field)), el("dd", null, codeNode(value))));
  const links = recordListNode(row.relations, (link, index) => {
    const btn = el("button", { class: "related", "data-link": index },
      codeNode(link.tag), " · ", codeNode(link.objectId), " · ", codeNode(link.objectRevision));
    btn.addEventListener("click", () => {
      byId("search").value = "";
      byId("class").value = "";
      selectedKey = key(row.relations[index]);
      render();
      byId("passport-title").focus();
    });
    return [btn, " " + text(link.direction === "incoming" ? "in" : "out") + " · ",
      codeNode(link.relationTypeId), " · ", codeNode(link.relationId), evidenceNode(link)];
  }, "noLinks");
  const applicability = row.modelApplicability;
  const model = applicability?.status === "not-applicable"
    ? el("div", null,
      el("p", null, el("strong", null, text("modelNotApplicable"))),
      el("p", null, text("modelReason") + " " + applicability.reason))
    : recordListNode(row.bindings, binding => [
      text("element") + " ", codeNode(binding.elementId),
      " · " + text("modelRevision") + " ", codeNode(binding.modelRevision),
      evidenceNode(binding)], "noModel");
  const heading = text(row.properties.length || row.bindings.length ? "passport" : "record");
  const printBtn = el("button", { class: "primary print-command", id: "print" }, text("print"));
  printBtn.addEventListener("click", print);
  const children = [
    el("div", { class: "print-only" }, el("strong", null, "EDWall Handover"), el("p", { class: "stamp" }, text("syntheticOnly"))),
    el("div", { class: "sheet-heading" }, el("h2", { id: "passport-title", tabindex: "-1" }, heading), printBtn),
    el("section", null, el("dl", { class: "facts" }, ...facts)),
    sectionNode("facts", propertiesNode(row.properties)),
    sectionNode("links", links),
    sectionNode("model", model),
  ];
  const decisionsNode = passportDecisionsNode(snapshot, row);
  if (decisionsNode) children.push(decisionsNode);
  children.push(sectionNode("inputs", el("ul", { class: "records" }, ...sourceNodes(snapshot.sources))));
  passport.replaceChildren(...children);
}

function readinessMetrics(snapshot) {
  const entries = snapshot.entries || [];
  const attributes = entries.flatMap(row => row.properties || []);
  const documents = entries.flatMap(row => row.documents || []);
  const relations = new Map();
  for (const row of entries) for (const relation of row.relations || []) {
    if (!relations.has(relation.relationId)) relations.set(relation.relationId, relation);
  }
  const relationsList = [...relations.values()];
  const geometry = entries.filter(row => row.modelApplicability?.status === "required");
  const critical = entries.flatMap(row => row.criticalIssues || []);
  const filled = value => value !== undefined && value !== null && String(value).trim() !== "";
  return [
    {label: "readinessData", met: attributes.filter(row => filled(row.value)).length, total: attributes.length},
    {label: "readinessDocuments", met: documents.filter(row => row.decisionId || row.evidenceId || row.status === "accepted").length, total: documents.length},
    {label: "readinessRelations", met: relationsList.filter(row => row.decisionId).length, total: relationsList.length},
    {label: "readinessGeometry", met: geometry.filter(row => (row.bindings || []).length > 0).length, total: geometry.length},
    {label: "readinessCritical", met: critical.filter(row => row.met === true || row.status === "met" || row.status === "accepted").length, total: critical.length},
  ];
}

function renderReadiness(snapshot) {
  const metrics = readinessMetrics(snapshot);
  byId("readiness-rows").replaceChildren(...metrics.map(row => el("tr", null,
    el("td", null, text(row.label)),
    el("td", null, row.total === 0 ? text("notApplicable") : row.met + " / " + row.total))));
  const excluded = snapshot.entries.filter(row => row.modelApplicability?.status === "not-applicable"
    && row.modelApplicability.reason);
  byId("readiness-excluded").replaceChildren(...(excluded.length
    ? excluded.map(row => el("li", null,
      el("a", { href: "#object=" + encodeURIComponent(row.objectId) }, row.tag + " · " + row.objectId),
      " — " + row.modelApplicability.reason))
    : [el("li", null, text("readinessEmpty"))]));
  const decisions = snapshot.decisions || [];
  const latest = decisions[decisions.length - 1];
  const state = latest ? ({accepted: text("accepted"), partial: text("partiallyAccepted"),
    conditional: text("conditionallyAccepted")}[latest.status] || latest.status) : text("noDecision");
  byId("readiness-stamp").textContent = snapshot.projectId + " · " + snapshot.revision + " · " + snapshot.effectiveOn + " · " + state;
  const source = (snapshot.sources || [])[0];
  byId("readiness-context").textContent = text("readinessProfile") + ": "
    + (source ? source.flow + " · " + source.packageId + " · " + source.revision : "—")
    + " · " + text("readinessDecision") + ": " + (latest ? latest.decisionId + " · " + state : text("noDecision"));
}

function render() {
  const snapshot = activeSnapshot();
  const entries = filteredEntries();
  const selection = entries.find(row => key(row) === selectedKey) ?? defaultEntry(entries);
  selectedKey = selection ? key(selection) : "";
  byId("project").textContent = snapshot.projectId;
  renderReadiness(snapshot);
  byId("count").textContent = entries.length + " / " + snapshot.entries.length;
  byId("empty").hidden = entries.length !== 0;
  byId("sources").replaceChildren(...sourceNodes(snapshot.sources));
  byId("entries").replaceChildren(...entries.map((row, index) => {
    const active = key(row) === selectedKey;
    const btn = el("button", { "data-entry": index, "aria-pressed": active }, row.tag);
    btn.addEventListener("click", () => {
      selectedKey = key(row);
      render();
      byId("entries").querySelector('[data-entry="' + index + '"]').focus();
    });
    return el("tr", { class: active ? "selected" : "" },
      el("td", null, btn), el("td", null, codeNode(row.classId)),
      el("td", null, codeNode(row.objectId)), el("td", null, codeNode(row.objectRevision)));
  }));
  renderPassport(selection);
}

function updateClasses() {
  const selected = byId("class").value;
  const classes = [...new Set(activeSnapshot().entries.map(row => row.classId))];
  byId("class").replaceChildren(option("", text("all")), ...classes.map(value => option(value, value)));
  byId("class").value = classes.includes(selected) ? selected : "";
}

let selectedKey = "";
const VIEW_STORAGE = "ew05-handover-portable-view-1";

function captureState() {
  return {
    schema: "ew05-handover-portable-view-1", snapshotIndex: Number(byId("snapshot").value),
    language: byId("language").value, theme: byId("theme").value,
    search: byId("search").value.slice(0, 200), classId: byId("class").value, selectedKey,
  };
}

function normalizeViewState(value) {
  if (!value || value.schema !== "ew05-handover-portable-view-1") return null;
  const snapshotIndex = Number(value.snapshotIndex);
  if (!Number.isInteger(snapshotIndex) || snapshotIndex < 0 || snapshotIndex >= snapshots.length) return null;
  if (!["en", "ru"].includes(value.language) || !["light", "dark"].includes(value.theme)) return null;
  if (typeof value.search !== "string" || value.search.length > 200) return null;
  if (typeof value.classId !== "string" || typeof value.selectedKey !== "string") return null;
  return {schema: value.schema, snapshotIndex, language: value.language, theme: value.theme,
    search: value.search, classId: value.classId, selectedKey: value.selectedKey};
}

function applyViewState(state) {
  byId("language").value = state.language;
  document.documentElement.lang = state.language;
  document.querySelectorAll("[data-text]").forEach(element => element.textContent = text(element.dataset.text));
  byId("snapshot").value = String(state.snapshotIndex);
  byId("theme").value = state.theme;
  document.documentElement.dataset.theme = state.theme;
  byId("search").value = state.search;
  updateClasses();
  byId("class").value = [...byId("class").options].some(item => item.value === state.classId) ? state.classId : "";
  selectedKey = state.selectedKey;
  render();
}

function saveState() {
  try { localStorage.setItem(VIEW_STORAGE, JSON.stringify(captureState())); } catch (error) {}
}
function storedState() {
  try { return normalizeViewState(JSON.parse(localStorage.getItem(VIEW_STORAGE) || "null")); }
  catch (error) { return null; }
}

byId("snapshot").replaceChildren(...snapshots.map((snapshot, index) =>
  option(index, snapshot.revision + " · " + snapshot.effectiveOn)));
byId("theme").value = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
document.documentElement.dataset.theme = byId("theme").value;
byId("theme").addEventListener("change", () => document.documentElement.dataset.theme = byId("theme").value);
byId("language").addEventListener("change", () => {
  document.documentElement.lang = byId("language").value;
  document.querySelectorAll("[data-text]").forEach(element => element.textContent = text(element.dataset.text));
  updateClasses();
  render();
});
byId("snapshot").addEventListener("change", () => {
  updateClasses();
  render();
});
byId("class").addEventListener("change", render);
byId("search").addEventListener("input", render);
document.addEventListener("keydown", event => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    byId("search").focus();
  }
});
byId("export").addEventListener("click", () => {
  const payload = JSON.stringify(captureState(), null, 2) + "\n";
  const url = URL.createObjectURL(new Blob([payload], {type: "application/json"}));
  const anchor = document.createElement("a");
  anchor.href = url; anchor.download = "handover-view-state.json";
  document.body.appendChild(anchor); anchor.click(); anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  byId("io-status").textContent = text("stateExported");
});
byId("import").addEventListener("change", async () => {
  const file = byId("import").files[0];
  if (!file) return;
  try {
    const state = normalizeViewState(JSON.parse(await file.text()));
    if (!state) throw new Error("invalid view state");
    applyViewState(state); saveState();
    byId("io-status").textContent = text("stateImported");
  } catch (error) {
    byId("io-status").textContent = text("stateInvalid");
  }
  byId("import").value = "";
});
byId("restore").addEventListener("click", () => {
  const state = storedState();
  if (!state) { byId("io-status").textContent = text("stateNone"); return; }
  applyViewState(state); byId("io-status").textContent = text("stateRestored");
});
document.addEventListener("change", saveState);
document.addEventListener("input", saveState);
document.addEventListener("click", () => setTimeout(saveState, 0));
const initial = storedState();
let linkedTheme = null, linkedLang = null;
try {
  const params = new URLSearchParams(location.search);
  const theme = params.get("theme");
  const lang = params.get("lang");
  if (theme === "light" || theme === "dark") linkedTheme = theme;
  if (lang === "en" || lang === "ru") linkedLang = lang;
} catch (error) {}
if (initial) {
  applyViewState({
    ...initial,
    ...(linkedTheme ? {theme: linkedTheme} : {}),
    ...(linkedLang ? {language: linkedLang} : {}),
  });
} else {
  if (linkedTheme) {
    byId("theme").value = linkedTheme;
    document.documentElement.dataset.theme = linkedTheme;
  }
  if (linkedLang) {
    byId("language").value = linkedLang;
    document.documentElement.lang = linkedLang;
    document.querySelectorAll("[data-text]").forEach(element => element.textContent = text(element.dataset.text));
  }
  updateClasses();
  render();
}
function applyObjectLink() {
  let raw = "";
  const match = /^#object=(.+)$/.exec(location.hash);
  if (match) {
    try { raw = decodeURIComponent(match[1]); } catch (error) { return; }
  } else {
    try { raw = new URLSearchParams(location.search).get("object") || ""; } catch (error) { return; }
  }
  if (!raw) return;
  byId("search").value = raw;
  selectedKey = "";
  render();
}
window.addEventListener("hashchange", applyObjectLink);
applyObjectLink();
