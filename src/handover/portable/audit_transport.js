// A file URL has an opaque origin. The opener verifies our WindowProxy before
// sending anything. Only this private, single-use port accepts the packet.
(() => {
  const accept = AuditPacket.inbox();
  const open = byId("audit-open");
  const file = byId("audit-file");
  const failures = new Set(["auditSize", "auditTotalsError", "auditConflict", "auditDigest"]);
  let busy = false;
  function lock(value) {
    busy = value;
    AuditHub.lock(value);
    for (const id of ["audit-open", "audit-save", "audit-receipt", "audit-toggle"]) byId(id).disabled = value;
  }
  async function receive(packet, nonce, port, discussion) {
    lock(true);
    AuditReview.message("auditBusy");
    let response;
    try {
      const result = await accept(packet, nonce);
      AuditReview.load(result);
      response = result.receipt;
    } catch (error) {
      AuditReview.message(failures.has(error.message) ? error.message : "auditInvalid", true);
      response = AuditPacket.receipt(nonce, packet?.sha256, 0, "rejected");
    } finally {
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
    AuditComment.detach();
    lock(true);
    AuditReview.message("auditBusy");
    try {
      await receive(await AuditPacket.read(selected), "");
    } catch (error) {
      lock(false);
      AuditReview.message(failures.has(error.message) ? error.message : "auditInvalid", true);
    }
  });
  if (!auditLaunch) return;
  AuditReview.show(true);
  AuditReview.message("auditWaiting");
  const {nonce, sender} = auditLaunch;
  auditLaunch.sender = null;
  if (!sender || !globalThis.MessageChannel) {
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
    receive(valid ? data.packet : null, nonce, port1, valid && data.comments === 2);
  };
  try {
    sender.postMessage({type:"edwall.audit.ready.v1", nonce, comments:2}, "*", [port2]);
  } catch { end(); }
})();
