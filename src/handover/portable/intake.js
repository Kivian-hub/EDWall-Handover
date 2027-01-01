(() => {
  "use strict";
  const main = document.querySelector("main");
  const t = JSON.parse(main.dataset.labels), role = main.dataset.role;
  const fields = JSON.parse(main.dataset.fields);
  const labelFor = key => Object.hasOwn(fields, key) ? fields[key] : key;
  const $ = id => document.getElementById(id);
  let generation = 0, last = "", pending = false;
  function node(tag, value) {
    const el = document.createElement(tag);
    el.textContent = value;
    return el;
  }
  function clear() {
    generation++;
    last = "";
    $("q").value = "";
    $("tools").hidden = true;
    $("records").replaceChildren();
    $("totals").textContent = "";
    $("notice").textContent = t[4];
    $("again").hidden = false;
  }
  async function call(data) {
    const result = await fetch("/intake/action", {method:"POST", cache:"no-store",
      headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)});
    if (!result.ok) throw new Error("denied");
    return result.json();
  }
  function record(row) {
    const item = node("article", ""), list = node("dl", "");
    item.append(node("h2", row.fields.id || t[6]), list);
    for (const [key, value] of Object.entries(row.fields)) {
      const pair = node("div", "");
      pair.append(node("dt", labelFor(key)), node("dd", key === "status" ? labelFor(value) : value));
      list.append(pair);
    }
    const output = node("pre", ""), commands = node("section", "");
    output.setAttribute("role","status");
    const request = {key:row.key,epoch:row.epoch};
    for (const [action,label] of [["attachment",10],["history",11]]) {
      if (!row.available.includes(action)) continue;
      const button = node("button",t[label]);
      button.onclick = async () => {
        try { output.textContent = (await call({...request, action})).rows[0][action]; }
        catch { clear(); }
      };
      commands.append(button);
    }
    if (row.available.includes("verify") || row.available.includes("authorize")) {
      const form = node("form",""), reason = node("input",""), label = node("label",t[7]);
      reason.required = true;
      reason.maxLength = 256;
      label.append(reason);
      form.append(label,node("button", t[role === "R03" ? 8 : 9]));
      form.onsubmit = async event => {
        event.preventDefault();
        try {
          await call({...request,action:role === "R03" ? "verify" : "authorize",reason:reason.value});
          output.textContent = t[13];
        } catch { output.textContent = t[4]; }
      };
      commands.append(form);
    }
    item.append(commands, output);
    return item;
  }
  async function refresh() {
    const sequence = ++generation, query = $("q").value;
    pending = true;
    try {
      const {rows} = await call({action:query ? "search" : role === "R11" ? "filter" : "read",query});
      if (sequence !== generation) return;
      const snapshot = JSON.stringify(rows);
      if (last !== snapshot) {
        $("records").replaceChildren(...rows.map(record));
        const totals = $("totals");
        totals.textContent = "";
        if (role === "R14" && rows.length && rows.every(r => r.available.includes("count") &&
            ["accepted","returned"].includes(r.fields.status))) {
          totals.textContent = [fields.total+" "+rows.length, ...["accepted","returned"].map(status => {
            const n = rows.filter(r=>r.fields.status===status).length;
            return fields[status]+" "+n+" / "+rows.length+" ("+Math.round(n*100/rows.length)+"%)";
          })].join(" · ");
        }
        $("notice").textContent = rows.length ? "" : t[12];
        last = snapshot;
      }
      $("tools").hidden = false;
      $("again").hidden = true;
      $("export").disabled = !rows.length || !rows.every(row => row.available.includes("export"));
    } catch { if (sequence === generation) clear(); }
    finally { pending = false; }
  }
  $("q").oninput = refresh;
  $("export").onclick = async () => {
    try {
      const {rows} = await call({action:"export",query:$("q").value});
      const url = URL.createObjectURL(new Blob([JSON.stringify(rows.map(row => row.fields),null,2)], {type:"application/json"}));
      const link = node("a","");
      link.href = url;
      link.download = "Handover.json";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url),1000);
    } catch { clear(); }
  };
  $("assignment").onsubmit = async event => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    try {
      const result = await call({...data,epoch:Number(data.epoch),action:event.submitter.value});
      $("notice").textContent = t[19]+" · "+t[15]+" "+result.epoch;
      event.target.reset();
    } catch { $("notice").textContent = t[4]; }
  };
  window.addEventListener("pagehide",clear);
  window.addEventListener("pageshow",() => {if (role !== "R17") refresh();});
  setInterval(() => { if (last && !pending) refresh(); },1500);
})();
