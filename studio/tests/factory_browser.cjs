// Exercise only the headless disposable browser launched by factory_browser.py.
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
   for(let n=0;n<155;n++){if(await js(expression))return;await wait(120);}
   await shot("failure");
   throw Error(expression+' failed '+await js('document.querySelector("#alert")?.innerText'));
 }
 async function click(sel) {
   const selector='document.querySelector('+JSON.stringify(sel)+')';
   await until(selector+' && !'+selector+'.disabled');
   await js(selector+'.click()');
 }
 const go=async path=>{await send('Page.navigate',{url:'http://127.0.0.1:18942/'+path});await wait(350);};
 const width=async (w,h)=>send('Emulation.setDeviceMetricsOverride',{width:w,height:h,deviceScaleFactor:1,mobile:w<500});
 const fs=require('node:fs');
 const out='workspace/verification/v050-final';
 fs.mkdirSync(out,{recursive:true});
 const shot=async name=>fs.writeFileSync(out+'/'+name+'.png',Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'));
 await send('Page.enable');
 await go('ai?cid=lesson_1');
 await until('document.querySelector("#noBatches") && document.querySelector("#controls + button").disabled');

 await send('Emulation.setFocusEmulationEnabled',{enabled:true});
 const ready=()=>until('document.readyState==="complete" && document.querySelector(".factory")');
 const has=text=>until('document.body.innerText.includes('+JSON.stringify(text)+')');
 const set=async (name,value)=>js('document.querySelector("[name='+name+']").value='+JSON.stringify(value));
 const clickButton=async label=>{
   const selector='Array.from(document.querySelectorAll("button")).find(b=>b.innerText.trim()==='+JSON.stringify(label)+')';
   await until(selector);
   await js(selector+'.click()');
 };
 async function wizard(task,start=''){
   await go('factory/new');
   await ready();
   await until('document.querySelector("[name=books]").checked');
   if(task==='Lesson')await shot('03-textbook');
   await click('[data-next]');
   if(task==='Lesson') {
     await shot('04-profile');
     await click('[data-step="2"] [data-prev]');
     await click('[data-next]');
     await click('[data-profile="Textbook Master"]');
     await set('language','both');
   }
   await set('task',task);
   await click('[data-step="2"] [data-next]');
   await set('depth','Textbook Master');
   await set('requests','18');
   if(task==='Lesson') await shot('05-budget');
   if(start)await set('start',start);
   await clickButton('Preview production plan');
   await has('Confirm production');
   assert.equal(await js('document.querySelector("[name=confirm]").checked'),false);
   if(task==='Lesson'){
     await shot('06-plan');
     await js('document.querySelector("#consent").scrollIntoView()');
     await shot('07-authorise');
   }
   if(task==='Lesson'){
     await click('a[href*="new?edit="]');
     await until('document.querySelector("#production-plan")');
     assert.equal(await js('document.querySelector("[name=diagram]").value'),'original');
     assert.equal(await js('document.querySelector("[name=images]").value'),'6');
     assert.equal(await js('document.querySelector("[name=language]").value'),'both');
     await click('[data-choose=clear]');
     await click('[data-next]');
     assert.equal(await js('document.querySelector("[data-step]").hidden'),false);
     await click('[data-choose=all]');
     await click('[data-next]');
     await click('[data-step="2"] [data-next]');
     await clickButton('Preview production plan');
     await has('Confirm production');
     assert.equal(await js('document.querySelector("[name=confirm]").checked'),false);
   }
   await click('[name=confirm]');
   await click('form[data-factory=start] button');
   await until('document.querySelector("progress")');
 }
 await width(1440,950);
 await go('factory');
 await has('No matching jobs');
 await click('a[href="/factory/new"]');
 await click('[data-next]');
 await has('Teaching requirements');
 await click('[data-step="2"] [data-next]');
 await js('sessionStorage.clear()');
 await js('document.querySelector("#preset").value="Cautious";document.querySelector("#preset").dispatchEvent(new Event("change"))');
 assert.equal(await js('document.querySelector("[name=requests]").value'),'1');
 await wizard('Lesson');
 await until('document.body.innerText.includes("Running")');
 await shot('08-running');
 await click('[data-command=pause]');
 await until('document.querySelector("[data-command=resume]")');
 await shot('09-paused');
 await click('[data-command=resume]');
 await until('document.querySelector("#production-live[data-poll]")');
 await until('document.querySelector("[data-command=retry]")');
 await has('OCR');
 await js('document.querySelector("[data-command=retry]").scrollIntoView({block:"center"})');
 await shot('10-issues');
 await click('[data-command=retry]');
 await wait(900);
 await go('factory/jobs/1/issues');
 await has('OCR');
 await go('factory/jobs/1/usage');
 await has('72');
 await go('library');
 await shot('11-library');
 await click('#shelfToggle');
 await click('.cover');
 await until('location.search.includes("id=")');
 await shot('12-book');
 await click('.factory section details:nth-of-type(2) summary');
 await click('a[href*="view=chapter"]');
 await has('25 °C → 5 m²');
 const readerPath=await js('location.pathname.slice(1)+location.search');
 await js('document.querySelector("#reader").scrollIntoView()');
 await shot('13-reader');
 await js('document.querySelector("#arrangement").value="parallel";document.querySelector("#arrangement").dispatchEvent(new Event("change"))');
 await click('#odiaFirst');
 await js('document.querySelector(".passage").scrollIntoView({block:"center"})');
 await has('ପର୍ଯ୍ୟବେକ୍ଷଣ');
 await shot('15-bilingual');
 await click('#compareLesson');
 await click('.passage');
 await until('document.querySelector(".source-pane .linked")');
 await click('.source-pane .linked');
 await until('document.querySelector(".passage.linked")');
 await shot('14-comparison');
 await go('library?read=lesson_1');
 await has('ଵ'.replace('ଵ','ବିଜ୍ଞାନ'));
 await has('ପର୍ଯ୍ୟବେକ୍ଷଣ');
 await go('factory/storage');
 await click('form[data-factory=backup] button');
 await until('document.querySelectorAll("form[data-factory=verify]").length===2');
 await click('form[data-factory=verify] button');
 await has('database integrity');
 await shot('17-backups');
 await go('settings');await shot('18-settings');
 await go('factory/usage');await shot('16-usage');
 await go('factory');await shot('02-factory');
 await go('');await shot('01-dashboard');
 await click('#theme');await wait(250);await shot('21-dark');
 await click('#theme');
 await width(390,844);await wait(250);await shot('19-mobile-dashboard');
 await click('#toggleSidebar');
 await until('document.activeElement.id==="closeNav"');
 await click('#closeNav');
 await go(readerPath);
 await js('document.querySelector(".passage").scrollIntoView({block:"center"})');
 await shot('20-mobile-reader');
 await width(1440,950);
 await wizard('Export');
 await has('Export ready');
 await wizard('Validate','2030-03-01T12:30');
 await js('window.confirm=()=>true');
 await click('[data-command=cancel]');
 await has('Cancelled');
   for(const path of ['','acquire','books','chapters','inventory','inspector','ai','queue','review','coverage','exports','settings','attention','factory/issues',readerPath,'library?id=1','factory','factory/new','factory/jobs/1','factory/usage','library','library?read=lesson_1','factory/storage']){
    await go(path);await until('document.readyState==="complete" && document.querySelector("article")');
    if(path===readerPath) await until('document.querySelector(".passage")');
 for(const [w,h] of [[1440,950],[1366,768],[1280,720],[1024,768],[768,1024],[390,844],[360,800],[1152,760],[960,633],[720,475]]){
  await width(w,h);
  for(const theme of ['light','dark']){
   if(await js('document.documentElement.dataset.theme')!==theme)await click('#theme');
    assert.equal(await js('document.documentElement.dataset.theme'),theme);
    const overflow=await js('document.documentElement.scrollWidth-document.documentElement.clientWidth');
    if(overflow) {await shot('overflow-'+w+'-'+path.split('?')[0].replaceAll('/','-'));console.log('overflow',path,w,overflow);}
    if(overflow) process.exitCode=1;
    if(path==='factory/new'){
      await js('document.querySelector("[name=name]").focus()');
      await until('document.activeElement.name==="name" && getComputedStyle(document.activeElement).outlineStyle!=="none"');
    }
    if(path==='factory'||path==='library?read=lesson_1')await shot(path.split('?')[0]+'-'+w+'-'+theme);
   }
  }
  console.log(path,'light/dark passed');
 }
 ws.close();
})().catch(e=>{console.error(e);process.exit(1);});
