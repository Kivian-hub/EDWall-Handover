// v2 discussions and the original single-comment fallback share a row editor.
// There is no BroadcastChannel, ambient window listener or stored project data.
const AuditComment = (() => {
  const input = byId("audit-comment");
  const send = byId("audit-comment-send");
  const save = byId("audit-comment-save");
  const drafts = new Map();
  let packet, row, port, nonce = "", sent, timer, status = "auditManual";
  const thread = reviewThread({prefix:"audit", role:"Handover",
    select:id => AuditReview.selectRow(id), incoming:() => {},
    fresh:() => !!packet, save:value => AuditReview.save("handover-history", value),
    change:value => {
      if (value === "invalid") ReviewHelp.begin("helpHistory")("helpHistoryInvalid");
      if (value === "imported") ReviewHelp.clear("helpHistory");
      if (value === "unconfirmed") ReviewHelp.begin("helpComment")("auditUnconfirmed");
      if (value === "confirmed") ReviewHelp.clear("helpComment");
      status = ({ready:"auditReady", sent:"auditSending", confirmed:"auditConfirmed",
        unconfirmed:"auditUnconfirmed"})[value] ?? (thread.connected() ? "auditReady" : "auditManual");
      update();
    }});
  function candidate() {
    if (sent) return sent;
    const comment = input.value.trim();
    if (!row || !comment || comment.length > 1000) return null;
    return {type:"edwall.audit.comment.v1", nonce, sha256:packet.sha256, id:row.id, comment};
  }
  function update() {
    byId("audit-comment-panel").hidden = !row && !sent;
    byId("audit-comment-id").textContent = sent?.id ?? row?.id ?? "";
    input.readOnly = !!sent;
    send.disabled = (!thread.connected() && !port) || !!sent || !candidate();
    byId("audit-history-add").disabled = !!sent || !candidate();
    save.disabled = !candidate();
    const label = !sent && input.value.trim().length > 1000 ? "auditLong" : status;
    byId("audit-comment-status").textContent = text(label);
    byId("audit-comment-status").classList.toggle("audit-error",
      label === "auditUnconfirmed" || label === "auditLong");
  }
  function finish(label) {
    clearTimeout(timer);
    port?.close();
    port = null;
    status = label;
    if (label === "auditUnconfirmed") ReviewHelp.begin("helpComment")(label);
    update();
  }
  function detach() {
    thread.detach();
    status = "auditManual";
    if (port) finish(sent ? "auditUnconfirmed" : "auditManual");
    nonce = "";
  }
  function connect(channel, receipt, discussion) {
    detach();
    if (discussion) return thread.connect(channel, receipt.nonce);
    port = channel;
    nonce = receipt.nonce;
    status = "auditReady";
    channel.onmessageerror = () => finish(sent ? "auditUnconfirmed" : "auditManual");
    channel.onmessage = event => {
      const data = event.data;
      if (port !== channel || !sent || data?.type !== "edwall.audit.comment-receipt.v1" ||
          data.nonce !== sent.nonce || data.sha256 !== sent.sha256 ||
          data.id !== sent.id || data.status !== "received" || Object.keys(data).length !== 5) return;
      drafts.delete(sent.id);
      finish("auditConfirmed");
    };
    update();
  }
  function select(current, selected) {
    if (current?.sha256 !== packet?.sha256) {
      detach();
      packet = current;
      drafts.clear();
      sent = null;
      status = "auditManual";
    }
    thread.bind(current);
    thread.paint();
    row = selected;
    input.value = sent?.comment ?? drafts.get(row?.id) ?? "";
    update();
  }
  input.addEventListener("input", () => {
    if (row && !sent) {
      if (input.value) drafts.set(row.id, input.value);
      else drafts.delete(row.id);
    }
    update();
  });
  function submit(transmit) {
    if (sent || !row || !thread.add(row.id, input.value, transmit)) return;
    drafts.delete(row.id);
    input.value = "";
    update();
  }
  byId("audit-history-add").onclick = () => submit(false);
  send.addEventListener("click", () => {
    if (thread.connected()) return submit(true);
    if (!port || sent) return;
    sent = candidate();
    if (!sent) return;
    input.value = sent.comment;
    status = "auditSending";
    update();
    timer = setTimeout(() => finish("auditUnconfirmed"), 8000);
    try { port.postMessage(sent); } catch { finish("auditUnconfirmed"); }
  });
  save.addEventListener("click", () => {
    const value = candidate();
    if (value) AuditReview.save("handover-comment", value);
  });
  window.addEventListener("pagehide", detach);
  return {connect, detach, select, thread, hasDraft: () => drafts.size > 0};
})();
