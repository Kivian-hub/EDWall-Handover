"use strict";
// Exercise the actual wire readers and append-only case replay without a browser.
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const vm=require("node:vm"),{webcrypto}=require("node:crypto");
const env=vm.createContext({crypto:webcrypto,TextEncoder,TextDecoder,btoa,atob,Uint8Array,Blob});
for(const module of ["document-register","pdf-review","register_bridge","case_book","audit_packet","case_exchange"]) {
  const file=path.join(__dirname,"..","handover","portable",module+".js");
  vm.runInContext(fs.readFileSync(file,"utf8"),env,{filename:file});
}
const {L,B,A,R,X,P}=vm.runInContext("({P:EDWallPDF,L:EDWallLinks,B:CaseBook,A:AuditPacket,R:RegisterBridge,X:CaseExchange})",env);
const source={format:"edwall.audit.review.v1",project:"Station",revision:"C03",standard:"R2",stage:"FEED",
  issuedAt:"2026-12-17T11:00:00.000Z",decision:"reviewed",reason:"Checked",reviewer:"Engineer",
  values:["M-102","M-106"].map((tag,i)=>({tag,classId:"Motor",property:"Power",value:"110",unit:"kW",
    source:"register.xlsx",sheet:"Equipment",cell:"B"+(i+2)}))};
const base={module:"Audit",origin:"mention",page:2,fragment:"Assembly",document:"Layout.pdf",revision:"C2"};
const sign={at:source.issuedAt,by:"Reviewer",reason:"Checked"};
async function run(){
  const found=L.addMany(L.empty("Station"),source.values.map(v=>({...base,tag:v.tag})));
  const reviewed=L.decide(found,found.events[0].id,"confirm",{module:"Audit",author:"Engineer"});
  const packet={...source,documentLinks:await L.seal(reviewed)};
  const book=await B.open(packet);
  assert.equal(book.rows.size,2);
  assert.equal(R.byTag(book.links).get("M-102")[0].action,"confirm");
  assert.equal(R.byTag(book.links).get("M-106")[0].action,"found");
  await assert.rejects(B.open({...packet,project:"Other"}),/caseLinkScope/);
  await assert.rejects(B.open({...packet,values:[source.values[0]]}),/caseLinkScope/);
  await assert.rejects(B.open({...packet,documentLinks:{...packet.documentLinks,sha256:"0".repeat(64)}}),/caseDamaged/);
  const attach=async(tag,body)=>{
    const raw=new TextEncoder().encode(body);
    await B.apply(book,{...sign,action:"attach",tag,doc:{name:"Passport.txt",sha256:await B.hash(raw),body:Buffer.from(raw).toString("base64")}});
  };
  await attach("M-102","Revision 1");
  await attach("M-106","Revision 1");
  await attach("M-106","Revision 2");
  for(const tag of book.rows.keys()) await B.apply(book,{...sign,action:"approve",tag});
  await B.apply(book,{...sign,action:"issue",tags:["M-102"],names:["A","B"],includeLinks:true});
  const edition=book.issues[0],req=await X.request(book,edition,"A");
  await X.validateRequest(req);
  assert(!JSON.stringify(req).includes("M-106"));
  assert.equal(req.payload.documentLinks.registry.events.length,3);
  const decision=L.decide(book.links,book.links.events[2].id,"reject",{module:"Handover",author:"Engineer"});
  await B.apply(book,{...sign,action:"links",added:decision.events.slice(-1)});
  assert.equal(book.rows.get("M-102").state,"pending");
  assert(B.eligible(book.rows.get("M-106")));
  const repeated=await B.open(await B.save(book));
  assert.deepEqual(repeated.links,book.links);
  assert.equal((await X.request(repeated,repeated.issues[0],"A")).sha256,req.sha256);
  await assert.rejects(B.apply(book,{...sign,action:"links",added:[{...found.events[0],tag:"Unknown"}]}),/caseLinkScope/);
  assert.deepEqual(repeated.links,book.links);
  const old=await B.open(source);
  await B.apply(old,{...sign,action:"approve",tag:"M-102"});
  await B.apply(old,{...sign,action:"issue",tags:["M-102"],names:["A"]});
  assert(!Object.hasOwn((await X.request(old,old.issues[0],"A")).payload,"documentLinks"));
  const payload={scope:"Area A",asOf:source.issuedAt,profile:"Audit@1",inputs:["a","b"].map(k=>({name:k,sha256:k.repeat(64)})),
    blocked:false,issues:[],review:null,
    rows:[{id:"original key",tag:"M-102",source:"10",unit:"RUB",matches:1,joined:"10",distribution:"unique",
      locators:["S#B1","T#B1"],recipients:[{assignment:"A",recipient:'["A"]',amount:"10"}]}],
    totals:[{id:"RUB",source:"10",joined:"10",assigned:"10",ambiguous:"0",unassigned:"0"}],
    documentLinks:await L.seal(L.select(reviewed,["M-102"]))};
  const received=async data=>A.inspect({schema:"edwall.audit.review.v1",sha256:await B.hash(data),payload:data});
  assert.equal(await received(payload),1);
  await assert.rejects(received({...payload,documentLinks:packet.documentLinks}),/caseLinkScope/);
  await assert.rejects(received({...payload,documentLinks:{...payload.documentLinks,sha256:"b".repeat(64)}}),/caseDamaged/);
  const standard={Manifest:{project_id:"Station",revision:"R2",package_id:"2"},
    Classes:[{id:"M",code:"MOTOR",name:"Electric Motor"}],ClassRules:[{class_id:"M",expression:"^M-[0-9]{3}$"}]};
  const report=P.scan({origin:"Handover",name:"Motor.pdf",sha256:"3".repeat(64),standard,
    locations:[{page:1,text:"M-102 M-10O M-111"},{page:2,text:" "}]});
  assert.equal(report.documents[0].items[0].kind,"exact");
  assert.equal(report.documents[0].items[1].kind,"near");
  assert.equal(report.documents[0].items[1].classes[0].code,"MOTOR");
  assert.equal(report.documents[0].unreadable[0],2);
  const draft=await P.pack(report);
  await assert.rejects(P.unpack({...draft,sha256:"4".repeat(64)}),/digest/);
  assert.deepEqual(await P.unpack(draft),report);
  const set=L.select(P.toLinks(report,"Handover"),book.rows.keys());
  assert.equal(set.events.length,1);
  assert.equal(set.events[0].tag,"M-102");
  assert.equal(set.events[0].module,"Handover");
  await assert.rejects(R.open(await L.seal(set),new Set(["M-102"])),/caseDamaged/);
  const at="2026-12-27T13:12:00.000Z",reviewer="Engineer";
  const accepted=P.accept(report,0,reviewer,"Checked");
  const resolved=P.review(accepted,0,1,{author:reviewer,at,action:"reject",note:"Wrong suffix",suggestion:""});
  const checked=P.update(resolved,0,{seen:[1,2],at,reviewer,comment:"Second sheet blank"});
  const delivery=L.select(P.checkedRegistry(checked),book.rows.keys());
  assert.equal(L.rows(await R.open(await L.seal(delivery),new Set(["M-102"])))[0].action,"confirm");
  const confirmed=L.rows(delivery)[0];
  assert.match(confirmed.locator,/^\d+$/);
  assert.equal(L.displayLocator(confirmed),"");
  assert.equal(R.matches(delivery,"M-102",v=>v===confirmed.locator),false);
  assert.equal(L.displayLocator({...confirmed,locator:"D-7"}),"D-7");
  assert.equal(L.displayLocator({...confirmed,origin:"manual",locator:"320"}),"320");
  assert.equal(L.rows(delivery)[0].locator,confirmed.locator);
  const active=L.merge(book.links,set);
  assert.deepEqual(L.merge(active,set),active);
  console.log("Standard mask, close match, draft checksum, unreadable page and scoped import passed.");
  console.log("Shared drawing, approval, rejection, tag scopes, edition pinning, replay and legacy packet passed.");
}
run().catch(error=>{console.error(error);process.exitCode=1;});
