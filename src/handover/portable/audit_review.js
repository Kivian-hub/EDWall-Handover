// Render review data only in its own workspace. Do not pass it to the issuance model.
const AuditReview = (() => {
  const pageSize = 25;
  const labels = {unique: "auditUnique", allocated: "auditAllocated",
    ambiguous: "auditAmbiguous", unassigned: "auditUnassigned"};
  let active, rows = [], page = 0, selected = null, notice = "", problem = false;
  const view = byId("audit-review");
  const data = () => active.packet.payload;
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
    byId("audit-save").hidden = byId("audit-receipt").hidden = !open || !active;
    byId("audit-toggle").textContent = text(open ? "auditDemo" : "auditReturn");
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
  function context() {
    const p = data();
    byId("audit-scope").textContent = p.scope;
    byId("audit-profile").textContent = p.profile + " · " + p.asOf + " · " +
      text("auditRecipients") + " " + active.recipients;
    byId("audit-status").textContent = text(p.blocked ? "auditBlocked" : p.review ? "auditAttested" : "auditClean");
    byId("audit-status").classList.toggle("audit-error", p.blocked);
    byId("audit-reviewer").textContent = p.review ? text("auditReviewer") + " · " +
      p.review.reviewer + " — " + text("auditReason") + " · " + p.review.reason : "";
    byId("audit-issues").textContent = p.blocked ? text("auditIssues") + " · " + p.issues.join(", ") : "";
    byId("audit-sha").textContent = active.packet.sha256;
    byId("audit-inputs").replaceChildren(...p.inputs.map(file =>
      el("li", null, file.name, el("br"), codeNode(file.sha256))));
    const sums = byId("audit-sums");
    sums.replaceChildren();
    byId("audit-more-units")?.remove();
    const more = chunks(sums, p.totals, row => el("tr", null, ...["id","source","joined","assigned","ambiguous","unassigned"]
      .map(field => cell(row[field]))));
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
    for (const [label, value] of [["auditSource", row.source + " " + row.unit],
      ["auditJoined", row.joined + " " + row.unit], ["auditDistribution", text(labels[row.distribution])],
      ["auditRecipients", row.matches]]) {
      facts.append(el("div", null, el("dt", null, text(label)), el("dd", null, value)));
    }
    target.append(el("p", {class:"muted"}, text("auditDetails")), el("h2", null, codeNode(row.id)), facts,
      el("h3", null, text("auditRecipients")));
    if (row.matches) {
      const recipients = table(["auditAssignment", "auditRecipient", "auditAmount"]);
      const body = el("tbody");
      recipients.append(body);
      target.append(el("div", {class:"table-wrap", tabindex:"0"}, recipients),
        chunks(body, row.recipients, r => el("tr", null, cell(codeNode(r.assignment)),
          cell(codeNode(r.recipient)), cell(r.amount))));
    } else target.append(el("p", null, text("auditNoRecipients")));
    const list = el("ol", {class:"records"});
    target.append(el("h3", null, text("auditEvidence")), list, chunks(list, row.locators,
      location => el("li", null, codeNode(location))));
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
    byId("audit-empty").hidden = !!slice.length;
    byId("audit-rows").replaceChildren(...slice.map(row => {
      const button = el("button", {type:"button", "aria-pressed": row === selected}, row.id);
      const tr = el("tr", {class: row === selected ? "selected" : ""}, cell(button),
        cell(row.source + " " + row.unit), cell(text(labels[row.distribution])));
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
      (!query || hit(row.id) || hit(row.unit) || hit(row.source) || hit(row.joined)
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
  function load(item) {
    if (item.packet.sha256 !== active?.packet.sha256) {
      byId("audit-search").value = byId("audit-filter").value = "";
      selected = null;
      rows = item.packet.payload.rows;
      page = 0;
    }
    active = item;
    AuditHub.bind(item.packet);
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
    if (input.value && input.validity.valid) page = input.valueAsNumber - 1;
    draw();
  });
  byId("audit-prev").addEventListener("click", () => { page--; draw(); });
  byId("audit-next").addEventListener("click", () => { page++; draw(); });
  byId("audit-save").addEventListener("click", () => save("audit-review", active.packet));
  byId("audit-receipt").addEventListener("click", () => save("handover-receipt", active.receipt));
  byId("language").addEventListener("change", () => {
    show(!view.hidden);
    message(notice, problem);
    if (active) { context(); draw(); }
  });
  return {show, message, load, save, selectRow};
})();
