const snapshots = JSON.parse(document.getElementById("snapshot-data").textContent);
const byId = id => document.getElementById(id);
const text = key => messages[byId("language").value][key];
const activeSnapshot = () => snapshots[Number(byId("snapshot").value)];
const key = row => JSON.stringify([row.objectId, row.objectRevision]);
const print = () => window.print();
initializeReport();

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
      else if (name === "aria-pressed" || name.startsWith("aria-")) node.setAttribute(name, String(value));
      else if (value !== undefined && value !== null && value !== false) node.setAttribute(name, value === true ? "" : String(value));
    }
  }
  for (const child of children) {
    if (child === undefined || child === null || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

const trainingLabels = new Map([
  ["HO-SYN-01", ["Training project 01", "Учебный проект 01"]],
  ["motor", ["Motor", "Электродвигатель"]],
  ["load-sheet", ["Load sheet", "Ведомость нагрузок"]],
  ["described-by", ["Described by", "Описание в документе"]],
  ["power", ["Power", "Мощность"]],
  ["DEMO-DECISION-01", ["Example decision 01", "Учебное решение 01"]],
  ["DEMO-REVIEWER", ["Training reviewer", "Проверяющий учебного проекта"]],
  ["DEMO-POLICY", ["Training project rules", "Правила учебного проекта"]],
  ["Temporary deviation approved for the January pilot.",
   ["Temporary deviation approved for the January pilot.", "На время январской проверки согласовано временное отступление."]],
  ["Document reference has no geometry.",
   ["Document reference has no geometry.", "У ссылки на документ нет геометрии."]]
]);
function trainingLabel(value) {
  return trainingLabels.get(value)?.[byId("language").value === "ru" ? 1 : 0] ?? value;
}
function editionLabel(id) {
  const number = /^(?:AU|STD|3D)-(\d+)$/.exec(id)?.[1];
  return number ? text("revision")+" "+number : id;
}
function reviewTime(value) {
  return String(value).replace(/^(\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d)(?:\.\d+)?(?:Z|\+00:00)$/, "$1 $2 UTC");
}
const codeNode = value => el("code", null, value);

const sourceTitle = source => text(({E04:"requirementsSource", E16:"agreedSource", E17:"modelSource"})[source.flow] || "sources");

function sourceNodes(sources) {
  return sources.map(source => el("li", null,
    sourceTitle(source), " · ", codeNode(editionLabel(source.revision)),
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
    el("td", null, codeNode(trainingLabel(row.attributeId))),
    el("td", null, codeNode([row.value, row.unit].filter(v => v != null && v !== "").join(" ")), evidenceNode(row))));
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
    const nodes = [el("strong", null, text(label)), " · ", codeNode(trainingLabel(entry.decisionId)), " · ", codeNode(reviewTime(entry.at))];
    if (exception) {
      nodes.push(
        el("p", null, text("decisionBasis") + " " + trainingLabel(exception.reason)),
        el("span", { class: "decision" },
          text("exceptionPolicy") + " ", codeNode(trainingLabel(exception.policy)),
          " · " + text("exceptionAuthor") + " ", codeNode(trainingLabel(exception.author)),
          " · " + text("exceptionExpiry") + " ", codeNode(reviewTime(exception.expires))));
    } else {
      nodes.push(el("p", null, text("syntheticDecisionBasis")));
    }
    if (entry.reviewRequired) {
      nodes.push(el("p", { class: "stamp" }, text("reviewRequired") + " · ", codeNode(reviewTime(snapshot.decisionReviewAt))));
    }
    return nodes;
  }, "select");
  return sectionNode("decisionHistory", entries);
}

function renderPassport(row) {
  const snapshot = activeSnapshot();
  const passport = byId("passport");
  const printHeading = byId("print-heading");
  if (!row) {
    printHeading.textContent = "";
    passport.replaceChildren(el("h2", { id: "passport-title" }, text("passport")), el("p", null, text("select")));
    return;
  }
  const sheetFields = {
    project: trainingLabel(snapshot.projectId), snapshot: editionLabel(snapshot.revision) + " · " + snapshot.effectiveOn,
    tag: row.tag, class: trainingLabel(row.classId), object: row.objectId, revision: row.objectRevision,
  };
  // Keep the heading in the page margin. A fixed negative top can overlap
  // the preceding page's last row in a long, paginated table.
  const headingText = "EDWall Handover · " + sheetFields.snapshot;
  const literal = Array.from(headingText, c => "\\" + c.codePointAt(0).toString(16) + " ").join("");
  printHeading.textContent = '@page passport { @top-center { font:9pt system-ui; content:"' + literal + '"; } }';
  const facts = Object.entries(sheetFields).map(([field, value]) =>
    el("div", null, el("dt", null, text(field)), el("dd", null, codeNode(value))));
  const links = recordListNode(row.relations, (link, index) => {
    const btn = el("button", { class: "related", "data-link": index },
      codeNode(link.tag), " · ", codeNode(link.objectId), " · ", codeNode(link.objectRevision));
    btn.addEventListener("click", () => navigate(link, {related: index}));
    return [btn, " " + text(link.direction === "incoming" ? "in" : "out") + " · ",
      codeNode(trainingLabel(link.relationTypeId)), " · ", codeNode(link.relationId), evidenceNode(link)];
  }, "noLinks");
  const applicability = row.modelApplicability;
  const model = applicability?.status === "not-applicable"
    ? el("div", null,
      el("p", null, el("strong", null, text("modelNotApplicable"))),
      el("p", null, text("modelReason") + " " + trainingLabel(applicability.reason)))
    : recordListNode(row.bindings, binding => [
      text("element") + " ", codeNode(binding.elementId),
      " · " + text("modelRevision") + " ", codeNode(binding.modelRevision),
      evidenceNode(binding)], "noModel");
  const heading = text(row.properties.length || row.bindings.length ? "passport" : "record");
  const printBtn = el("button", { class: "primary print-command", id: "print" }, text("print"));
  printBtn.addEventListener("click", print);
  const children = [
    el("div", { class: "print-only" }, el("p", { class: "stamp" }, text("syntheticOnly"))),
    el("div", { class: "sheet-heading" }, el("h2", { id: "passport-title", tabindex: "-1" }, heading), printBtn),
    el("section", null, el("dl", { class: "facts" }, ...facts)),
    sectionNode("facts", propertiesNode(row.properties)),
    sectionNode("links", links),
    sectionNode("model", model),
  ];
  const concerns = summaries.get(snapshot).concerns.get(row);
  if (concerns) children.push(sectionNode("openChecks",
    recordListNode(concerns, reportReason, "readinessEmpty")));
  const decisionsNode = passportDecisionsNode(snapshot, row);
  if (decisionsNode) children.push(decisionsNode);
  children.push(sectionNode("inputs", el("ul", { class: "records" }, ...sourceNodes(snapshot.sources))));
  passport.replaceChildren(...children);
}

const registerLimit = 100;
let filteredRows = [];
let pageStart = 0;
let activeButton;
function render() {
  validateSearch();
  const snapshot = activeSnapshot();
  const entries = filteredEntries();
  filteredRows = entries;
  const selectedIndex = entries.findIndex(row => key(row) === selectedKey);
  const selection = selectedIndex >= 0 ? entries[selectedIndex] : defaultEntry(entries);
  selectedKey = selection ? key(selection) : "";
  byId("project").textContent = trainingLabel(snapshot.projectId);
  for (const entry of byId("snapshot").options) {
    const item = snapshots[Number(entry.value)];
    entry.text = editionLabel(item.revision) + " · " + item.effectiveOn;
  }
  renderReadiness(snapshot);
  byId("count").textContent = entries.length + " / " + snapshot.entries.length;
  byId("empty").hidden = entries.length !== 0;
  byId("sources").replaceChildren(...sourceNodes(snapshot.sources));
  const index = selectedIndex >= 0 ? selectedIndex : entries.indexOf(selection);
  pageStart = Math.floor(Math.max(0, index) / registerLimit) * registerLimit;
  renderRegisterPage(selection);
}

function renderRegisterPage(selection) {
  activeButton = null;
  const rows = filteredRows.slice(pageStart, pageStart + registerLimit);
  byId("register-pager").hidden = filteredRows.length <= registerLimit;
  byId("register-prev").disabled = !pageStart;
  byId("register-next").disabled = pageStart + rows.length >= filteredRows.length;
  byId("register-range").textContent = rows.length ? (pageStart + 1) + "–" + (pageStart + rows.length) : "";
  byId("entries").replaceChildren(...rows.map((row, index) => {
    const active = key(row) === selectedKey;
    const btn = el("button", { "data-entry": index, "aria-pressed": active ? "true" : "false" }, row.tag);
    if (active) activeButton = btn;
    btn.addEventListener("click", () => {
      if (btn.isConnected) navigate(row, {entry: index});
    });
    return el("tr", { class: active ? "selected" : "" },
      el("td", null, btn), el("td", null, codeNode(trainingLabel(row.classId))),
      el("td", null, codeNode(row.objectId)), el("td", null, codeNode(row.objectRevision)));
  }));
  renderPassport(selection);
}

function selectEntry(row, button) {
  for (const item of [activeButton, button]) {
    if (!item) continue;
    const current = item === button;
    item.setAttribute("aria-pressed", String(current));
    item.closest("tr").classList.toggle("selected", current);
  }
  activeButton = button;
  renderPassport(row);
}

function turnPage(delta) {
  const first = pageStart + delta * registerLimit;
  const row = filteredRows[first];
  if (!row) return;
  pageStart = first;
  selectedKey = key(row);
  renderRegisterPage(row);
  replaceSelection();
  saveState();
  activeButton.focus();
}
byId("register-prev").addEventListener("click", () => turnPage(-1));
byId("register-next").addEventListener("click", () => turnPage(1));

function updateClasses() {
  const selected = byId("class").value;
  const classes = [...new Set(activeSnapshot().entries.map(row => row.classId))];
  byId("class").replaceChildren(option("", text("all")), ...classes.map(value => option(value, trainingLabel(value))));
  byId("class").value = classes.includes(selected) ? selected : "";
}

let selectedKey = "";
const VIEW_STORAGE = "ew05-handover-portable-view-1";

const SEARCH_LIMIT = 240;
function validSearch(query) {
  return typeof query === "string" && [...query].length <= SEARCH_LIMIT;
}
function validateSearch() {
  const valid = validSearch(byId("search").value);
  byId("search").setAttribute("aria-invalid", String(!valid));
  byId("search-hint").textContent = text(valid ? "searchHint" : "searchTooLong");
  byId("export").disabled = !valid;
}
function notifyView(message) {
  byId("io-status").dataset.text = message;
  byId("io-status").textContent = text(message);
}

function captureState() {
  return {
    schema: "ew05-handover-portable-view-1", snapshotIndex: Number(byId("snapshot").value),
    language: byId("language").value, theme: byId("theme").value,
    search: byId("search").value, classId: byId("class").value, selectedKey,
  };
}

function resolveTheme(choice) {
  if (choice === "auto") return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  return choice === "dark" ? "dark" : "light";
}

function applyLanguageStrings() {
  document.documentElement.lang = byId("language").value;
  document.querySelectorAll("[data-text]").forEach(element => element.textContent = text(element.dataset.text));
  document.querySelectorAll("[data-aria-label]").forEach(element => element.setAttribute("aria-label", text(element.dataset.ariaLabel)));
}

function normalizeViewState(value) {
  if (!value || value.schema !== "ew05-handover-portable-view-1") return null;
  const snapshotIndex = Number(value.snapshotIndex);
  if (!Number.isInteger(snapshotIndex) || snapshotIndex < 0 || snapshotIndex >= snapshots.length) return null;
  if (!["en", "ru"].includes(value.language) || !["light", "dark", "auto"].includes(value.theme)) return null;
  if (!validSearch(value.search)) return null;
  if (typeof value.classId !== "string" || typeof value.selectedKey !== "string") return null;
  return {schema: value.schema, snapshotIndex, language: value.language, theme: value.theme,
    search: value.search, classId: value.classId, selectedKey: value.selectedKey};
}

function applyViewState(state) {
  byId("language").value = state.language;
  applyLanguageStrings();
  byId("snapshot").value = String(state.snapshotIndex);
  byId("theme").value = state.theme;
  document.documentElement.dataset.theme = resolveTheme(state.theme);
  byId("search").value = state.search;
  updateClasses();
  byId("class").value = [...byId("class").options].some(item => item.value === state.classId) ? state.classId : "";
  selectedKey = state.selectedKey;
  render();
}

function saveState() {
  if (!validSearch(byId("search").value)) return;
  try {
    const state = JSON.stringify(captureState());
    if (localStorage.getItem(VIEW_STORAGE) !== state) localStorage.setItem(VIEW_STORAGE, state);
  } catch (error) {}
}
function storedState() {
  try { return normalizeViewState(JSON.parse(localStorage.getItem(VIEW_STORAGE) || "null")); }
  catch (error) { return null; }
}

byId("snapshot").replaceChildren(...snapshots.map((snapshot, index) =>
  option(index, editionLabel(snapshot.revision) + " · " + snapshot.effectiveOn)));
// Appearance changes never replace the working register or reset a draft.
const workspaceSelector = byId("interface");
const uiParameter = new URLSearchParams(location.search).get("ui");
function readPreference(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}
function rememberPreference(key, value) {
  try { localStorage.setItem(key, value); } catch { /* Restricted file origin. */ }
}
const preferredInterface = ["atlas","eims","studio"].includes(uiParameter) ? uiParameter : readPreference("edwall.interface.v1");
workspaceSelector.value = ["eims","studio"].includes(preferredInterface) ? preferredInterface : "atlas";
const studioDensity = byId("studio-density");
const densityKey = "edwall.studio.density.v1";
studioDensity.checked = readPreference(densityKey) === "compact";
const inspectors = document.querySelectorAll("button.studio-tools[aria-controls]");
function expandPassport(toggle, open) {
  toggle.setAttribute("aria-expanded", String(open));
  byId(toggle.getAttribute("aria-controls")).classList.toggle("studio-closed", !open);
}
function syncWorkspace() {
  const studio = workspaceSelector.value === "studio";
  document.documentElement.dataset.interface = workspaceSelector.value;
  document.documentElement.dataset.density = !studio || studioDensity.checked ? "compact" : "normal";
  studioDensity.parentElement.hidden = !studio;
  for (const toggle of inspectors) {
    toggle.hidden = !studio;
    if (!studio) expandPassport(toggle,true);
  }
}
for (const toggle of inspectors) {
  const id = toggle.getAttribute("aria-controls");
  toggle.addEventListener("click", () => expandPassport(toggle,toggle.getAttribute("aria-expanded") !== "true"));
  document.querySelector('a[href="#' + id + '"]').addEventListener("click", () => expandPassport(toggle,true));
  byId(id).addEventListener("keydown", event => {
    if (event.key !== "Escape" || event.defaultPrevented || toggle.hidden || event.target.closest("dialog")) return;
    expandPassport(toggle,false);
    toggle.focus();
  });
}
studioDensity.addEventListener("change", () => {
  syncWorkspace();
  rememberPreference(densityKey, document.documentElement.dataset.density);
});
syncWorkspace();
workspaceSelector.addEventListener("change", () => {
  syncWorkspace();
  rememberPreference("edwall.interface.v1", workspaceSelector.value);
});
const savedScheme = readPreference("edwall.handover.scheme.v1");
byId("theme").value = ["light", "dark"].includes(savedScheme) ? savedScheme : "auto";
document.documentElement.dataset.theme = resolveTheme(byId("theme").value);
byId("theme").addEventListener("change", () => rememberPreference("edwall.handover.scheme.v1", byId("theme").value));
byId("theme").addEventListener("change", () => document.documentElement.dataset.theme = resolveTheme(byId("theme").value));
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
  if (byId("theme").value === "auto") document.documentElement.dataset.theme = resolveTheme("auto");
});
byId("language").addEventListener("change", () => {
  applyLanguageStrings();
  updateClasses();
  render();
  byId("language").focus({preventScroll: true});
});
byId("snapshot").addEventListener("change", () => {
  updateClasses();
  refreshSelection();
});
byId("class").addEventListener("change", refreshSelection);
byId("search").addEventListener("input", refreshSelection);
byId("export").addEventListener("click", () => {
  const payload = JSON.stringify(captureState(), null, 2) + "\n";
  const url = URL.createObjectURL(new Blob([payload], {type: "application/json"}));
  const anchor = document.createElement("a");
  anchor.href = url; anchor.download = "handover-view-state.json";
  document.body.appendChild(anchor); anchor.click(); anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  notifyView("stateExported");
});
byId("import-trigger").addEventListener("click", () => byId("import").click());
byId("import").addEventListener("change", async () => {
  const file = byId("import").files[0];
  byId("import").value = "";
  if (!file) return;
  const report = ReviewHelp.begin("helpView");
  try {
    const input = JSON.parse(await file.text());
    if (typeof input?.search === "string" && !validSearch(input.search)) {
      report("searchTooLong");
      notifyView("searchTooLong");
      return;
    }
    const state = normalizeViewState(input);
    if (!state) throw new Error("invalid view state");
    applyViewState(state); replaceSelection(); saveState();
    notifyView("stateImported");
  } catch (error) {
    report("stateInvalid");
    notifyView("stateInvalid");
  }
});
byId("restore").addEventListener("click", () => {
  const state = storedState();
  if (!state) { notifyView("stateNone"); return; }
  applyViewState(state); replaceSelection(); saveState(); notifyView("stateRestored");
});
for (const id of ["language", "theme", "snapshot", "class"]) byId(id).addEventListener("change", saveState);
byId("search").addEventListener("input", saveState);
const initial = storedState();
let linkedTheme = null, linkedLang = null;
try {
  const params = new URLSearchParams(location.search);
  const theme = params.get("theme");
  const lang = params.get("lang");
  if (theme === "light" || theme === "dark" || theme === "auto") linkedTheme = theme;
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
    document.documentElement.dataset.theme = resolveTheme(linkedTheme);
  }
  if (linkedLang) {
    byId("language").value = linkedLang;
  }
  applyLanguageStrings();
  updateClasses();
  render();
}
function addressFor(row) {
  const params = new URLSearchParams({object: row.objectId, revision: row.objectRevision,
    snapshot: activeSnapshot().revision});
  return "#" + params.toString();
}

function replaceSelection() {
  const selected = activeButton ? filteredRows[pageStart + Number(activeButton.dataset.entry)] : undefined;
  history.replaceState({register: captureState(), top: scrollY, origin: {selected: true}},
    "", selected ? addressFor(selected) : "#register-view");
}

function refreshSelection() {
  render();
  if (location.hash.startsWith("#object=") || history.state?.register) replaceSelection();
}

function navigate(row, origin) {
  expandPassport(document.querySelector('button[aria-controls="passport"]'),true);
  const address = addressFor(row);
  if (location.hash !== address || origin.link) {
    history.replaceState({register: captureState(), top: scrollY, origin}, "");
    history.pushState(null, "", address);
  }
  if (origin.entry === undefined) {
    byId("search").value = "";
    byId("class").value = "";
  }
  selectedKey = key(row);
  if (origin.entry !== undefined) {
    const button = byId("entries").children[origin.entry].querySelector("button");
    selectEntry(row, button);
  } else render();
  saveState();
  if (origin.entry !== undefined) {
    activeButton.focus();
  } else {
    byId("passport-title").focus();
  }
  // The forward entry also needs the filtered register, not only the object URL.
  history.replaceState({
    register: captureState(), top: scrollY,
    origin: origin.entry === undefined ? {passport:true} : {entry:origin.entry}
  }, "");
}

function applyObjectLink() {
  const params = new URLSearchParams(location.hash ? location.hash.slice(1) : location.search);
  const raw = params.get("object");
  if (!raw) return;
  const index = params.has("snapshot")
    ? snapshots.findIndex(snapshot => snapshot.revision === params.get("snapshot"))
    : Number(byId("snapshot").value);
  const rows = snapshots[index]?.entries;
  if (!rows) return;
  const revision = params.get("revision");
  const matches = rows.filter(row => (revision === null || row.objectRevision === revision)
    && (row.objectId === raw || (revision === null && row.tag === raw)));
  if (matches.length !== 1) return;
  byId("snapshot").value = String(index);
  updateClasses();
  byId("search").value = "";
  byId("class").value = "";
  selectedKey = key(matches[0]);
  render();
  saveState();
  byId("passport-title").focus();
}

document.addEventListener("click", event => {
  const link = event.target.closest('a[href^="#object="]');
  if (!link || event.defaultPrevented || event.button !== 0 ||
      event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  const address = link.getAttribute("href");
  const target = activeSnapshot().entries.find(row => addressFor(row) === address);
  if (target) {
    event.preventDefault();
    navigate(target, {link:address, group:reportGroup, start:reportStart, position:link.dataset.position});
  }
});
window.addEventListener("popstate", event => {
  const prior = normalizeViewState(event.state?.register);
  if (!prior) return;
  applyViewState({...prior, language: byId("language").value, theme: byId("theme").value});
  saveState();
  const origin = event.state.origin;
  if (Number.isInteger(origin.group)) showReportGroup(origin.group,origin.start);
  const control = origin.passport ? byId("passport-title")
    : origin.selected ? byId("entries").querySelector('[aria-pressed="true"]')
    : origin.position !== undefined
    ? [...byId("readiness-items").querySelectorAll("a")].find(item => item.dataset.position === origin.position)
    : origin.link
    ? [...byId("readiness-excluded").querySelectorAll("a")].find(item => item.getAttribute("href") === origin.link)
    : origin.related !== undefined
      ? byId("passport").querySelectorAll("[data-link]")[origin.related]
      : byId("entries").querySelectorAll("[data-entry]")[origin.entry];
  // Browser fragment restoration can focus #main-content after popstate.
  requestAnimationFrame(() => {
    if (!control || control.isConnected) (control ?? byId("search")).focus({preventScroll: true});
  });
  scrollTo(0, event.state.top);
});
window.addEventListener("hashchange", () => {
  if (!history.state?.register) applyObjectLink();
});
if (history.state?.register) {
  const prior = normalizeViewState(history.state.register);
  if (prior) applyViewState({...prior, language:byId("language").value, theme:byId("theme").value});
  else applyObjectLink();
} else applyObjectLink();

document.addEventListener("keydown", event => {
  if (event.defaultPrevented || event.isComposing || event.shiftKey || event.altKey) return;
  if (!(event.ctrlKey || event.metaKey) || (event.code !== "KeyK" && event.key.toLowerCase() !== "k")) return;
  const search = byId("audit-review").hidden ? byId("search") : byId("audit-search");
  if (!search.getClientRects().length) return;
  event.preventDefault();
  search.focus();
  search.select();
});
