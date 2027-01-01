"use strict";
// Optional offline browser check. Run against the extracted Portable release.
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {createHash} = require("node:crypto");
const assert = require("node:assert/strict");
const {chromium} = require("playwright-core");

const html = path.resolve(process.argv[2]);
const output = path.resolve(process.argv[3]);
const size = Number(process.argv[4] || 75);
assert.ok(Number.isInteger(size) && size >= 50 && size <= 100000);
fs.mkdirSync(output, {recursive:true});
const hash = value => createHash("sha256").update(JSON.stringify(value)).digest("hex");
const wrap = payload => ({schema:"edwall.audit.review.v1", sha256:hash(payload), payload});
function fixture(n) {
  const rows = Array.from({length:n}, (_,i) => ({
    id:"001-A-" + i, source:"1271.17", unit:"RUB", matches:1, joined:"1271.17", distribution:"unique",
    locators:["works.csv#B" + (i + 2), "assignees.csv#D" + (i + 2)],
    recipients:[{assignment:"A" + i, recipient:JSON.stringify(["CTR-" + i, "000-01", "<img src=x>"]), amount:"1271.1700"}],
  }));
  const total = (127117n * BigInt(n)).toString().replace(/(..)$/, ".$1");
  return {scope:"PS-01", asOf:"2026-12-26T18:35:00.123Z", profile:"PS-01@1.0.0",
    inputs:[{name:"works.csv",sha256:"a".repeat(64)},{name:"assignees.csv",sha256:"b".repeat(64)}],
    blocked:false, issues:[], review:null, rows,
    totals:[{id:"RUB", source:total, joined:total, assigned:total, ambiguous:"0.00", unassigned:"0.00"}]};
}

function save(name, packet) {
  const dest = path.join(output, name + ".json");
  fs.writeFileSync(dest, JSON.stringify(packet));
  return dest;
}

async function download(page, id, name) {
  const pending = page.waitForEvent("download");
  await page.click(id);
  const dest = path.join(output, name + ".json");
  await (await pending).saveAs(dest);
  return dest;
}

async function test() {
  const browser = await chromium.launch({headless:true, channel:process.env.EDWALL_CHROME || "msedge",
    args:["--disable-background-networking", "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]});
  try {
    const context = await browser.newContext({offline:true, serviceWorkers:"block", viewport:{width:1440,height:900}});
    const errors = [];
    context.on("page", p => p.on("pageerror", e => errors.push(e.message)));
    context.on("request", r => { if (/^https?:/.test(r.url())) errors.push(r.url()); });
    context.setDefaultTimeout(30000);
    const url = pathToFileURL(html).href;
    const sender = await context.newPage();
    const nonce = "a1".repeat(16);
    const base = fixture(2);
    base.review = {reviewer:"Engineer 01", reason:"Checked source entries"};
    const delivered = wrap(base);
    const harness = path.join(output, "sender.html");
    fs.writeFileSync(harness, "<button>Send</button><script>" +
      "let ref;function onReady(e){if(e.origin!=='null'||e.source!==ref||e.data.type!=='edwall.audit.ready.v1'||e.data.nonce!=='"+nonce+"')return;" +
      "const port=e.ports[0];port.onmessage=r=>{document.body.textContent=JSON.stringify(r.data);" +
      "if(r.data.type==='edwall.audit.comment.v1'){const {nonce,sha256,id}=r.data;" +
      "const ack={type:'edwall.audit.comment-receipt.v1',nonce,sha256,id,status:'received'};" +
      "port.postMessage({...ack,id:'another'});window.confirmComment=()=>port.postMessage(ack);}};" +
      "port.postMessage({type:'edwall.audit.send.v1',nonce:'"+nonce+"',packet:"+JSON.stringify(delivered).replaceAll("<", "\\u003c")+"});}" +
      "addEventListener('message',onReady);document.querySelector('button').onclick=()=>ref=open(" +
      JSON.stringify(url+"?lang=ru&theme=dark#audit="+nonce)+");</script>");
    await sender.goto(pathToFileURL(harness).href);
    const popup = sender.waitForEvent("popup");
    await sender.click("button");
    const page = await popup;
    await sender.waitForFunction(() => document.body.textContent.startsWith("{"));
    const result = JSON.parse(await sender.textContent("body"));
    assert.deepEqual(result,{type:"edwall.audit.receipt.v1",nonce,sha256:delivered.sha256,count:2,status:"received"});
    assert.equal(await page.evaluate(() => window.opener === null && !location.hash),true);
    assert.equal(await page.locator("#training").isVisible(),false);
    assert.equal(await page.locator("#global-nav").isVisible(),false);
    assert.match(await page.textContent("#audit-status"), /Локальная/);
    assert.match(await page.textContent("#audit-reviewer"), /Engineer 01/);
    assert.equal(await page.locator("#audit-detail img").count(),0);
    const receipt = await download(page,"#audit-receipt","receipt");
    assert.deepEqual(JSON.parse(fs.readFileSync(receipt)),result);
    const packet = await download(page,"#audit-save","reopened");
    assert.deepEqual(JSON.parse(fs.readFileSync(packet)),delivered);
    console.log("file: direct channel, matching receipt and original packet",result.sha256);
    await page.selectOption("#language","en");
    await page.locator("#audit-rows button").last().click();
    assert.equal(await page.textContent("#audit-comment-id"),"001-A-1");
    for (const value of ["   ", "x".repeat(1001)]) {
      await page.fill("#audit-comment",value);
      assert.ok(await page.isDisabled("#audit-comment-send"));
    }
    await page.fill("#audit-comment","  Inspect recipient A-02.  ");
    await page.click("#audit-comment-send");
    await sender.waitForFunction(() => !!window.confirmComment);
    const feedback = JSON.parse(await sender.textContent("body"));
    assert.deepEqual(feedback,{type:"edwall.audit.comment.v1",nonce,sha256:delivered.sha256,
      id:"001-A-1",comment:"Inspect recipient A-02."});
    assert.match(await page.textContent("#audit-comment-status"),/Waiting/);
    await sender.evaluate(() => window.confirmComment());
    await page.waitForSelector("#audit-comment-status:text('confirmed receipt')");
    assert.ok(await page.isDisabled("#audit-comment-send"));
    // A second sender negotiates v2 and records all frames on a private port.
    const peer = path.join(output, "discussion.html");
    fs.writeFileSync(peer, "<button>Start</button><script>let child;window.framesSeen=[];" +
      "addEventListener('message',e=>{if(e.source!==child||e.data.comments!==2)return;" +
      "const p=window.channel=e.ports[0];p.onmessage=m=>framesSeen.push(m.data);" +
      "p.postMessage({type:'edwall.audit.send.v1',comments:2,nonce:e.data.nonce,packet:" +
      JSON.stringify(delivered).replaceAll("<","\\u003c") + "});});" +
      "document.querySelector('button').onclick=()=>child=open(" + JSON.stringify(url+"?lang=en#audit="+nonce) +
      ");</script>");
    const source = await context.newPage();
    await source.goto(pathToFileURL(peer).href);
    const [review] = await Promise.all([source.waitForEvent("popup"),source.click("button")]);
    await source.waitForFunction(() => window.framesSeen.length === 1);
    const send = event => source.evaluate(data => channel.postMessage(data),event);
    const frame = {type:"edwall.audit.comment.v2",sha256:delivered.sha256,nonce,seq:1,
      item:{from:"Audit",id:"001-A-1",key:"a".repeat(32),clock:1,comment:"<img> instruction"}};
    for (const patch of [{nonce:""},{sha256:"b".repeat(64)},{seq:2},{item:{...frame.item,id:"unknown"}},
      {item:{...frame.item,from:"Handover"}}]) await send({...frame,...patch});
    await send(frame);
    await send(frame);
    await send({...frame,item:{...frame.item,comment:"altered"}});
    await source.waitForFunction(() => window.framesSeen.length === 3);
    await review.click("#audit-history button");
    assert.equal(await review.textContent("#audit-comment-id"),"001-A-1");
    assert.equal(await review.locator("#audit-history img").count(),0);
    for (let i=0; i<3; i++) {
      if (i === 2) await review.locator("#audit-rows button").first().click();
      await review.fill("#audit-comment","Same text");
      await review.click("#audit-comment-send");
    }
    await source.waitForFunction(() => window.framesSeen.length >= 6);
    const [,firstAck,repeatAck,...replies] = await source.evaluate(() => window.framesSeen);
    assert.deepEqual(firstAck,repeatAck);
    assert.equal(firstAck.key,frame.item.key);
    assert.deepEqual(replies.map(item => item.seq),[1,2,3]);
    assert.equal(new Set(replies.map(item => item.item.key)).size,3);
    assert.deepEqual(replies.map(item => item.item.id),["001-A-1","001-A-1","001-A-0"]);
    for (const {item,seq} of replies.reverse()) {
      const confirmed = {type:"edwall.audit.comment-receipt.v2",sha256:delivered.sha256,nonce,
        id:item.id,key:item.key,seq,status:"received"};
      await send({...confirmed,seq:99});
      await send(confirmed);
    }
    await review.waitForFunction(() => Array.from(document.querySelectorAll("#audit-history li"))
      .filter(li => li.textContent.includes("Receipt confirmed")).length === 3);
    const history = await download(review,"#audit-history-save","history");
    const data = JSON.parse(fs.readFileSync(history));
    assert.equal(data.comments.length,4);
    await review.setInputFiles("#audit-history-load",history);
    await review.waitForSelector("#audit-history-status:text('Imported')");
    assert.equal(await review.locator("#audit-history li").count(),4);
    await review.setInputFiles("#audit-history-load",save("invalid-order",{...data,comments:data.comments.reverse()}));
    await review.waitForSelector("#audit-history-status:text('rejected')");
    assert.equal(await review.locator("#audit-history li").count(),4);
    await review.close();
    await source.close();
    console.log("v2 discussion, duplicate replay, ordering, stale frames and reverse acknowledgments passed");
    async function read(file, pattern) {
      await page.setInputFiles("#audit-file",file);
      await page.waitForFunction(() => !document.querySelector("#audit-open").disabled);
      const message = await page.textContent("#audit-message");
      assert.match(message, pattern);
    }
    await read(packet,/Already received/);
    await read(save("conflict",wrap({...base,review:null})),/Conflict/);
    const privateInput = {...delivered,payload:{...base,scope:"Alice@example.org D:\\Secret\\Motor.xlsx"},sha256:"b".repeat(64)};
    await read(save("private-record",privateInput),/SHA-256/);
    const help = page.locator("#review-help"), note = help.locator("pre");
    assert.equal(await note.textContent(),"");
    assert(await help.locator("button").isDisabled());
    await help.locator("summary").press("Enter");
    let number;
    for (const lang of ["ru","en"]) {
      await page.selectOption("#language",lang);
      await help.locator("button:enabled").waitFor();
      const preview = await note.textContent();
      const id = preview.match(/\d{6}-\d{6}-\d{6}/)[0];
      assert.equal(id,number ?? id);
      number = id;
      assert.match(preview,lang === "ru" ? /Открытие отчёта Audit/ : /Open an Audit report/);
      assert.match(preview,/Handover Portable \d+\.\d+\.\d+/);
      assert(!/Alice|Secret|@|\.xlsx|private-record|auditDigest|[a-f0-9]{32}|file:|\\/.test(preview));
      const [file] = await Promise.all([page.waitForEvent("download"),help.locator("button").press("Enter")]);
      assert.equal(file.suggestedFilename(),"Handover-"+id+".txt");
      assert.equal(fs.readFileSync(await file.path(),"utf8"),preview);
      await file.saveAs(path.join(output,"support-"+lang+".txt"));
    }
    console.log("Support note matches preview in two languages and excludes names, paths, hashes and project data");
    const duplicate = fixture(2);
    duplicate.rows[1].id = duplicate.rows[0].id;
    await read(save("bad-id",wrap(duplicate)), /Rejected/);
    assert.equal(await help.evaluate(el=>el.open),false);
    assert.equal(await note.textContent(),"");
    await help.locator("summary").press("Enter");
    await help.locator("button:enabled").waitFor();
    assert(!(await note.textContent()).includes(number));
    const blocked = fixture(2);
    blocked.asOf = "2026-12-26T18:36:00Z";
    blocked.blocked = true;
    blocked.issues = ["UNASSIGNED"];
    Object.assign(blocked.rows[1],{distribution:"unassigned", recipients:[], matches:0});
    Object.assign(blocked.totals[0],{assigned:"1271.17", unassigned:"1271.17"});
    const brokenText = fixture(2);
    brokenText.asOf = blocked.asOf;
    brokenText.rows[0].id = "M-102-\uD800";
    await read(save("incomplete-id",wrap(brokenText)),/Rejected/);
    assert.equal(await page.textContent("#audit-sha"),delivered.sha256);
    await read(save("bad-review",wrap({...blocked,review:base.review})),/Rejected/);
    await read(save("bad-totals",wrap({...blocked,totals:base.totals})),/reconcile/);
    assert.equal(await page.textContent("#audit-sha"),delivered.sha256);
    await read(save("blocked",wrap(blocked)),/Packet received/);
    assert(await help.isHidden());
    assert.equal(await note.textContent(),"");
    await page.selectOption("#audit-filter","unassigned");
    // Ctrl+K must work in either keyboard layout without taking over
    // browser or OS shortcuts with additional modifiers.
    for (const key of ["k", "л"]) {
      for (const modifiers of [{shiftKey:true}, {altKey:true}, {}]) {
        await page.focus("#audit-comment");
        const observed = await page.evaluate(({key, modifiers}) => {
          const event = new KeyboardEvent("keydown", {bubbles:true, cancelable:true,
            ctrlKey:true, code:"KeyK", key, ...modifiers});
          document.activeElement.dispatchEvent(event);
          return [event.defaultPrevented, document.activeElement.id];
        }, {key, modifiers});
        assert.deepEqual(observed, Object.keys(modifiers).length ?
          [false,"audit-comment"] : [true,"audit-search"]);
      }
    }
    await page.fill("#audit-comment","Manual review");
    assert.ok(await page.isDisabled("#audit-comment-send"));
    const manual = await download(page,"#audit-comment-save","comment");
    assert.deepEqual(JSON.parse(fs.readFileSync(manual)),{type:"edwall.audit.comment.v1",nonce:"",
      sha256:hash(blocked),id:"001-A-1",comment:"Manual review"});
    assert.equal(await page.textContent("#audit-count"),"1 / 2");
    assert.match(await page.textContent("#audit-status"),/Blocked/);
    await page.screenshot({path:path.join(output,"blocked.png")});
    const large = fixture(size);
    large.asOf = "2026-12-26T18:37:00Z";
    const file = save("large",wrap(large));
    const start = Date.now();
    // A manual download may be cancelled. Replacing the draft needs an explicit choice.
    let question;
    page.once("dialog", async dialog => { question = dialog.message(); await dialog.dismiss(); });
    await read(file,/^$/);
    assert.match(question,/unsaved comments/);
    assert.equal(await page.inputValue("#audit-comment"),"Manual review");
    assert.equal(await page.textContent("#audit-count"),"1 / 2");
    page.once("dialog", dialog => dialog.accept());
    await read(file,/Packet received/);
    console.log("rows",size,"bytes",fs.statSync(file).size,"import ms",Date.now()-start);
    assert.equal(await page.locator("#audit-rows tr").count(),25);
    await page.click("#audit-next");
    assert.match(await page.textContent("#audit-detail"),/001-A-25/);
    await page.fill("#audit-jump",String(Math.ceil(size/25)));
    await page.press("#audit-jump","Enter");
    assert.equal(await page.locator("#audit-rows tr:last-child button").textContent(),"001-A-"+(size-1));
    await page.fill("#audit-search","CTR-"+(size-1));
    assert.equal(await page.textContent("#audit-count"),"1 / "+size);
    assert.match(await page.textContent("#audit-detail"),/000-01/);
    assert.match(await page.textContent("#audit-detail"),new RegExp("works.csv#B"+(size+1)));
    for (const [language,theme,width] of [["en","light",1440],["ru","dark",800],["ru","light",683]]) {
      await page.setViewportSize({width,height:900});
      await page.selectOption("#language",language);
      await page.selectOption("#theme",theme);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),String(width));
      assert.equal(await page.textContent("#audit-count"),"1 / "+size);
      await page.screenshot({path:path.join(output,"review-"+width+".png"),fullPage:true});
    }
    // Test an extracted Suite in isolation. Never overwrite the user's Hub.
    const root = path.join(output, "suite"), folder = path.join(root,"Apps","Handover");
    fs.mkdirSync(folder,{recursive:true});
    const senderFile = path.join(folder,"Handover.html");
    fs.copyFileSync(html,senderFile);
    const hub = path.join(root,"EDWall.html");
    function receiver(malformed) {
      fs.writeFileSync(hub, "<script>const sender=opener;window.opener=null;" +
        "const nonce=location.hash.split('=')[1],ch=new MessageChannel();" +
        "sender.postMessage({type:'edwall.portable.ready.v1',nonce:'wrong',receiver:'Hub'},'*',[new MessageChannel().port2]);" +
        "ch.port1.onmessage=({data})=>{window.received=data;window.payload=JSON.parse(new TextDecoder().decode(data.bytes));" +
        "ch.port1.postMessage({type:'edwall.portable.receipt.v1',nonce,status:'received',count:data.count,sha256:" +
        (malformed ? "'bad'" : "data.sha256") + "});};" +
        "sender.postMessage({type:'edwall.portable.ready.v1',nonce,receiver:'Hub'},'*',[ch.port2]);</script>");
    }
    const app = await context.newPage();
    await app.goto(pathToFileURL(senderFile).href+"?lang=en&theme=dark");
    assert(await app.isHidden("#audit-hub-send"));
    await app.setInputFiles("#audit-file",file);
    await app.waitForSelector("#audit-hub-send:enabled");
    await app.fill("#audit-search","CTR-"+(size-1));
    for (const malformed of [true,false]) {
      const style = malformed ? "eims" : "atlas";
      await app.selectOption("#interface", style);
      assert.equal(await app.inputValue("#audit-search"), "CTR-"+(size-1));
      receiver(malformed);
      const [target] = await Promise.all([app.waitForEvent("popup"),app.click("#audit-hub-send")]);
      assert(target.url().startsWith(pathToFileURL(hub).href+"?lang=en&ui="+style+"&theme=dark#edwall-handover="));
      await app.locator("#audit-hub-status").filter({hasText:malformed?"unconfirmed":"confirmed receipt"}).waitFor();
      const result = await target.evaluate(() => ({body:payload, count:received.count,
        sha256:received.sha256, sender:received.sender, receiver:received.receiver, standard:received.standard}));
      assert.equal(result.count,size);
      assert.equal(result.sender,"Handover");
      assert.equal(result.receiver,"Hub");
      assert.equal(result.standard,null);
      assert.equal(result.sha256,hash(result.body));
      assert.deepEqual(result.body,{schema:"edwall.handover.catalog.v1",scope:large.scope,asOf:large.asOf,
        sha256:hash(large),tags:large.rows.map(r => r.id)});
      await target.close();
    }
    // Equipment tags in an Audit packet can differ from the reconciliation IDs.
    const linked=fixture(2);
    linked.rows[1].tag="M-105";
    const registry={schema:"edwall.document-links.v1",project:"Station",events:[{
      id:"mention-one",parent:"",tag:"M-105",document:"Drawing.pdf",revision:"04",origin:"mention",module:"Audit",
      sha256:"e".repeat(64),page:3,fragment:"Equipment M-105",locator:"A6",note:"",author:"",at:"",action:"found"
    }]};
    linked.documentLinks={registry,sha256:hash(registry)};
    await app.setInputFiles("#audit-file",save("linked",wrap(linked)));
    await app.waitForSelector("#audit-links button");
    await app.fill("#audit-search","Drawing.pdf");
    assert.equal(await app.textContent("#audit-count"),"1 / 2");
    assert.match(await app.textContent("#audit-detail"),/Drawing.pdf/);
    await app.click("#audit-links button");
    const dialog=app.locator("dialog[open]");
    await dialog.locator("article").filter({hasText:"Drawing.pdf"}).waitFor();
    assert.equal(await dialog.getByRole("button",{name:"Reject",exact:true}).count(),0);
    await dialog.getByRole("button",{name:"Close",exact:true}).click();
    const [linkedTarget]=await Promise.all([app.waitForEvent("popup"),app.click("#audit-hub-send")]);
    await app.locator("#audit-hub-status").filter({hasText:"confirmed receipt"}).waitFor();
    const body=await linkedTarget.evaluate(()=>payload);
    assert.deepEqual(body,{schema:"edwall.handover.catalog.v1",scope:linked.scope,asOf:linked.asOf,
      sha256:hash(linked),tags:linked.rows.map(r=>r.id),linkTags:[null,"M-105"],documentLinks:linked.documentLinks});
    await linkedTarget.close();
    console.log("Scoped link history, search, read-only view and split row/tag transfer passed.");
    await app.close();
    console.log("Hub verified all IDs in source order, privacy, scope and receipt binding",size);
    const anchor = {project:"Water",site:"North",tag:"M-102",position:"M-102",instance:"SN-001",
      revision:"A",document:"Motor",cell:"works.csv#B2",source:base.inputs[0].sha256,standard:null};
    for (const [caseName, candidate] of [["valid",anchor],["extra",{...anchor,comment:"private"}],
      ["source",{...anchor,source:base.inputs[1].sha256}],["cell",{...anchor,cell:"works.csv#B3"}],
      ["revision",{...anchor,revision:""}],["standard",{...anchor,standard:{revision:"R1"}}]]) {
      const markup = `<button>Review</button><script>
        let child;const link = new MessageChannel();
        document.querySelector("button").onclick=()=>child=open(${JSON.stringify(pathToFileURL(senderFile).href+"?lang=en#audit="+nonce)});
        onmessage=e=>{
          if(e.source!==child||e.data.navigation!==1||e.data.nonce!=="${nonce}") return;
          e.ports[0].postMessage({type:"edwall.audit.send.v1",nonce:e.data.nonce,
            packet:${JSON.stringify(delivered).replaceAll("<","\\u003c")},anchors:[${JSON.stringify(candidate)},null]},[link.port2]);
        };
        window.revoke=()=>link.port1.postMessage({revoke:"denied"});
      </script>`;
      const launch = path.join(output,"review-"+caseName+".html");
      fs.writeFileSync(launch,markup);
      await sender.goto(pathToFileURL(launch).href);
      const [review] = await Promise.all([sender.waitForEvent("popup"),sender.click("button")]);
      await review.locator("#audit-hub-send:enabled").waitFor();
      assert.equal(await review.isVisible("#hub-source-hint"), caseName === "valid");
      if (caseName === "valid") {
        await review.fill("#audit-search","M-102");
        assert.equal(await review.textContent("#audit-count"), "1 / 2");
        assert((await review.innerText("#audit-detail")).includes("SN-001"));
        const copy = await download(review,"#audit-save","original-review");
        assert.deepEqual(JSON.parse(fs.readFileSync(copy)),delivered);
        await sender.evaluate(()=>window.revoke());
        await review.locator("#hub-source-hint").waitFor({state:"hidden"});
        assert.equal(await review.inputValue("#audit-search"),"");
      }
      assert(!(await review.innerText("#audit-detail")).includes("SN-001"));
      assert((await review.innerText("#audit-hub-status")).includes("no longer available"));
      await review.close();
    }
    console.log("Exact source bindings, archive compatibility, rejection and revocation passed");
    await page.click("#audit-toggle");
    assert.equal(await page.locator("#audit-review").isVisible(),false);
    assert.equal(await page.locator("#passport").isVisible(),true);
    await page.click("#audit-toggle");
    const saved = await download(page,"#audit-save","large-restored");
    assert.ok(fs.readFileSync(saved).equals(fs.readFileSync(file)));
    await page.reload();
    await page.selectOption("#language","en");
    await read(saved,/Packet received/);
    assert.equal(await page.textContent("#audit-count"),size+" / "+size);
    assert.deepEqual(errors,[]);
    console.log("Offline receiver checks passed");
  } finally { await browser.close(); }
}
test().catch(error => { console.error(error); process.exitCode = 1; });
