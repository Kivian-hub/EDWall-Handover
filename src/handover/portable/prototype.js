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

function sourceList(sources) {
  return sources.map(source => "<li>" + code(source.flow) + " · " + code(source.packageId)
    + " · " + code(source.revision) + "<br>" + code(source.sha256) + "</li>").join("");
}

function section(label, content) {
  return "<section><h3>" + text(label) + "</h3>" + content + "</section>";
}

function evidence(row) {
  const decision = row.decisionId ? text("decision") + " " + code(row.decisionId) + " · " : "";
  return '<span class="decision">' + decision + text("evidence") + " " + code(row.evidenceId) + "</span>";
}

function properties(rows) {
  if (!rows.length) return '<p class="muted">' + text("noFacts") + "</p>";
  const body = rows.map(row => "<tr><td>" + code(row.attributeId) + "</td><td>"
    + code([row.value, row.unit].filter(Boolean).join(" ")) + evidence(row) + "</td></tr>").join("");
  return '<div class="table-wrap"><table><thead><tr><th scope="col">' + text("attribute")
    + '</th><th scope="col">' + text("value") + "</th></tr></thead><tbody>" + body + "</tbody></table></div>";
}

function recordList(rows, render, emptyLabel) {
  if (!rows.length) return '<p class="muted">' + text(emptyLabel) + "</p>";
  return '<ul class="records">' + rows.map((row, index) => "<li>" + render(row, index) + "</li>").join("") + "</ul>";
}

function passportDecisions(snapshot, row) {
  const decisions = (snapshot.decisions ?? []).filter(entry =>
    entry.selected.some(selected => JSON.stringify(selected) === key(row)));
  if (!decisions.length) return "";
  const entries = recordList(decisions, entry => {
    const label = { accepted: "accepted", partial: "partiallyAccepted", conditional: "conditionallyAccepted" }[entry.status];
    const exception = entry.exception;
    const basis = exception
      ? '<p>' + text("decisionBasis") + " " + escape(exception.reason) + "</p>"
        + '<span class="decision">' + text("exceptionPolicy") + " " + code(exception.policy)
        + " · " + text("exceptionAuthor") + " " + code(exception.author)
        + " · " + text("exceptionExpiry") + " " + code(exception.expires) + "</span>"
      : "<p>" + text("syntheticDecisionBasis") + "</p>";
    const review = entry.reviewRequired
      ? '<p class="stamp">' + text("reviewRequired") + " · " + code(snapshot.decisionReviewAt) + "</p>"
      : "";
    return "<strong>" + text(label) + "</strong> · " + code(entry.decisionId)
      + " · " + code(entry.at) + basis + review;
  }, "select");
  return section("decisionHistory", entries);
}

function renderPassport(row) {
  const snapshot = activeSnapshot();
  if (!row) {
    byId("passport").innerHTML = '<h2 id="passport-title">' + text("passport") + "</h2><p>"
      + text("select") + "</p>";
    return;
  }
  const sheetFields = {
    project: snapshot.projectId, snapshot: snapshot.revision + " · " + snapshot.effectiveOn,
    tag: row.tag, class: row.classId, object: row.objectId, revision: row.objectRevision,
  };
  const facts = Object.entries(sheetFields).map(([field, value]) =>
    "<div><dt>" + text(field) + "</dt><dd>" + code(value) + "</dd></div>").join("");
  const links = recordList(row.relations, (link, index) => '<button class="related" data-link="' + index
    + '">' + code(link.tag) + " · " + code(link.objectId) + " · " + code(link.objectRevision) + "</button> "
    + text(link.direction === "incoming" ? "in" : "out") + " · " + code(link.relationTypeId) + " · "
    + code(link.relationId) + evidence(link), "noLinks");
  const applicability = row.modelApplicability;
  const model = applicability?.status === "not-applicable"
    ? "<p><strong>" + text("modelNotApplicable") + "</strong></p><p>"
      + text("modelReason") + " " + escape(applicability.reason) + "</p>"
    : recordList(row.bindings, binding => text("element") + " " + code(binding.elementId)
      + " · " + text("modelRevision") + " " + code(binding.modelRevision) + evidence(binding), "noModel");
  const heading = text(row.properties.length || row.bindings.length ? "passport" : "record");
  byId("passport").innerHTML = '<div class="print-only"><strong>EDWall Handover</strong><p class="stamp">'
    + text("syntheticOnly") + "</p></div>"
    + '<div class="sheet-heading"><h2 id="passport-title" tabindex="-1">' + heading + '</h2>'
    + '<button class="primary print-command" id="print">' + text("print") + "</button></div>"
    + '<section><dl class="facts">' + facts + "</dl></section>"
    + section("facts", properties(row.properties)) + section("links", links) + section("model", model)
    + passportDecisions(snapshot, row)
    + section("inputs", '<ul class="records">' + sourceList(snapshot.sources) + "</ul>");
  byId("print").addEventListener("click", print);
  byId("passport").querySelectorAll("[data-link]").forEach(button => {
    button.addEventListener("click", () => {
      byId("search").value = "";
      byId("class").value = "";
      selectedKey = key(row.relations[Number(button.dataset.link)]);
      render();
      byId("passport-title").focus();
    });
  });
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
  byId("readiness-rows").innerHTML = metrics.map(row => "<tr><td>" + text(row.label) + "</td><td>"
    + (row.total === 0 ? text("notApplicable") : row.met + " / " + row.total) + "</td></tr>").join("");
  const excluded = snapshot.entries.filter(row => row.modelApplicability?.status === "not-applicable"
    && row.modelApplicability.reason);
  byId("readiness-excluded").innerHTML = excluded.length
    ? excluded.map(row => "<li><a href=\"#object=" + encodeURIComponent(row.objectId) + "\">"
        + escape(row.tag + " · " + row.objectId) + "</a> — " + escape(row.modelApplicability.reason) + "</li>").join("")
    : "<li>" + text("readinessEmpty") + "</li>";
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
  byId("sources").innerHTML = sourceList(snapshot.sources);
  byId("entries").innerHTML = entries.map((row, index) => {
    const active = key(row) === selectedKey;
    return '<tr class="' + (active ? "selected" : "") + '"><td><button data-entry="' + index
      + '" aria-pressed="' + active + '">' + escape(row.tag) + "</button></td><td>" + code(row.classId)
      + "</td><td>" + code(row.objectId) + "</td><td>" + code(row.objectRevision) + "</td></tr>";
  }).join("");
  byId("entries").querySelectorAll("[data-entry]").forEach(button => {
    button.addEventListener("click", () => {
      selectedKey = key(entries[Number(button.dataset.entry)]);
      render();
      byId("entries").querySelector('[data-entry="' + button.dataset.entry + '"]').focus();
    });
  });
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
