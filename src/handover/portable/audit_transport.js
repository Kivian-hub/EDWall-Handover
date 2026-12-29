// Only predefined messages are printable. Never copy a filename, error object,
// receipt, window nonce or the contents of a report into a support note.
const ReviewHelp = (() => {
  const panel = byId("review-help"), preview = byId("review-help-preview"), save = byId("review-help-save");
  const reasons = new Set(["auditSize","auditTotalsError","auditConflict","auditDigest","auditInvalid",
    "auditTimeout","hubWrong","hubInvalid","hubMissing","hubDate","hubLimit","hubUnavailable",
    "hubRejected","hubUnconfirmed","hubRevoked","helpHistoryInvalid","auditUnconfirmed",
    "stateInvalid","searchTooLong","helpBundleSize"]);
  let active;
  function paint() {
    panel.hidden = !active?.reason;
    for (const link of document.querySelectorAll("[data-help-step]")) {
      link.hidden = panel.hidden || link.dataset.helpStep !== active.step;
    }
    save.disabled = panel.hidden || !panel.open;
    if (panel.hidden) panel.open = false;
    preview.textContent = save.disabled ? "" : [
      "EDWall Handover Portable " + panel.dataset.version,
      text("helpNumber") + " · " + active.number,
      text("helpTime") + " · " + active.time,
      text("helpStep") + " · " + text(active.step),
      text("helpReason") + " · " + text(active.reason)
    ].join("\n");
  }
  function begin(step) {
    const number = Array.from(crypto.getRandomValues(new Uint32Array(3)),
      x => String(x % 1000000).padStart(6,"0")).join("-");
    const task = active = {number,step,time:new Date().toISOString()};
    paint();
    return reason => {
      if (active !== task) return;
      task.reason = reasons.has(reason) ? reason : "";
      paint();
    };
  }
  save.onclick = () => {
    if (panel.hidden || !panel.open || !active?.reason || save.disabled) return;
    const file = new Blob([preview.textContent], {type:"text/plain;charset=utf-8"});
    const url = URL.createObjectURL(file);
    const link = el("a",{href:url, download:"Handover-"+active.number+".txt"});
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url),30000);
  };
  panel.addEventListener("toggle",paint);
  for (const button of document.querySelectorAll("[data-help-step]")) {
    button.onclick = () => {
      if (panel.hidden || active?.step !== button.dataset.helpStep) return;
      panel.open = true;
      paint();
      panel.querySelector("summary").focus();
      panel.scrollIntoView({block:"center"});
    };
  }
  byId("language").addEventListener("change",paint);
  function clear(step) {
    if (!step || active?.step === step) { active = null; paint(); }
  }
  byId("audit-toggle").addEventListener("click", () => clear());
  return {begin,clear};
})();

// A file URL has an opaque origin. The opener verifies our WindowProxy before
// sending anything. Only this private, single-use port accepts the packet.
(() => {
  const accept = AuditPacket.inbox();
  const open = byId("audit-open");
  const file = byId("audit-file");
  const failures = new Set(["auditSize", "auditTotalsError", "auditConflict", "auditDigest"]);
  let busy = false;
  let reportFailure;
  const thread = AuditComment.thread;
  let savedCount = 0, priorReceipt;
  const format = "edwall.handover.discussion.v1";
  const dirty = () => thread.count() !== savedCount;
  function displayDirty() {
    byId("bundle-dirty").hidden = !dirty();
  }
  new MutationObserver(displayDirty).observe(byId("audit-history"), {childList:true});
  byId("audit-bundle").addEventListener("click", () => {
    const current = AuditReview.current();
    if (busy || !current) return;
    const report = ReviewHelp.begin("helpBundle");
    const bundle = {schema:format, packet:current.packet, history:thread.snapshot(),
      receipt:priorReceipt ?? current.receipt};
    if (new Blob([JSON.stringify(bundle)]).size > 128 * 1024 * 1024) {
      report("helpBundleSize");
      AuditReview.message("helpBundleSize", true);
      return;
    }
    AuditReview.save("handover-discussion", bundle);
    savedCount = thread.count();
    displayDirty();
  });
  async function validateBundle(bundle) {
    if (Object.keys(bundle).length !== 4) throw Error("auditInvalid");
    const {packet, history, receipt} = bundle;
    await AuditPacket.inspect(packet);
    if (!thread.accepts(history, packet) || !receipt || Object.keys(receipt).length !== 5 ||
        receipt.type !== "edwall.audit.receipt.v1" || receipt.sha256 !== packet.sha256 ||
        receipt.count !== packet.payload.rows.length || !["duplicate","received"].includes(receipt.status) ||
        typeof receipt.nonce !== "string" || (receipt.nonce && !/^[0-9a-f]{32}$/.test(receipt.nonce))) {
      throw Error("auditInvalid");
    }
  }
  function lock(value) {
    busy = value;
    AuditHub.lock(value);
    for (const id of ["audit-open", "audit-save", "audit-receipt", "audit-toggle", "audit-bundle"]) byId(id).disabled = value;
  }
  async function receive(packet, nonce, port, discussion, archive = null, navigation = null) {
    lock(true);
    AuditReview.message("auditBusy");
    let response;
    try {
      const different = AuditReview.current()?.packet.sha256 !== packet?.sha256;
      if (archive) await validateBundle(archive);
      const result = await accept(packet, nonce, () =>
        !different || !!port || (!dirty() && !AuditComment.hasDraft()) || confirm(text("bundleReplace")));
      if (!result) {
        AuditReview.message("");
        return;
      }
      if (different) {
        savedCount = 0;
        priorReceipt = archive?.receipt ?? result.receipt;
      }
      AuditReview.load(result, navigation);
      navigation = null;
      if (archive) {
        thread.restore(archive.history);
        if (different) savedCount = thread.count();
      }
      displayDirty();
      try { history.replaceState({reviewOpen:true}, ""); } catch { /* local browsing restrictions */ }
      response = result.receipt;
    } catch (error) {
      const reason = failures.has(error.message) ? error.message : "auditInvalid";
      reportFailure(reason);
      AuditReview.message(reason, true);
      response = AuditPacket.receipt(nonce, packet?.sha256, 0, "rejected");
    } finally {
      navigation?.port.close();
      lock(false);
    }
    if (port) {
      try {
        port.postMessage(response);
        if (response.status === "rejected") port.close();
        else AuditComment.connect(port, response, discussion);
      } catch { port.close(); }
    }
  }
  open.addEventListener("click", () => file.click());
  file.addEventListener("change", async () => {
    const selected = file.files[0];
    file.value = "";
    if (busy || !selected) return;
    reportFailure = ReviewHelp.begin("helpOpen");
    lock(true);
    AuditReview.message("auditBusy");
    try {
      const value = await AuditPacket.read(selected);
      if (PortableCase.guard(value)) {
        lock(false);
        AuditReview.message("");
        await PortableCase.load(value);
        return;
      }
      if (value.schema === format) await receive(value.packet, "", null, false, value);
      else await receive(value, "");
    } catch (error) {
      lock(false);
      const reason = failures.has(error.message) ? error.message : "auditInvalid";
      reportFailure(reason);
      AuditReview.message(reason, true);
    }
  });
  if (!auditLaunch) {
    if (history.state?.reviewOpen) {
      AuditReview.show(true);
      AuditReview.message("bundleRestore");
    }
    return;
  }
  AuditReview.show(true);
  reportFailure = ReviewHelp.begin("helpTransfer");
  AuditReview.message("auditWaiting");
  const {nonce, sender} = auditLaunch;
  auditLaunch.sender = null;
  if (!sender || !globalThis.MessageChannel) {
    reportFailure("auditTimeout");
    AuditReview.message("auditTimeout", true);
    return;
  }
  const {port1, port2} = new MessageChannel();
  lock(true);
  let waiting = true;
  function end() {
    if (!waiting) return;
    waiting = false;
    clearTimeout(timer);
    port1.close();
    port2.close();
    lock(false);
    reportFailure("auditTimeout");
    AuditReview.message("auditTimeout", true);
  }
  const timer = setTimeout(end, 30000);
  window.addEventListener("pagehide", end, {once:true});
  port1.onmessageerror = end;
  port1.onmessage = event => {
    if (!waiting) return;
    waiting = false;
    clearTimeout(timer);
    port1.onmessage = null;
    const data = event.data;
    const valid = data?.type === "edwall.audit.send.v1" && data.nonce === nonce;
    const navigation = valid && event.ports.length === 1 && Array.isArray(data.anchors)
      ? {anchors:data.anchors, port:event.ports[0], sender} : null;
    if (!navigation) for (const port of event.ports) port.close();
    receive(valid ? data.packet : null, nonce, port1, valid && data.comments === 2, null, navigation);
  };
  try {
    sender.postMessage({type:"edwall.audit.ready.v1", nonce, comments:2, navigation:1}, "*", [port2]);
  } catch { end(); }
})();
