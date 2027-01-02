// Exercise only the headless disposable browser launched by reader_browser.py.
const assert = require('node:assert/strict');
const wait = ms => new Promise(resolve => setTimeout(resolve,ms));
(async () => {
 const tabs = await (await fetch('http://127.0.0.1:'+process.argv[2]+'/json/list')).json();
 const ws = new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);
 await new Promise(r=>ws.onopen=r);
 let seq=0;
 const pending = new Map();
 ws.onmessage = e=>{const m=JSON.parse(e.data);if(m.id) pending.get(m.id)(m.result);};
 const send = (method,params={})=>new Promise(resolve=>{pending.set(++seq,resolve);ws.send(JSON.stringify({id:seq,method,params}));});
 const js = async expression => (await send('Runtime.evaluate',{expression,returnByValue:true}))?.result?.value;
 async function until(expression) {
   for(let n=0;n<75;n++){if(await js(expression))return;await wait(120);}
   throw Error(expression+' failed '+await js('document.querySelector("#alert")?.innerText'));
 }
 async function click(sel) {
   const selector='document.querySelector('+JSON.stringify(sel)+')';
   await until(selector+' && !'+selector+'.disabled');
   await js(selector+'.click()');
 }
 const go=async path=>{await send('Page.navigate',{url:'http://127.0.0.1:18942/'+path});await wait(350);};
 const width=async (w,h)=>send('Emulation.setDeviceMetricsOverride',{width:w,height:h,deviceScaleFactor:1,mobile:w<500});
 await width(1440,950);
 await go('ai');
 await until('document.querySelector("#planSubmit").disabled');
 await click('#batch-preview button');
 await wait(550);
 await click('#planConsent');
 await js('document.querySelector(".batch-generate-btn").click();document.querySelector(".batch-generate-btn").click()');
 await wait(1300);
 await go('results?call=1');
 await until('document.querySelector("#visibleCount")?.textContent==="2 of 3 blocks"');
 assert(await js('document.body.innerText.includes("Teaching example.")'));
 assert(await js('document.body.innerText.includes("Partial draft pending review")'));
 await click('#showAll');
 assert(await js('document.body.innerText.includes("Optional synthetic note.")'));
 await click('#compareLesson');
 await click('.passage');
 await until('document.querySelector(".source-pane .linked")');
 await click('#larger');
 await click('#theme');
 await click('#focusLesson');
 assert(await js('document.body.classList.contains("lesson-focus")'));
 await click('#focusLesson');
 await click('#compareLesson');
 await click('a[href*="view=chapter"]');
 await wait(600);
 await width(390,844);
 await until('location.search.includes("view=chapter") && document.querySelector("#lessonSearch")');
 await click('[data-resource="Teacher resources"]');
 await js('let q=document.querySelector("#lessonSearch");q.value="optional";q.dispatchEvent(new Event("input"))');
 await until('document.querySelector("#visibleCount").textContent==="1 of 3 blocks"');
 await click('#smaller');
 await click('#quality summary');
 assert(await js('document.body.innerText.includes("Core words")'));
 const overflow=await js('document.documentElement.scrollWidth-innerWidth');
 assert.equal(overflow,0);
 await click('form[action=plan_continue] button');
 await until('location.pathname==="/ai" && document.body.innerText.includes("Targeted continuation")');
 await click('#batch-2 .batch-scope summary');
 assert(await js('document.querySelector("#batch-2 .batch-scope").innerText.includes("Source 1")'));
 assert.equal(await js('document.querySelector("#planConsent").checked'),false);
 await click('#batch-2 .batch-details summary');
 assert(await js('document.body.innerText.includes("Request #2")'));
 assert.equal(await js('document.documentElement.scrollWidth-innerWidth'),0);
 console.log('Desktop & mobile Edge interactions passed. One mock request and local continuation preview.');
 ws.close();
})().catch(e=>{console.error(e);process.exit(1);});