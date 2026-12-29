// Use the authenticated local workspace. Never cache project content in browser storage.
(async () => {
  const lang=document.documentElement.lang;
  const status=document.querySelector('[role="status"]');
  const host=document.getElementById("register");
  const endpoint="/collab/documents/state";
  const api=globalThis.EDWallLinks;
  const say=(en,ru)=>{status.textContent=lang==="ru"?ru:en;};
  let current, writable, view, pdf;
  function disable() {
    current=null;
    writable=false;
    view?.destroy();pdf?.destroy();
    say("Reopen this page to check access and load the latest links.",
        "Откройте страницу заново для проверки доступа и загрузки последних связей.");
  }
  async function read(reply) {
    if(!reply.ok) throw new Error("changed");
    const data=await reply.json();
    await api.open(data.documentLinks);
    return data;
  }
  try {
    const data=await read(await fetch(endpoint,{cache:"no-store"}));
    current=data.documentLinks;
    const picker=document.createElement("div");
    host.before(picker);
    api.projectPicker(picker,current.registry.project,data.hub,lang==="ru");
    writable=data.writable;
    async function save(state) {
        const next=await api.seal(state);
        const payload=JSON.stringify({base:current.sha256,...next});
        if(new TextEncoder().encode(payload).length>32*1024*1024) throw new Error("limit");
        try {
          const reply=await fetch(endpoint,{method:"POST",headers:{"Content-Type":"application/json"},body:payload});
          if(reply.status===400) throw new Error("invalid");
          const saved=await read(reply);
          if(saved.documentLinks.sha256!==next.sha256) throw new Error("changed");
          current=saved.documentLinks;
          writable=saved.writable;
          say("Saved in this revision.","Сохранено в этой редакции.");
        } catch(error) {
          if(error.message!=="invalid") disable();
          throw error;
        }
    }
    let sources=data.sources;
    const settings={module:"Handover",sources:()=>sources,connected:!!data.hub,language:()=>lang};
    pdf=globalThis.EDWallPDF.mount({...settings,host:document.getElementById("pdf"),
      project:()=>current?.registry.project || "",
      onLinks:writable ? async state=>{
        const permitted=api.select(state,data.tags);
        if(!permitted.events.length&&!permitted.editions?.length) throw new Error("project");
        await save(api.merge(current.registry,permitted));
        if(permitted.events.length!==state.events.length||permitted.editions?.length!==state.editions?.length) {
          say("Only tags in this revision were saved. Check the other matches in the PDF report.",
              "Сохранены только теги текущей редакции. Остальные совпадения проверьте в отчёте по PDF.");
        }
        view.refresh();
      } : undefined});
    view=api.mount({...settings,host,get:()=>current?.registry,readOnly:()=>!writable,
      onFile:async(file,revision)=>pdf.scan({name:file.name,revision,file}),
      set:save});
    view.show();
    if(data.hub){
      const tell=hub=>hub.online ? say("Linked through Hub","Подключено через Hub") :
        say("Hub offline. Showing saved links.","Hub недоступен. Показаны сохранённые связи.");
      tell(data.hub);
      let polling=false;
      const timer=setInterval(async()=>{
        if(!current || polling || document.hidden)return;
        polling=true;
        try{
          const reply=await fetch(endpoint,{cache:"no-store"});
          if([401,403].includes(reply.status)){disable();clearInterval(timer);return;}
          const fresh=await read(reply);
          if(!current)return;
          if(!fresh.hub){disable();clearInterval(timer);return;}
          if(JSON.stringify(fresh.hub.projects)!==JSON.stringify(data.hub.projects)){
            data.hub.projects=fresh.hub.projects;
            picker.replaceChildren();api.projectPicker(picker,current.registry.project,fresh.hub,lang==="ru");
          }
          sources=fresh.sources;
          if(current.sha256!==fresh.documentLinks.sha256){current=fresh.documentLinks;view.refresh();}
          tell(fresh.hub);
        }catch{say("Check the server connection.","Проверьте подключение к серверу.");}
        finally{polling=false;}
      },4000);
      window.addEventListener("pagehide",()=>clearInterval(timer));
    }
  } catch { disable(); }
  window.addEventListener("pagehide",disable);
})();
