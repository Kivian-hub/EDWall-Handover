"use strict";
// Browser check for an issued, undecided integration fixture. Only GET is expected.
const {chromium} = require("playwright-core");
const assert = require("node:assert/strict");
(async () => {
  const browser = await chromium.launch({channel:process.env.EDWALL_BROWSER || "msedge"});
  try {
    const page = await browser.newPage({viewport:{width:1024,height:768}});
    const failures = [];
    page.on("pageerror", e => failures.push(e.message));
    page.on("request", r => { if (r.method() !== "GET") failures.push(r.method()); });
    await page.goto(process.argv[2]);
    page.setDefaultTimeout(5000);
    const draft = "Review pump P-101 & M-102";
    const outcome = page.locator("select[name=outcome]");
    await outcome.click();
    await page.keyboard.press("Escape");
    await page.keyboard.press("End");
    await page.keyboard.press("Tab");
    await page.keyboard.type(draft);
    const choice = await outcome.inputValue();
    assert(choice);
    for (const [language, title] of [["RU","Приёмка комплекта"],["EN","Handover set acceptance"]]) {
      await page.getByRole("link",{name:language,exact:true}).click();
      await page.getByRole("heading",{name:title,exact:true}).waitFor();
      assert.equal(await outcome.inputValue(),choice);
      assert.equal(await page.locator("textarea[name=notes]").inputValue(),draft);
      assert.equal(await page.locator("#interface").count(),0);
      assert.equal(await page.getAttribute("html","data-interface"),"studio");
      assert(!page.url().includes("P-101"));
    }
    assert.deepEqual(failures,[]);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode=1; });
