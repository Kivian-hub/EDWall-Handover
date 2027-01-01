// Row references are temporary and require a separate live channel from Audit.
// The catalog can include link history and notes. It omits the reconciliation conversation and files.
const AuditHub = (() => {
  const button = byId("audit-hub-send");
  const status = byId("audit-hub-status");
  let packet, session, label = "", busy = false;
  let reportSend, caseLabel="";
  const caseStatus=byId("case-hub-status");
  const browse = byId("hub-reference"), picker = byId("hub-reference-file"), back = byId("hub-return");
  let channel, search, catalog, navigation, pending, selected;
  const reasons = new Set(["denied","project","revision","document","missing","unavailable"]);
  const address = row => navigation?.byRow.get(row);
  const fields = a => [
    ["hubProject",a.project],["hubSite",a.site],["hubTag",a.tag],["hubPosition",a.position],
    ["hubAsset",a.instance],["hubDoc",a.document],["hubRevision",a.revision],["hubCell",a.cell],
    ["hubStandard",a.standard?.revision ?? text("hubUnknown")]
  ];
  function matches(row, hit) {
    const a = address(row);
    return !!a && fields(a).some(([,value]) => hit(value));
  }
  function validAddress(a, row) {
    if (a === null) return true;
    const plain = (value, keys) => value && Object.getPrototypeOf(value) === Object.prototype &&
      Object.keys(value).length === keys.length && keys.every(k => Object.hasOwn(value,k));
    const valid = value => typeof value === "string" && value.trim() && value.length <= 240 && !/[\x00-\x1f\x7f-\x9f]/u.test(value);
    const keys = ["project","site","tag","position","instance","document","revision","cell","source"];
    const requirements = ["revision","publicationSha256","stageId","classId","propertyId","requirementId"];
    return plain(a, [...keys,"standard"]) && keys.every(k => valid(a[k])) &&
      a.source === packet.payload.inputs[0].sha256 && a.cell === row.locators[0] &&
      (!packet.payload.documentLinks || (a.project===packet.payload.documentLinks.registry.project && a.tag===(row.tag??row.id))) &&
      (a.standard === null || (plain(a.standard, requirements) && requirements.every(k => valid(a.standard[k])) &&
        /^[0-9a-f]{64}$/.test(a.standard.publicationSha256)));
  }
  function cancelRequest(notify = true) {
    if (pending) {
      clearTimeout(pending.timer);
      if (notify) pending.port.postMessage({cancel:true});
      pending.reply.close();
      pending.port.close();
      pending = null;
    }
  }
  function clearSource(reason) {
    if (!navigation) return;
    navigation.port.close();
    navigation = null;
    if (reason) {
      channel?.postMessage({type:"edwall.handover.revoke.v1",catalog,reason});
      session?.revoke?.(reason);
    }
    detach();
    finish(reason ? "hubRevoked" : "");
    if (reason) {
      byId("audit-search").value = "";
      AuditReview.filter();
    }
  }
  function connect(link) {
    const {anchors,port} = link;
    const rows = packet.payload.rows;
    if (anchors.length !== rows.length || !anchors.some(Boolean) ||
        !rows.every((row,i) => validAddress(anchors[i],row))) {
      port.close();
      return finish("hubRevoked");
    }
    // Account for the exact UTF-8 size in bounded batches before serializing a
    // large cross-window message. No identifiers may be shortened to make it fit.
    const {scope,asOf} = packet.payload;
    const encode = value => new TextEncoder().encode(JSON.stringify(value)).length;
    const header = {schema:"edwall.handover.catalog.v2",scope,asOf,sha256:packet.sha256,tags:[],anchors:[]};
    let bytes = encode(header);
    for (let index=0; index<rows.length; index+=256) {
      bytes += encode(anchors.slice(index,index+256)) + encode(rows.slice(index,index+256).map(r=>r.id))
        - 4 + (index ? 2 : 0);
      if (bytes > 32 * 1024 * 1024) {
        port.close();
        return finish("hubLimit");
      }
    }
    navigation = {...link, byRow:new WeakMap(rows.map((row,i) => [row, anchors[i]]))};
    port.onmessage = ({data}) => {
      if (navigation?.port === port && reasons.has(data?.revoke)) clearSource(data.revoke);
    };
    port.onmessageerror = () => { if (navigation?.port === port) clearSource("denied"); };
  }
  function returnToSearch(row) {
    if (!search || search.closed) {
      detach();
      label = "hubUnavailable";
      paint();
      return;
    }
    channel.postMessage({type:"edwall.handover.back.v1",catalog,...row});
    search.focus();
  }
  function forward({module,position,tag}, reply) {
    if (!Number.isSafeInteger(position) || position < 1) {
      reply.postMessage({selected:false,reason:"missing"});
      reply.close();
      return;
    }
    const row = packet.payload.rows[position-1];
    const anchor = row && address(row);
    function reject(reason) {
      reply.postMessage({selected:false,reason});
      reply.close();
    }
    if (!navigation || navigation.sender.closed) return reject("unavailable");
    if (!anchor || row.id !== tag) return reject("missing");
    if (module === "Standard" && !anchor.standard) return reject("revision");
    const {port1:port,port2} = new MessageChannel();
    const request = pending = {reply,port};
    function fail(reason) {
      if (pending !== request) return;
      reject(reason);
      cancelRequest();
      if (reason === "denied") clearSource(reason);
    }
    request.timer = setTimeout(() => fail("unavailable"), 5000);
    reply.onmessage = ({data}) => {
      if (pending === request && data?.cancel === true) cancelRequest();
    };
    reply.onmessageerror = () => { if (pending === request) cancelRequest(); };
    port.onmessageerror = () => fail("unavailable");
    port.onmessage = ({data}) => {
      if (pending !== request) return;
      if (request.confirmed) {
        if (data?.back === true) {
          returnToSearch({position,tag});
          cancelRequest(false);
        }
        return;
      }
      if (data?.selected !== true) return fail(reasons.has(data?.reason) ? data.reason : "missing");
      clearTimeout(request.timer);
      request.confirmed = true;
      reply.postMessage({selected:true});
      if (module === "Standard") cancelRequest(false);
      else navigation.sender.focus();
    };
    try {
      navigation.port.postMessage({schema:"edwall.source.v1",module,packet:packet.sha256,position,tag,anchor},[port2]);
    } catch { fail("unavailable"); }
  }
  function detach() {
    cancelRequest();
    channel?.close();
    channel = search = catalog = selected = null;
    back.hidden = true;
  }
  function locate(tag, position) {
    if (!Number.isSafeInteger(position) || position < 1 || typeof tag !== "string"
        || !tag.trim() || packet.payload.rows[position-1]?.id !== tag) return "hubMissing";
    AuditReview.show(true);
    AuditReview.selectRow(tag);
    return "hubRow";
  }
  function readReference(data) {
    const {project,record} = data ?? {};
    if (data?.schema !== "edwall.hub.launch/1" || data.purpose !== "reference"
        || data.module !== "Handover" || !record || record.attribute !== "Tag") return "hubInvalid";
    if (project?.site !== "Handover" || project.id !== "Audit-"+packet.sha256.slice(0,16)
        || record.document !== "Audit "+packet.sha256) return "hubWrong";
    if (project.revision !== packet.payload.asOf || record.revision !== packet.payload.asOf) return "hubDate";
    const match = /^Handover #([1-9][0-9]{0,5})$/.exec(record.evidence);
    return match ? locate(record.tag, Number(match[1])) : "hubInvalid";
  }
  browse.onclick = () => picker.click();
  picker.onchange = async () => {
    const file = picker.files[0], current = packet;
    picker.value = "";
    if (!file || busy || !current) return;
    const report = ReviewHelp.begin("helpReference");
    let data;
    try {
      if (file.size <= 16384) data = JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer()));
    } catch { /* No change to the review on invalid input. */ }
    if (busy || packet !== current) return;
    back.hidden = true;
    label = readReference(data);
    report(label);
    paint();
  };
  back.onclick = () => { if (selected) returnToSearch(selected); };
  function enableLookup(port, child, digest) {
    detach();
    channel = port;
    search = child;
    catalog = digest;
    const current = packet;
    channel.onmessage = event => {
      const {data,ports} = event;
      if (channel !== port || busy || packet !== current || child.closed || ports.length !== 1
          || data?.catalog !== digest) return;
      cancelRequest();
      selected = null;
      back.hidden = true;
      if (data.type === "edwall.handover.source.v1" && Object.keys(data).length === 5 &&
          ["Audit","Standard"].includes(data.module)) return forward(data,ports[0]);
      if (data.type !== "edwall.handover.locate.v1" || Object.keys(data).length !== 4) return;
      label = locate(data.tag, data.position);
      back.hidden = label !== "hubRow";
      if (!back.hidden) selected = {position:data.position,tag:data.tag};
      paint();
      ports[0].postMessage({selected: !back.hidden});
      ports[0].close();
    };
  }
  function paint() {
    byId("hub-source-hint").hidden = !navigation;
    browse.disabled = busy || !packet;
    button.disabled = busy || !packet || !!session;
    status.textContent = label ? text(label) : "";
    caseStatus.textContent = caseLabel ? text(caseLabel) : "";
    caseStatus.classList.toggle("audit-error",!!caseLabel && !["hubReceived","hubWaiting"].includes(caseLabel));
    status.classList.toggle("audit-error", ["hubWrong","hubInvalid","hubMissing","hubDate","hubLimit","hubUnavailable","hubRejected","hubUnconfirmed","hubRevoked"].includes(label));
  }
  function finish(next) {
    const forCase=session?.forCase;
    session?.close();
    session = null;
    reportSend?.(next);
    reportSend = null;
    if (forCase) caseLabel=next;
    else label = next;
    paint();
  }
  function bind(current, link) {
    if (packet === current && !link) return;
    // Only a validated replacement revokes the old source. Busy reads must
    // still listen for revocations from Audit, including during a file read.
    clearSource("project");
    detach();
    finish("");
    packet = current;
    if (link) connect(link);
    if (!link || navigation) finish("");
  }
  function lock(value) {
    busy = value;
    paint();
  }
  function open() {
    if (session || !packet || busy) return;
    if (location.protocol !== "file:" || top !== window) return finish("hubUnavailable");
    const {scope, asOf, rows} = packet.payload;
    const tags = rows.map(row => row.id);
    if (tags.some(id => id.length > 240 || !id.trim())) return finish("hubLimit");
    const body = {schema:"edwall.handover.catalog.v1", scope, asOf, sha256:packet.sha256, tags};
    if (navigation) {
      if (navigation.sender.closed) return clearSource("unavailable");
      body.schema = "edwall.handover.catalog.v2";
      body.anchors = navigation.anchors;
    }
    if (packet.payload.documentLinks) {
      body.documentLinks = packet.payload.documentLinks;
      if (rows.some(row=>row.tag !== undefined)) body.linkTags=rows.map(row=>row.tag ?? null);
    }
    launch(body,false);
  }
  function fromCase(body) {
    if(session || busy) throw new Error("caseBusy");
    launch(body,true);
  }
  function launch(body,forCase) {
    if(forCase) {
      session={forCase,close(){}};
      if(location.protocol!=="file:" || top!==window) return finish("hubUnavailable");
    }
    const {tags}=body;
    if(tags.some(tag=>tag.length>240)) return finish("hubLimit");
    const bytes = new TextEncoder().encode(JSON.stringify(body)).buffer;
    if (bytes.byteLength > 32 * 1024 * 1024) return finish("hubLimit");
    const suite = /\/Apps\/Handover\/Handover\.html$/i.test(location.pathname);
    const target = new URL(suite ? "../../EDWall.html" : "EDWall.html", location.href);
    const nonce = Array.from(crypto.getRandomValues(new Uint8Array(16)),
      x => x.toString(16).padStart(2,"0")).join("");
    target.searchParams.set("lang", document.documentElement.lang);
    target.searchParams.set("ui", ["studio","eims"].includes(document.documentElement.dataset.interface) ? document.documentElement.dataset.interface : "atlas");
    target.searchParams.set("theme", document.documentElement.dataset.theme);
    target.hash = "edwall-handover=" + nonce;
    const child = window.open(target.href, "_blank");
    if (!child) return finish("hubUnavailable");
    let port, timer, lookup;
    const task = session = {forCase,revoke(reason) {
      if(forCase) return;
      lookup?.port1.postMessage({type:"edwall.handover.revoke.v1",catalog:task.digest,reason});
    }, close() {
      window.removeEventListener("message", ready);
      port?.close();
      lookup?.port1.close();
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
        task.digest = sha256;
        const count = tags.length;
        port.onmessageerror = () => { if (task === session) finish("hubUnconfirmed"); };
        port.onmessage = ({data}) => {
          if (task !== session) return;
          if (data?.type !== "edwall.portable.receipt.v1" || data.nonce !== nonce ||
              data.sha256 !== sha256 || Object.keys(data).length !== 5) return finish("hubUnconfirmed");
          if (data.status === "rejected" && data.count === 0) return finish("hubRejected");
          const received = data.status === "received" && data.count === count;
          if (received && !forCase) {
            if (navigation && channel) channel.postMessage({type:"edwall.handover.revoke.v1",catalog,reason:"project"});
            enableLookup(lookup.port1, child, sha256);
            lookup = null;
          }
          finish(received ? "hubReceived" : "hubUnconfirmed");
        };
        if (!forCase) lookup = new MessageChannel();
        port.postMessage({type:"edwall.portable.send.v1", nonce, sender:"Handover", receiver:"Hub",
          sha256, bytes, standard:null, count}, forCase ? [bytes] : [bytes,lookup.port2]);
      } catch { if (task === session) finish("hubUnconfirmed"); }
    }
    window.addEventListener("message", ready);
    timer = setTimeout(() => finish("hubUnavailable"), 15000);
    if(forCase) caseLabel="hubWaiting";
    else label = "hubWaiting";
    paint();
  }
  button.addEventListener("click", () => {
    if (session || !packet || busy) return;
    reportSend = ReviewHelp.begin("helpSend");
    try { open(); } catch { finish("hubUnavailable"); }
  });
  byId("language").addEventListener("change", paint);
  window.addEventListener("pagehide", () => { clearSource("unavailable"); detach(); finish(""); });
  function closeCase() {
    if(session?.forCase) finish("");
    caseLabel="";paint();
  }
  return {bind, lock, address, fields, matches,fromCase,closeCase};
})();
