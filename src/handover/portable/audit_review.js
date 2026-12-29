// Render review data only in its own workspace. Do not pass it to the issuance model.
const AuditReview = (() => {
  const pageSize = 25;
  const labels = {unique: "auditUnique", allocated: "auditAllocated",
    ambiguous: "auditAmbiguous", unassigned: "auditUnassigned"};
  let active, rows = [], page = 0, selected = null, notice = "", problem = false;
  const view = byId("audit-review");
  const data = () => active.packet.payload;
  const links=RegisterBridge.mount({host:byId("audit-links"),readOnly:true,
    get:()=>active?.packet.payload.documentLinks?.registry ?? null});
  function message(key, invalid = false) {
    notice = key;
    problem = invalid;
    const field = byId("audit-message");
    field.classList.toggle("audit-error", problem);
    field.textContent = (key ? text(key) : "") + (invalid && active ? " " + text("auditCurrent") : "");
  }
  function show(open) {
    view.hidden = !open;
    byId("global-nav").hidden = byId("training").hidden = open;
    byId("audit-bundle").hidden = byId("audit-save").hidden = byId("audit-receipt").hidden = !open || !active;
    const local = byId("training").dataset.mode === "work";
    byId("case-copy").hidden = open || byId("training").dataset.mode !== "sample";
    byId("standalone-pdf").hidden = byId("standalone-links").hidden = byId("case-copy").hidden;
    byId("audit-toggle").textContent = text(open ? (local ? "caseResume" : "auditDemo") : "auditReturn");
    byId("audit-toggle").hidden = !open && !active;
    byId("audit-content").hidden = !active;
    byId("audit-status").hidden = !active;
  }
  function cell(value) {
    return el("td", null, value);
  }
  function table(keys) {
    const head = el("thead", null, el("tr", null, ...keys.map(k => el("th", {scope:"col"}, text(k)))));
    return el("table", null, head);
  }
  function chunks(container, values, create) {
    let cursor = 0;
    const more = el("button", {type:"button"}, text("auditMore"));
    function add() {
      const batch = values.slice(cursor, cursor + 50);
      cursor += batch.length;
      container.append(...batch.map(create));
      more.hidden = cursor >= values.length;
    }
    more.addEventListener("click", add);
    add();
    return more;
  }
  const countProfile = () => data().profile.startsWith("3D-Tag-counts@");
  const unit = value => value === "count" && countProfile() ? text("countUnit") : value;
  function context() {
    const p = data();
    const revision = /^[a-f0-9]{32}\/(.+)$/i.exec(p.scope);
    byId("audit-scope").textContent = revision ? "Standard · " + revision[1]
      : /^3D\/[a-f0-9]{64}$/.test(p.scope) ? "3D · Model.xlsx" : p.scope;
    byId("audit-source-id").textContent = p.scope;
    const isCount = p.profile.startsWith("3D-Tag-counts@") && p.rows.every(row => row.unit === "count");
    byId("audit-check").textContent = text(isCount ? "auditTagCount" : "auditValues");
    byId("audit-engineer").textContent = text(p.review ? "auditAttested" : "auditNotReviewed");
    const profile = isCount ? text("tagProfile") : p.profile.startsWith("PS-01@") ? text("costProfile") : p.profile;
    byId("audit-profile").textContent = profile + " · " + p.asOf + " · " +
      text("auditRecipients") + " " + active.recipients;
    byId("audit-status").textContent = text(p.blocked ? "auditBlocked" : p.review ? "auditAttested" : "auditClean");
    byId("audit-status").classList.toggle("audit-error", p.blocked);
    byId("audit-reviewer").textContent = p.review ? text("auditReviewer") + " · " +
      p.review.reviewer + " — " + text("auditReason") + " · " + p.review.reason : "";
    byId("audit-issues").textContent = p.blocked ? text("auditIssues") + " · " + p.issues.map(code => Object.hasOwn(messages.en, code) && /^[A-Z_]+$/.test(code) ? text(code) : text("reviewIssue")).join(", ") : "";
    byId("audit-sha").textContent = active.packet.sha256;
    byId("audit-inputs").replaceChildren(...p.inputs.map(file =>
      el("li", null, file.name, el("br"), codeNode(file.sha256))));
    const sums = byId("audit-sums");
    sums.replaceChildren();
    byId("audit-more-units")?.remove();
    const more = chunks(sums, p.totals, row => el("tr", null, ...["id","source","joined","assigned","ambiguous","unassigned"]
      .map(field => cell(field === "id" ? unit(row[field]) : row[field]))));
    more.id = "audit-more-units";
    sums.closest(".audit-totals").append(more);
  }
  function detail(row) {
    selected = row;
    AuditComment.select(active.packet, row);
    const target = byId("audit-detail");
    target.hidden = !row;
    target.replaceChildren();
    if (!row) return;
    const facts = el("dl", {class:"facts"});
    for (const [label, value] of [["auditSource", row.source + " " + unit(row.unit)],
      ["auditJoined", row.joined + " " + unit(row.unit)], ["auditDistribution", text(labels[row.distribution])],
      ["auditRecipients", row.matches]]) {
      facts.append(el("div", null, el("dt", null, text(label)), el("dd", null, value)));
    }
    const anchor = AuditHub.address(row);
    if (anchor) {
      for (const [key, value] of AuditHub.fields(anchor)) {
        facts.append(el("div", null, el("dt", null, text(key)), el("dd", null, value)));
      }
    }
    target.append(el("p", {class:"muted"}, text("auditDetails")), el("h2", null, codeNode(row.id)), facts,
      el("h3", null, text("auditRecipients")));
    if (row.matches) {
      const recipients = table(["auditAssignment", "auditRecipient", "auditAmount"]);
      const body = el("tbody");
      recipients.append(body);
      target.append(el("div", {class:"table-wrap", tabindex:"0"}, recipients),
        chunks(body, row.recipients, r => el("tr", null, cell(partsOfKey(r.assignment, true)),
          cell(recipient(r.recipient)), cell(r.amount))));
    } else target.append(el("p", null, text("auditNoRecipients")));
    const records=RegisterBridge.byTag(data().documentLinks?.registry).get(row.tag ?? row.id);
    if(records?.length) target.append(RegisterBridge.list(records,20));
    const list = el("ol", {class:"records"});
    target.append(el("h3", null, text("auditEvidence")), list, chunks(list, row.locators,
      location => el("li", null, codeNode(location))));
  }
  function partsOfKey(value, assignment = false) {
    if (!value.trimStart().startsWith("[")) return codeNode(value);
    // Numeric key components are labels. Preserve all digits, including trailing zeros.
    let items;
    try { items = JSON.parse(value); } catch { return codeNode(value); }
    if (!Array.isArray(items) || !items.length || (assignment && items.length < 2)) return codeNode(value);
    const tokens = value.match(/"(?:[^"\\]|\\.)*"|[^\s,\[\]]+/gu) || [];
    if (tokens.length !== items.length) return codeNode(value);
    const part = (item, index) => {
      if (item === null || (typeof item === "string" && !item.trim())) return text("emptyKeyPart");
      if (typeof item === "boolean") return text(item ? "keyYes" : "keyNo");
      return typeof item === "number" ? tokens[index] : item;
    };
    if (items.length === 1) return codeNode(part(items[0], 0));
    return el("ol", {class:"records"}, ...items.map((item, index) => el("li", null, codeNode(part(item, index)))));
  }
  function recipient(value) {
    if (countProfile() && value.startsWith("[")) {
      try {
        const items = JSON.parse(value);
        if (Array.isArray(items) && items.length && items.every(id => typeof id === "string" && id.trim())) {
          return el("details", null, el("summary", null, text("linkedObjects") + " · " + items.length),
            ...items.map(id => el("p", null, codeNode(id))));
        }
      } catch { /* Preserve the original identifier if it is not a list. */ }
    }
    return partsOfKey(value);
  }
  function draw() {
    const first = page * pageSize;
    const slice = rows.slice(first, first + pageSize);
    detail(slice.includes(selected) ? selected : slice[0]);
    byId("audit-count").textContent = rows.length + " / " + data().rows.length;
    byId("audit-prev").disabled = page === 0;
    byId("audit-next").disabled = first + pageSize >= rows.length;
    const jump = byId("audit-jump");
    jump.disabled = !rows.length;
    jump.max = String(Math.ceil(rows.length / pageSize));
    jump.value = rows.length ? String(page + 1) : "";
    byId("audit-page").textContent = "/ " + jump.max;
    jump.removeAttribute("aria-invalid");
    const announcement = byId("audit-page-alert");
    announcement.classList.remove("audit-error");
    announcement.textContent = text("auditRange") + " " + (slice.length ? first + 1 : 0) +
      "–" + (first + slice.length) + " / " + rows.length;
    byId("audit-empty").hidden = !!slice.length;
    byId("audit-rows").replaceChildren(...slice.map(row => {
      const button = el("button", {type:"button", "aria-pressed": row === selected}, row.id);
      const tr = el("tr", {class: row === selected ? "selected" : ""}, cell(button),
        cell(row.source + " " + unit(row.unit)), cell(text(labels[row.distribution])));
      button.addEventListener("click", () => {
        for (const item of byId("audit-rows").querySelectorAll("button")) {
          item.setAttribute("aria-pressed", String(item === button));
          item.closest("tr").classList.toggle("selected", item === button);
        }
        detail(row);
        byId("audit-detail").focus();
      });
      return tr;
    }));
  }
  function filter() {
    if (!active) return;
    const query = byId("audit-search").value.toLowerCase();
    const mode = byId("audit-filter").value;
    const hit = value => value.toLowerCase().includes(query);
    rows = data().rows.filter(row => (!mode || row.distribution === mode) &&
      (!query || hit(row.id) || (row.tag && hit(row.tag)) ||
        RegisterBridge.matches(data().documentLinks?.registry,row.tag ?? row.id,hit) || AuditHub.matches(row, hit) || hit(row.unit) || hit(row.source) || hit(row.joined)
        || row.recipients.some(r => hit(r.recipient) || hit(r.assignment) || hit(r.amount)) || row.locators.some(hit)));
    page = 0;
    draw();
  }
  function selectRow(id) {
    const index = data().rows.findIndex(item => item.id === id);
    if (index < 0) return;
    byId("audit-search").value = byId("audit-filter").value = "";
    rows = data().rows;
    selected = rows[index];
    page = Math.floor(index / pageSize);
    draw();
    byId("audit-detail").focus();
  }
  function load(item, navigation) {
    if (item.packet.sha256 === active?.packet.sha256) {
      // Addresses and selection refer to the original row objects.
      item = {...item, packet:active.packet};
    } else {
      byId("audit-search").value = byId("audit-filter").value = "";
      selected = null;
      rows = item.packet.payload.rows;
      page = 0;
    }
    active = item;
    byId("audit-links").hidden=!data().documentLinks;
    links.refresh();
    AuditHub.bind(item.packet, navigation);
    show(true);
    context();
    draw();
    message(item.receipt.status === "duplicate" ? "auditDuplicate" : "auditReceived");
    byId("audit-title").focus({preventScroll:true});
    window.scrollTo(0, 0);
  }
  function save(name, body) {
    const url = URL.createObjectURL(new Blob([JSON.stringify(body)], {type:"application/json"}));
    const link = el("a", {href:url, download:name + "-" + active.packet.sha256.slice(0, 16) + ".json"});
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
  byId("audit-toggle").addEventListener("click", () => { show(view.hidden); message(""); });
  byId("audit-search").addEventListener("input", filter);
  byId("audit-filter").addEventListener("change", filter);
  byId("audit-jump").addEventListener("change", event => {
    const input = event.currentTarget;
    if (!input.value || !input.validity.valid) {
      input.setAttribute("aria-invalid", "true");
      const alert = byId("audit-page-alert");
      alert.classList.add("audit-error");
      alert.textContent = text("auditPageInvalid") + " " + input.max;
      return;
    }
    page = input.valueAsNumber - 1;
    draw();
  });
  byId("audit-prev").addEventListener("click", () => { page--; draw(); });
  byId("audit-next").addEventListener("click", () => { page++; draw(); });
  byId("audit-save").addEventListener("click", () => save("audit-review", active.packet));
  byId("audit-receipt").addEventListener("click", () => save("handover-receipt", active.receipt));
  byId("language").addEventListener("change", () => {
    links.refresh();show(!view.hidden);
    message(notice, problem);
    if (active) { context(); draw(); }
  });
  return {show, message, load, save, selectRow, filter, current: () => active};
})();
