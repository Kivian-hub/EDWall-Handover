"use strict";
const fs = require("node:fs"),assert = require("node:assert/strict"),vm = require("node:vm");
const script = fs.readFileSync(require.resolve("../handover/portable/supply.js"),"utf8");
const dictionary = vm.runInNewContext(script.slice(script.indexOf("function supplyReportTerms"),script.indexOf("function renderSupplyReports"))+"\nsupplyReportTerms");
for (const lang of ["en","ru"]) {
  const tr=(en,ru)=>lang==="en"?en:ru;
  const {caption,value,chartLabel} = dictionary(tr);
  assert.equal(chartLabel("R15-D20-1","rowId"),caption("rowId"));
  assert.equal(chartLabel("R15-D20-2","asBuilt"),caption("asBuilt"));
  assert.equal(chartLabel("R15-D20-3","classId"),caption("classId"));
  assert.equal(chartLabel("R15-G20-1","classId"),"classId");
  assert.equal(caption("rowId"),tr("Line number","Номер строки"));
  assert.equal(caption("supplySha256"),tr("Supply","Поставка")+" · SHA-256");
  assert.equal(value("role","R15"),tr("Asset owner","Владелец активов"));
  assert.equal(value("reasons","installation-unconfirmed"),tr("Installation not confirmed","Монтаж не подтверждён"));
  assert.equal(value("outcome","receipt_only"),tr("Receipt only","Только получение"));
  assert.equal(value("status","received"),tr("Received","Получено"));
  assert.equal(value("status",null),tr("Not specified","Не указано"));
  assert.equal(value("Реестр","DocDoc"),tr("Document links","Связи между документами"));
  assert.equal(value("registry","TagProps"),tr("Tag properties","Свойства тегов"));
  assert.equal(value("Исполнитель","R11-A"),tr("Design contractor A","Проектный подрядчик A"));
  assert.equal(value("comment","TagProps"),"TagProps");
  for (const k of ["tag","serial","name","comment"]) {
    assert.equal(value(k,"R15"),"R15");
    assert.equal(value(k,"confirmed"),"confirmed");
    assert.equal(value(k,"null"),"null");
    assert.equal(value(k,0),0);
  }
}
