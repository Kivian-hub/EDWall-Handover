"use strict";
// Exercise the packaged HTML offline, including ZIP contents and the recipient's reply.
const fs=require("node:fs"), path=require("node:path"), assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright-core");
const {createHash}=require("node:crypto");
const source=pathToFileURL(path.resolve(process.argv[2])).href;
const dir=path.resolve(process.argv[3]);
fs.mkdirSync(dir,{recursive:true});
const dest=name=>path.join(dir,name);
const errors=[];
const input=(data,name="review.json")=>({name,mimeType:"application/json",buffer:Buffer.from(JSON.stringify(data))});
const data={format:"edwall.audit.review.v1",project:"North Compressor Station",revision:"C03",
  standard:"Mechanical equipment · R2",stage:"FEED",issuedAt:"2026-12-17T11:00:00.000Z",
  decision:"reviewed",reason:"Checked against the approved register.",reviewer:"Engineer A",
  values:[["M-102","Motor","Power","110","kW","B2"],["M-102","Motor","Voltage","400","V","C2"],
          ["M-106","Motor","Power","90","kW","B3"]].map(([tag,classId,property,value,unit,cell])=>
           ({tag,classId,property,value,unit,cell,source:"register.xlsx",sheet:"Equipment"}))};
function archive(file){
  let p=0, entries={};
  while(file.readUInt32LE(p)===0x04034b50){
    assert.equal(file.readUInt16LE(p+8),0);
    const length=file.readUInt32LE(p+18);
    const from=p+30, to=from+file.readUInt16LE(p+26);
    const name=file.subarray(from,to).toString("utf8");
    assert(!name.includes(".."));
    const start=to+file.readUInt16LE(p+28);
    entries[name]=file.subarray(start,start+length);p=start+length;
  }
  assert.equal(file.readUInt32LE(p),0x02014b50);
  for (const line of entries["SHA256SUMS.txt"].toString().trim().split("\n")){
    const [h,name]=line.split("  ");
    assert.equal(createHash("sha256").update(entries[name]).digest("hex"),h);
  }
  return entries;
}
async function open(b,lang){
  const page=await b.newPage({offline:true,viewport:{width:1440,height:960},locale:lang==="ru"?"ru-RU":"en-US"});
  page.setDefaultTimeout(5000);
  page.on("pageerror",e=>errors.push(e.message));
  page.on("request",r=>{if(/^https?:/.test(r.url()))errors.push(r.url())});
  page.on("dialog",dlg=>dlg.accept());
  await page.goto(source);
  await page.selectOption("#language",lang);
  return page;
}
async function run(b,lang){
  const p=await open(b,lang);
  const id=name=>"#case-"+name;
  const fill=(name,value)=>p.fill(id(name),value), click=name=>p.click(id(name));
  const upload=(name,obj)=>p.setInputFiles(id(name),input(obj));
  const wait=()=>p.waitForFunction(()=>!document.querySelector("#case-pane").inert);
  async function download(btn,file){
    const pending=p.waitForEvent("download");
    await click(btn);
    await (await pending).saveAs(dest(file));
    await wait();
    return fs.readFileSync(dest(file));
  }
  async function capture(prefix,width=1440){
    await p.setViewportSize({width,height:960});
    if (prefix.startsWith("delivery")) await p.locator(id("delivery")).evaluate(e=>e.scrollIntoView({block:"start"}));
    if (prefix==="audit") await p.locator(id("scope")).evaluate(e=>e.scrollIntoView({block:"start"}));
    await p.mouse.move(0,0);await p.waitForTimeout(125);
    const metrics=await p.evaluate(()=>({
      width:document.documentElement.scrollWidth,view:innerWidth,
      bad:document.body.innerText.match(/\b(?:undefined|HO-SYN|DEMO-REVIEWER|E04|E16|E17)\b/gu)
    }));
    assert(metrics.width<=metrics.view+1,JSON.stringify(metrics));
    assert.equal(metrics.bad,null);
    await p.screenshot({path:dest(prefix+"-"+lang+".png")});
  }
  try{
    if (process.argv[4]) {
      const file=path.join(process.argv[4],"review-"+lang+"-Audit-review.json");
      const original=JSON.parse(fs.readFileSync(file,"utf-8"));
      await p.setInputFiles(id("input"),file);await p.waitForSelector(id("pane"));await wait();
      const facts=await p.innerText(id("facts"));
      for (const fact of original.values) {
        assert((await p.innerText(id("tag"))).includes(fact.tag));
        for (const key of ["property","value","unit","source","sheet","cell"]) assert(facts.includes(fact[key]),key);
      }
      if(original.documentLinks){
        const name=original.documentLinks.registry.events[0].document;
        assert(facts.includes(name));
        await click("tag-links");
        const reg=p.locator("dialog[open]");
        await reg.locator("article").filter({hasText:name}).first().waitFor();
        await reg.getByRole("button",{name:lang==="ru"?"Закрыть":"Close",exact:true}).click();
        await fill("search",name);
        assert.match(await p.innerText(id("count")),/1 \/ 1/);
      }
      await capture("audit");
      console.log(lang,"Audit review",original.project,original.revision,original.values.length,"facts matched.");
    }
    await upload("input",data);await p.waitForSelector(id("pane"));await wait();
    assert.match(await p.innerText(id("facts")),/110 kW|110\s+kW/);
    assert.match(await p.innerText(id("facts")),/register.xlsx.*B2/);
    await fill("author",lang==="ru"?"Инженер проекта":"Project engineer");
    await fill("reason",lang==="ru"?"Проверить редакцию ведомости нагрузок":"Check the load sheet revision");
    await click("finding");await wait();
    assert(await p.isDisabled(id("approve")));assert(await p.isDisabled(id("seal")));
    await p.evaluate(()=>scrollTo(0,0));await capture("case");
    await p.selectOption("#interface","eims");await p.selectOption("#theme","dark");
    await capture("case-compact",390);await capture("case-zoom",720);await capture("case-tablet",1024);
    await p.setViewportSize({width:1440,height:960});
    await p.selectOption("#interface","atlas");await p.selectOption("#theme","light");
    await fill("reason","Checked revision C03");
    await p.click("#case-facts .audit-warning button");await wait();
    assert(!await p.isDisabled(id("approve")));
    await p.click("#case-requirements summary");
    await fill("property","Power");await fill("unit","kW");await fill("lower","100");await fill("upper","125");
    await fill("because","Load sheet");await click("rule-add");await wait();
    assert.match(await p.innerText(id("rule-list")),/1 \/ 2/);
    const checks=await download("rule-export","checks-"+lang+".csv");
    assert.match(checks.toString("utf8"),/M-106/);
    await p.selectOption(id("criterion"),"file");await fill("property","Proof.txt");
    await fill("because","Required file");await click("rule-add");await wait();
    assert(await p.isDisabled(id("approve")));
    await p.setInputFiles(id("file"),{name:"Proof.txt",mimeType:"text/plain",buffer:Buffer.from("Evidence C03")});await wait();
    assert.match(await p.innerText(id("facts")),/Proof.txt/);
    assert(!await p.isDisabled(id("approve")));await p.click("#case-requirements summary");
    await fill("reason","Load sheet checked");await click("approve");await wait();
    await fill("reason","Internal note");await click("note");await wait();
    const owner=lang==="ru"?"Служба эксплуатации":"Operations";
    await click("pick");await fill("names","Owner A\n"+owner);await fill("basis",lang==="ru"?"Первичная выдача":"First issue");
    await click("seal");await wait();await p.waitForSelector(id("delivery"));
    assert(await p.isDisabled(id("conclude")));
    const a=archive(await download("zip","set-"+lang+".zip"));
    const html=a["index.html"].toString("utf8");
    assert.doesNotMatch(html,/M-106|Owner B|Internal note|<script/i);
    assert(!html.includes(owner));assert.match(html,/M-102/);assert.equal(a["evidence/0002.txt"].toString(),"Evidence C03");
    const request=JSON.parse(a["review.json"]);
    const sealed=JSON.parse(a["Document-links.json"]);
    assert.deepEqual(sealed,request.payload.documentLinks);
    assert.equal(sealed.registry.events.length,1);
    const link=sealed.registry.events[0];
    assert.equal(link.tag,"M-102");assert.equal(link.document,"Proof.txt");
    assert.equal(link.origin,"manual");assert.equal(link.revision,"1");
    assert.equal(link.sha256,createHash("sha256").update(a["evidence/0002.txt"]).digest("hex"));
    assert(!JSON.stringify(sealed).includes("M-106"));
    await click("sent");await wait();
    const peer=await open(b,lang);
    await peer.setInputFiles(id("input"),input(request));
    await peer.waitForSelector(id("reply"));
    await peer.fill(id("contact"),"Reviewer A");await peer.fill(id("comment"),"Reviewed");
    await peer.selectOption(id("answer"),"accepted");
    for(const control of await peer.locator("#case-reply-documents select").all()) await control.selectOption("approved");
    const [response]=await Promise.all([peer.waitForEvent("download"),peer.click(id("submit-reply"))]);
    await response.saveAs(dest("reply-"+lang+".json"));await peer.close();
    const reply=JSON.parse(fs.readFileSync(dest("reply-"+lang+".json")));
    await upload("response-file",reply);await wait();
    assert.match(await p.innerText(id("delivery-state")),/Accepted|Принято|Принят/);
    await upload("response-file",reply);await wait();
    assert(await p.locator("#case-delivery-notice.audit-error").count());
    await p.selectOption(id("party"),owner);assert(!await p.isDisabled(id("sent")));
    await click("sent");await click("received");
    assert(!await p.isDisabled(id("conclude")));
    await fill("response","Not all documents checked");await click("conclude");await wait();
    assert(await p.locator("#case-delivery-notice.audit-error").count());
    await p.locator("#case-docs button").first().click();
    await p.selectOption(id("outcome"),"partial");
    await fill("response",lang==="ru"?"Проверить приложение к паспорту":"Attachment needs review");await click("conclude");await wait();
    await p.locator(id("delivery")).scrollIntoViewIfNeeded();
    await capture("delivery");await capture("delivery-mobile",390);
    await p.setViewportSize({width:1440,height:960});
    await fill("basis","Second issue");await fill("names","Owner A");await click("seal");await wait();
    assert.match(await p.innerText(id("docs")),/retained|сохранено/i);
    await upload("response-file",reply);await wait();
    assert(await p.locator("#case-delivery-notice.audit-error").count());
    await fill("response","Replaced");await click("withdraw");await wait();
    assert(await p.isDisabled(id("zip")));
    const saved=JSON.parse(await download("save","case-"+lang+".json"));
    await p.reload();await upload("input",saved);await p.waitForSelector(id("pane"));await wait();
    assert.equal(await p.locator("#case-edition option").count(),2);
    await p.selectOption(id("edition"),"2");assert(await p.isDisabled(id("zip")));
    const invalid=structuredClone(saved);invalid.payload.source.values[0].value="1234";
    await upload("input",invalid);await wait();
    assert(await p.locator("#case-alert.audit-error").count());assert.doesNotMatch(await p.innerText(id("facts")),/1234 kW/);
    await fill("search","Proof.txt");assert.match(await p.innerText(id("count")),/1 \/ 2/);
    await click("tag-links");
    const dialog=p.locator("dialog[open]");
    await dialog.locator("article").filter({hasText:"Proof.txt"}).waitFor();
    await dialog.getByRole("button",{name:lang==="ru"?"Подтвердить":"Confirm",exact:true}).click();
    await dialog.locator('form input[type="text"]').fill("Engineer");
    await dialog.locator('form button[type="submit"]').click();
    await dialog.locator("article").filter({hasText:/Confirmed|Подтверждено/}).waitFor();
    await dialog.getByRole("button",{name:lang==="ru"?"Закрыть":"Close",exact:true}).click();
    await wait();
    const updated=JSON.parse(await download("save","updated-links-"+lang+".json"));
    assert.equal(updated.payload.events.at(-1).action,"links");
    await p.reload();await upload("input",updated);await p.waitForSelector(id("pane"));await wait();
    assert.match(await p.innerText(id("facts")),/Confirmed|Подтверждено/);
    assert(await p.isDisabled(id("seal")));
    await fill("search","M-106");assert(await p.isDisabled(id("approve")));assert.match(await p.innerText(id("facts")),/90 kW/);
    await p.keyboard.press("Control+k");assert(await p.locator("#case-search:focus").count());
    await click("return");await p.selectOption("#snapshot","1");await click("copy");await wait();
    assert(await p.isVisible(id("pane")));assert(await p.locator("#case-entries tr").count());
    await p.getByRole("button",{name:"M-007",exact:true}).click();
    assert.match(await p.innerText(id("facts")),/mesh-007/);
    assert(await p.isDisabled(id("approve")));await capture("sample");
    console.log(lang,"offline register, passport, evidence, finding, approval, recipient ZIP, response, history, reissue, withdrawal and rollback passed.");
  }catch(error){
    console.error(await p.evaluate(()=>document.body.innerText.slice(0,2100)));
    console.error(errors);
    await p.screenshot({path:dest("failure-"+lang+".png")});throw error;
  }finally{await p.close();}
}
(async()=>{
  const b=await chromium.launch({channel:process.env.EDWALL_CHROME||"msedge",headless:true,args:["--disable-background-networking","--disable-component-update","--disable-sync","--proxy-server=http://127.0.0.1:1","--host-resolver-rules=MAP * ~NOTFOUND"]});
  try{for(const lang of ["en","ru"])await run(b,lang);assert.deepEqual(errors,[])}finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
