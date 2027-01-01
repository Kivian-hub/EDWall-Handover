const {chromium}=require("playwright-core"),assert=require("node:assert/strict"),path=require("node:path");
const {pathToFileURL}=require("node:url");
(async()=>{
 const browser=await chromium.launch({channel:process.env.EDWALL_BROWSER||"msedge"});
 try {
 const page=await browser.newPage({offline:true,serviceWorkers:'block',viewport:{width:1366,height:768}});
 page.setDefaultTimeout(6000);
 const errors=[];
 page.on('pageerror',e=>{errors.push(e.message);console.log(e.message)});
 const clock=Date.now();
 const asset=pathToFileURL(process.argv[2]).href;
 await page.goto(asset);
 console.log('open ms',Date.now()-clock);
 const pick=async(id,key="End")=>{await page.locator(id).press(key);await page.keyboard.press("Enter")};
 const pane=page;
 assert.equal(await page.locator("#interface").count(),0);
 await pick("#language");
 await page.click('#studio-density');
 await page.reload();
 assert.equal(await page.getAttribute('html','data-interface'),'studio');
 assert.equal(await page.getAttribute('html','data-density'),'compact');
 const passport=page.locator('#passport');
 await page.click('button[aria-controls=passport]');
 assert(!await passport.isVisible());
 await page.locator('#entries button').first().click();
 assert(await passport.isVisible());
 await page.keyboard.press("Control+k");
 assert(await page.locator("#search:focus").count());
 await page.keyboard.type("zzzmissing");
 assert.equal(await page.locator('#entries tr').count(),0);
 assert.equal(await passport.locator('button').count(),0);
 await page.keyboard.press("Control+a");await page.keyboard.press("Backspace");
 await page.locator('#entries button').first().click();
 await pick('#theme','Home');await pick('#theme','ArrowDown');
 console.log(await page.getAttribute('html','lang'),await page.getAttribute('html','data-theme'));
 for(const [width,height] of [[1440,900],[1366,768],[1024,768],[800,700],[683,384]]){
 await page.setViewportSize({width,height});
 const metrics=await pane.locator('html').evaluate(n=>[n.scrollWidth,n.clientWidth]);
 console.log(width, metrics);
 if(process.env.SNAP)await page.screenshot({path:path.join(process.env.SNAP,width+'.png')});
 assert.ok(metrics[0]<=metrics[1]+1);
 }
 assert.deepEqual(errors,[]);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
