"use strict";
// Run on the extracted release in an offline browser. Only the second fixture
// replaces the embedded synthetic data, leaving every line of JS and CSS intact.
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const {chromium} = require("playwright-core");
const html = path.resolve(process.argv[2]), output = path.resolve(process.argv[3]);
fs.mkdirSync(output,{recursive:true});
const dest = file => path.join(output,file);
const fileUrl = file => pathToFileURL(file).href;
const checksum = obj => createHash("sha256").update(JSON.stringify(obj)).digest("hex");
const input = obj => ({name:"Alice-private.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(obj))});
const bad = input({reviewer:"alice@example.org",comment:"D:\\Secret\\design.docx",sha256:"a".repeat(64)});
const internal = /Synthetic data · Prototype|Синтетические данные · Прототип|\b(?:DEMO-(?:POLICY|ISSUE|DECISION|REVIEWER)|HO-SYN|E0[14]|E1[67]|reportunknown|undefined|helpHistoryInvalid|stateInvalid)\b/;
const leaked = /alice|@|Secret|\.docx|private\.json|[a-f0-9]{32}|file:|\\/i;

function extended() {
  const raw = fs.readFileSync(html,"utf8");
  const body = raw.match(/<script id="snapshot-data" type="application\/json">(.+?)<\/script>/)[1];
  const data = JSON.parse(body);
  const motor = data[1].entries.find(item => item.objectId === "EQ-007");
  const phrase = "Испытания оборудования · Engineering verification · ";
  motor.properties = Array.from({length:64},(_,i) => ({
    attributeId:"Field"+(1000+i)+" "+phrase.repeat(2),
    value:i === 0 ? "0" : i===1 ? "" : "Value"+(1000+i)+" "+phrase.repeat(2)+"End"+(1000+i),
    decisionId:"Review"+(1000+i),evidenceId:"Proof"+(1000+i)
  }));
  motor.documents = [
    {path:"Pump <1>.txt",status:"returned",evidenceId:"EV-01",owner:"Team 04",dueAt:"2026-03-01"},
    {path:"Pump <2>.txt",status:"approved"},
    {path:"Pump <3>.txt",status:"approved",applicability:"unknown"},
    {path:"Pump <4>.txt",applicability:"not-applicable",reason:""},
  ];
  motor.criticalIssues.push(...Array.from({length:54},(_,i)=>({
    id:"Finding"+(1000+i),met:false,reason:phrase.repeat(3)+"Conclusion"+(1000+i),
    owner:"Team 04",dueAt:"2026-03-01"
  })));
  motor.bindings = [];
  const result = dest("long-example.html");
  fs.writeFileSync(result,raw.replace(body,()=>JSON.stringify(data).replaceAll("<","\\u003c")));
  return result;
}
function incoming() {
  const rows = Array.from({length:52}, (_,i)=>({
    id:"Imported"+(1000+i), source:"1271.17", unit:"RUB", matches:1, joined:"1271.17", distribution:"unique",
    locators:["records.csv#B"+(i+2),"records.csv#C"+(i+2)],
    recipients:[{assignment:"Batch"+i, recipient:JSON.stringify(["Компания "+"LongRecipient".repeat(12),"000-01"]),amount:"1271.1700"}]
  }));
  const payload={scope:"Review 01",asOf:"2026-01-20T00:00:00Z",profile:"PS-01@1.0.0",blocked:false,issues:[],
    review:null,rows,inputs:[{name:"records.csv",sha256:"a".repeat(64)},{name:"equipment.csv",sha256:"b".repeat(64)}],
    totals:[{id:"RUB",source:"66100.84",joined:"66100.84",assigned:"66100.84",ambiguous:"0",unassigned:"0"}]};
  return {schema:"edwall.audit.review.v1",sha256:checksum(payload),payload};
}
async function download(page,selector,file) {
  const [save] = await Promise.all([page.waitForEvent("download"),page.press(selector,"Enter")]);
  await save.saveAs(dest(file));
  return save.suggestedFilename();
}
const helpIds = new Set();
async function help(page,step,lang,match) {
  const panel=page.locator("#review-help");
  const link=page.locator('[data-help-step="'+step+'"]');
  await link.waitFor();
  assert(!await panel.evaluate(el=>el.open));
  assert.equal(await panel.locator("pre").textContent(),"");
  await link.press("Enter");
  await panel.locator("summary:focus").waitFor();
  await panel.locator("button:enabled").waitFor();
  const preview = await panel.locator("pre").textContent();
  assert.match(preview,match);
  assert.doesNotMatch(preview,internal);
  assert.doesNotMatch(preview,leaked);
  const id=preview.match(/\d{6}-\d{6}-\d{6}/)[0];
  assert(!helpIds.has(id));
  helpIds.add(id);
  const file=step+"-"+lang+".txt";
  assert.equal(await download(page,"#review-help-save",file),"Handover-"+id+".txt");
  assert.equal(fs.readFileSync(dest(file),"utf8"),preview);
}
async function observe(page,width,name) {
  await page.setViewportSize({width,height:820});
  const issue = await page.evaluate(() => ({
    width:document.documentElement.scrollWidth,
    labels:Array.from(document.querySelectorAll("[data-text]")).filter(el=>!el.textContent.trim()).map(el=>el.dataset.text)
  }));
  assert.equal(issue.width,width,name+" horizontal overflow: "+JSON.stringify(issue));
  assert.deepEqual(issue.labels,[]);
  const text=await page.innerText("body");
  assert.doesNotMatch(text,internal);
  fs.writeFileSync(dest(name+".txt"),text);
}
async function pdf(page,name) {
  await page.pdf({path:dest(name+".pdf"),format:"A4",printBackground:true,preferCSSPageSize:true});
}
async function run() {
  const browser = await chromium.launch({channel:process.env.EDWALL_CHROME || "msedge",headless:true,
    args:["--disable-background-networking","--no-proxy-server","--host-resolver-rules=MAP * ~NOTFOUND"]});
  const errors=[];
  const long = extended();
  try {
    for (const lang of ["ru","en"]) {
      const ru = lang==="ru";
      const context=await browser.newContext({offline:true,serviceWorkers:"block"});
      context.setDefaultTimeout(6000);
      context.on("request",req=>{if (/^https?:/.test(req.url())) errors.push(req.url());});
      context.on("page",p=>{p.on("pageerror",e=>errors.push(e.message));p.on("console",m=>{
        if(["warning","error"].includes(m.type()))console.log(m.type(),m.text());
      });});
      const page=await context.newPage();
      for (const stress of [false,true]) {
        const type=(stress?"long":"sample")+"-"+lang;
        await page.goto(fileUrl(stress?long:html)+"?lang="+lang+"&theme=dark");
        await page.selectOption("#snapshot","1");
        const expired=ru?/Срок исключения истёк/:/exception has expired/;
        const group=page.locator("#readiness-rows tr").last();
        assert.match(await group.innerText(),stress?/0 \/ 55/:/0 \/ 1/);
        if (stress) await group.locator("button").press("Enter");
        assert.match(await page.innerText("#readiness-items"),expired);
        assert.match(await page.innerText("#readiness-items"),/EQ-007/);
        assert.match(await page.innerText("#readiness-items"),/2026-01-15/);
        assert.match(await page.innerText("#readiness-excluded"),/DOC-014/);
        if (stress) {
          assert.match(await page.innerText("#readiness-rows"),/63 \/ 64/);
          assert.match(await page.innerText("#readiness-rows"),/1 \/ 2/);
          assert.match(await page.innerText("#readiness-rows"),ru?/Применимость неизвестна 2/:/Applicability unknown 2/);
          await page.click("#readiness-next");
          assert.match(await page.innerText("#readiness-items"),/Conclusion1053/);
        }
        await page.fill("#search","L-014");
        await page.press("#readiness-items a","Enter");
        await page.locator("#passport-title:focus").waitFor();
        assert.match(await page.innerText("#passport"),expired);
        assert.match(await page.innerText("#passport"),/EQ-007/);
        await page.goBack();
        await page.locator("#readiness-items a:focus").waitFor();
        assert.equal(await page.inputValue("#search"),"L-014");
        if(stress) assert.match(await page.innerText("#readiness-items"),/Conclusion1053/);
        await page.fill("#search","M-007");
        for (const style of ["studio"]) {
          assert.equal(await page.locator("#interface").count(),0);
          for (const width of [1440,1024,800,683]) {
            await page.selectOption("#theme",width===683||width===1440?"dark":"light");
            await observe(page,width,type+"-"+style+"-"+width);
          }
        }
        await page.locator("#issuance-readiness").screenshot({path:dest(type+".png")});
        await pdf(page,"passport-"+type);
        const report="report-"+type+".html";
        const name=await download(page,"#readiness-save",report);
        assert.equal(name,ru?"Готовность к выдаче.html":"Issuance readiness.html");
        const copy=await context.newPage();
        await copy.goto(fileUrl(dest(report)));
        assert.equal(await copy.locator("script,button,form,img,input").count(),0);
        assert.equal(await copy.locator("html").getAttribute("lang"),lang);
        assert.deepEqual(await copy.locator("table:first-of-type tbody td").allTextContents(),
          await page.locator("#readiness-rows td").allTextContents());
        assert.match(await copy.innerText("body"),expired);
        if (stress) {
          assert.match(await copy.innerText("body"),/Conclusion1053/);
          assert.match(await copy.innerText("body"),/Team 04/);
          assert.match(await copy.innerText("body"),/Pump <1>.txt/);
        }
        await observe(copy,683,"report-"+type);
        await pdf(copy,"summary-"+type);
        await copy.close();
        console.log("Verified groups, snapshot, back, print, download",type);
      }
      await page.goto(fileUrl(html)+"?lang="+lang);
      await page.setInputFiles("#import",bad);
      await help(page,"helpView",lang,ru?/Импорт вида реестра/:/Import a register view/);
      const packet=incoming();
      await page.setInputFiles("#audit-file",input(packet));
      await page.locator("#audit-next:enabled").waitFor();
      assert(await page.isHidden("#review-help"));
      await page.click("#audit-next");
      await page.fill("#audit-comment","private-comment");
      await page.setInputFiles("#audit-history-load",bad);
      await help(page,"helpHistory",lang,ru?/Открытие истории обсуждения/:/Open discussion history/);
      assert.equal(await page.inputValue("#audit-comment"),"private-comment");
      const history={schema:"edwall.audit.comments.v2",sha256:packet.sha256,
        comments:[{key:"a".repeat(32),from:"Audit",id:"Imported1025",comment:"Review",clock:1}]};
      await page.setInputFiles("#audit-history-load",input(history));
      await page.locator("#review-help").waitFor({state:"hidden"});
      await observe(page,683,"received-"+lang);
      assert.match(await page.innerText("#audit-rows"),/Imported1025/);
      await page.emulateMedia({media:"print"});
      const selected = page.locator("#audit-rows tr.selected");
      assert.equal(await selected.evaluate(el=>getComputedStyle(el).backgroundColor),"rgb(226, 239, 233)");
      assert.equal(await selected.evaluate(el=>getComputedStyle(el).color),"rgb(19, 44, 40)");
      await pdf(page,"received-"+lang);
      await page.emulateMedia({media:"screen"});
      await page.fill("#audit-search","absent");
      await observe(page,800,"empty-"+lang);
      assert(await page.isVisible("#audit-empty"));
      await page.click("#audit-toggle");
      const copy="returned-"+lang+".html";
      await download(page,"#readiness-save",copy);
      assert.doesNotMatch(fs.readFileSync(dest(copy),"utf8"),/Imported10|alice|private-comment|records\.csv/);
      await context.close();
    }
    assert.deepEqual(errors,[]);
    console.log("Offline release, extended data, history and view checks passed. Unique support notes", helpIds.size);
  } finally {console.log("Errors",errors);await browser.close();}
}
run().catch(error=>{console.error(error);process.exitCode=1;});
