// Export only the ordered source keys from the verified review register.
// No costs, recipients, comments, login data or original files go to Hub.
const AuditHub = (() => {
  const button = byId("audit-hub-send");
  const status = byId("audit-hub-status");
  let packet, session, label = "", busy = false;
  function paint() {
    button.disabled = busy || !packet || !!session;
    status.textContent = label ? text(label) : "";
    status.classList.toggle("audit-error", ["hubLimit","hubUnavailable","hubRejected","hubUnconfirmed"].includes(label));
  }
  function finish(next) {
    session?.close();
    session = null;
    label = next;
    paint();
  }
  function bind(current) {
    packet = current;
    finish("");
  }
  function lock(value) {
    busy = value;
    if (busy) finish("");
    else paint();
  }
  function open() {
    if (session || !packet || busy) return;
    if (location.protocol !== "file:" || top !== window) return finish("hubUnavailable");
    const {scope, asOf, rows} = packet.payload;
    const tags = rows.map(row => row.id);
    if (tags.some(id => id.length > 240 || !id.trim())) return finish("hubLimit");
    const body = {schema:"edwall.handover.catalog.v1", scope, asOf, sha256:packet.sha256, tags};
    const bytes = new TextEncoder().encode(JSON.stringify(body)).buffer;
    if (bytes.byteLength > 32 * 1024 * 1024) return finish("hubLimit");
    const suite = /\/Apps\/Handover\/Handover\.html$/i.test(location.pathname);
    const target = new URL(suite ? "../../EDWall.html" : "EDWall.html", location.href);
    const nonce = Array.from(crypto.getRandomValues(new Uint8Array(16)),
      x => x.toString(16).padStart(2,"0")).join("");
    target.searchParams.set("lang", document.documentElement.lang);
    target.searchParams.set("ui", document.documentElement.dataset.interface === "eims" ? "eims" : "atlas");
    target.searchParams.set("theme", document.documentElement.dataset.theme);
    target.hash = "edwall-handover=" + nonce;
    const child = window.open(target.href, "_blank");
    if (!child) return finish("hubUnavailable");
    let port, timer;
    const task = session = {close() {
      window.removeEventListener("message", ready);
      port?.close();
      clearTimeout(timer);
    }};
    async function ready(event) {
      if (task !== session || !event.isTrusted || event.origin !== "null" || event.source !== child ||
          event.data?.type !== "edwall.portable.ready.v1" || event.data.nonce !== nonce ||
          event.data.receiver !== "Hub" || event.ports.length !== 1) return;
      window.removeEventListener("message", ready);
      clearTimeout(timer);
      port = event.ports[0];
      timer = setTimeout(() => finish("hubUnconfirmed"), 180000);
      try {
        const hash = await crypto.subtle.digest("SHA-256", bytes);
        if (task !== session) return;
        const sha256 = Array.from(new Uint8Array(hash), x => x.toString(16).padStart(2,"0")).join("");
        const count = tags.length;
        port.onmessageerror = () => { if (task === session) finish("hubUnconfirmed"); };
        port.onmessage = ({data}) => {
          if (task !== session) return;
          if (data?.type !== "edwall.portable.receipt.v1" || data.nonce !== nonce ||
              data.sha256 !== sha256 || Object.keys(data).length !== 5) return finish("hubUnconfirmed");
          if (data.status === "rejected" && data.count === 0) return finish("hubRejected");
          finish(data.status === "received" && data.count === count ? "hubReceived" : "hubUnconfirmed");
        };
        port.postMessage({type:"edwall.portable.send.v1", nonce, sender:"Handover", receiver:"Hub",
          sha256, bytes, standard:null, count}, [bytes]);
      } catch { if (task === session) finish("hubUnconfirmed"); }
    }
    window.addEventListener("message", ready);
    timer = setTimeout(() => finish("hubUnavailable"), 15000);
    label = "hubWaiting";
    paint();
  }
  button.addEventListener("click", () => {
    try { open(); } catch { finish("hubUnavailable"); }
  });
  byId("language").addEventListener("change", paint);
  window.addEventListener("pagehide", () => finish(""));
  return {bind, lock};
})();
