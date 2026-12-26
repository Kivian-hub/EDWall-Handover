"use strict";
// Exercise the same dependency-free receiver used by the file UI.
const {readFileSync} = require("node:fs");
const path = require("node:path");
const {createHash, webcrypto} = require("node:crypto");
const {runInNewContext} = require("node:vm");
const assert = require("node:assert/strict");
const source = readFileSync(path.resolve(__dirname,"../handover/portable/audit_packet.js"),"utf8");
const packet = runInNewContext(source + "\nAuditPacket", {crypto:webcrypto, TextEncoder, TextDecoder});
const make = payload => ({schema:"edwall.audit.review.v1",payload,
  sha256:createHash("sha256").update(JSON.stringify(payload)).digest("hex")});

const row = {id:"A001", unit:"RUB", source:"9007199254740993.01", joined:"18014398509481986.02",
  locators:["one#B2","one#C2"], distribution:"allocated", matches:2,
  recipients:[{assignment:"001",recipient:'["003",12345678901234567890]',amount:"9007199254740993"},
              {assignment:"002",recipient:'["004",false]',amount:"0.01"}]};
const record = {scope:"A", asOf:"2026-12-26T00:00:00Z", profile:"PS@1",
  inputs:[{name:"one",sha256:"a".repeat(64)},{name:"two",sha256:"b".repeat(64)}],
  blocked:false, issues:[], review:null, rows:[row],
  totals:[{id:row.unit,source:row.source,joined:row.joined,assigned:row.source,ambiguous:"0",unassigned:"0"}]};

async function run() {
  const accept = packet.inbox();
  const value = make(record);
  assert.equal((await accept(value)).receipt.status,"received");
  assert.equal((await accept(value)).receipt.status,"duplicate");
  await assert.rejects(accept(make({...record, asOf:"2026-12-26T00:00:00.000Z"})),/Conflict/);
  await assert.rejects(accept({...value,sha256:"0".repeat(64)}),/Digest/);
  for (const change of [
    r => r.rows.push(r.rows[0]), r => r.rows[0].matches++,
    r => r.rows[0].recipients[1].amount = "0.02", r => r.rows[0].recipients[0].recipient = "[null]",
    r => r.totals[0].source = "9007199254740993.00", r => r.totals[0].assigned = 1,
    r => r.rows[0].distribution = "unique", r => r.rows[0].locators = [],
    r => r.asOf = "2026-02-30T01:02:03Z", r => r.scope = "   ",
    r => r.review = {reviewer:" ",reason:"checked"}, r => r.approved = true,
    r => r.inputs[0].sha256 = "", r => r.blocked = true, r => r.issues.push("UNASSIGNED"),
  ]) {
    const edited = structuredClone(record);
    change(edited);
    await assert.rejects(packet.inbox()(make(edited)),/auditInvalid|auditTotalsError/);
  }
  const split = structuredClone(record);
  split.rows[0].recipients[1].amount = "0.00";
  Object.assign(split,{issues:["ROUNDING_REMAINDER"], blocked:true});
  assert.equal((await packet.inbox()(make(split))).receipt.status,"received");
  await assert.rejects(packet.read({size:128*1024*1024+1}),/auditSize/);
  await assert.rejects(packet.read(new Blob(['{"schema":"old","schema":"new"}'])),/auditInvalid/);
  console.log("Exact split, rounding, replay, malformed packet and file checks passed");
}
run().catch(error => { console.error(error); process.exitCode = 1; });
