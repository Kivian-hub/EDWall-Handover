// A source package is immutable. Case edits are append-only events and are never
// silently written back to Audit. Each view has its own independent register.
const RegisterBridge = (() => {
  const api=globalThis.EDWallLinks, indexed=new WeakMap();
  function byTag(state) {
    if (!state) return new Map();
    if (!indexed.has(state)) {
      const index=new Map();
      for(const row of api.rows(state)) {
        if(row.historic||row.action==="remove")continue;
        if(!index.has(row.tag)) index.set(row.tag,[]);
        index.get(row.tag).push(row);
      }
      indexed.set(state,index);
    }
    return indexed.get(state);
  }
  async function open(sealed,allowed,project) {
    let state;
    try { state=await api.open(sealed); if(api.forHandover(state).events.length!==state.events.length) throw Error("unreviewed"); }
    catch { throw new Error("caseDamaged"); }
    if ((project!==undefined && project!==state.project) || !state.events.every(e=>allowed.has(e.tag)))
      throw new Error("caseLinkScope");
    return state;
  }
  function list(rows,limit=rows.length) {
    const names={found:"linkMention",linked:"linkManual",confirm:"linkConfirmed",
      reject:"linkRejected",remove:"linkRemoved"};
    const result=el("ul",{class:"document-links"});
    for(const row of rows.slice(0,limit)) {
      const fields=[row.document,row.revision && text("revision")+" "+row.revision,
        row.page && text("linkPage")+" "+row.page,api.displayLocator(row),row.fragment,
        text(row.conflict ? "linkConflict" : names[row.action]),row.module];
      result.append(el("li",null,fields.filter(Boolean).join(" · ")));
    }
    if (limit<rows.length) result.append(el("li",null,text("linksMore")+" "+rows.length));
    return el("div",null,el("h3",null,text("caseLinks")),result);
  }
  function mount(settings) {
    return api.mount({module:"Handover",language:()=>byId("language").value,...settings});
  }
  function matches(state,tag,hit) {
    return byTag(state).get(tag)?.some(row=>[row.document,row.revision,api.displayLocator(row),row.fragment].some(hit));
  }
  return {byTag,open,list,mount,matches};
})();
