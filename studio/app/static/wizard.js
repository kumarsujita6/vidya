(() => {
 const form = document.querySelector('#production-plan');
 const catalogue = document.querySelector('[name=catalogue]');
 const search = document.querySelector('#catalogueSearch');
 if (search) search.oninput = () => {
   for (const opt of catalogue.options) opt.hidden = !opt.text.toLowerCase().includes(search.value.toLowerCase());
   catalogue.selectedIndex = [...catalogue.options].findIndex(opt=>!opt.hidden);
 };
 if (!form) return;
 const all = s => [...form.querySelectorAll(s)];
 const field = name => form.elements.namedItem(name);
 const key = 'studioPlan:'+location.search;
 const books = all('.material');
 let step = 1;
 const saved = JSON.parse(form.dataset.saved);
 const cache = JSON.parse(sessionStorage.getItem(key) || 'null');
 if (cache || saved) {
   const values = cache?.values || {...saved,...saved.budget,...saved.schedule,diagram:saved.images};
   if (!cache) {
     const date = new Date((values.start+(values.zone==='UTC'?0:19800))*1000);
     values.start = values.start ? date.toISOString().slice(0,16) : '';
     for (const k of ['begin','end']) values[k] = new Date(values[k]*60000).toISOString().slice(11,16);
   }
   for (const el of form.elements) {
     if (!el.name || !Object.hasOwn(values,el.name)) continue;
     const value = values[el.name];
     if (el.type==='checkbox') el.checked = Array.isArray(value) ? value.map(String).includes(el.value) : value===true;
     else el.value=value;
   }
   document.querySelector('#preset').value=cache?.preset || 'Custom';
   for (const b of books) b.open=!!b.querySelector(':checked');
   step = cache?.step || 1;
 }
 // Make whole-book selection explicit. Never expand a cleared subset.
 if (!cache && !saved?.chapters.length) {
   for(const book of books) if(book.querySelector('[name=books]').checked && !book.querySelector('[name=chapters]:checked')){
     for(const box of book.querySelectorAll('[name=chapters]'))box.checked=true;
   }
 }
 function remember(){
   const values={};
   for (const el of form.elements) {
     if (!el.name) continue;
     if (['chapters','books','additions'].includes(el.name)) {
       values[el.name] ||= [];
       if (el.checked) values[el.name].push(el.value);
     } else values[el.name]=el.type==='checkbox'?el.checked:el.value;
   }
   sessionStorage.setItem(key,JSON.stringify({values,step,preset:document.querySelector('#preset').value}));
 }
 function update(){
   const chosen=all('[name=chapters]:checked'), count=all('[name=books]:checked').length;
   const section=field('section');
   for (const o of section.options) if(o.dataset.cid) o.hidden=chosen.length!==1 || chosen[0].value!==o.dataset.cid;
   if (section.selectedOptions[0]?.hidden) section.value='0';
   section.disabled=chosen.length!==1;
   document.querySelector('#selection').textContent=chosen.length ? chosen.length+' individual chapters selected.' : count+' entire books selected.';
   for(const b of all('[data-profile]')) b.setAttribute('aria-pressed', b.dataset.profile===field('depth').value);
   const local=['Validate','Export','Prepare'].includes(field('task').value);
   document.querySelector('#providerOptions').hidden=local;
   document.querySelector('#taskHint').textContent=local?'Local work only. Official acquisition may download PDFs. No AI request.':'Direct ChatGPT requires a connected account and an available model.';
   remember();
 }
 function show(n,focus=true){
   step=Number.isInteger(n)&&n>=1&&n<=3?n:1;
   n=step;
   for(const panel of all('[data-step]')) panel.hidden=Number(panel.dataset.step)!==n;
   document.querySelector('#official').hidden=n!==1;
   document.querySelectorAll('.steps li').forEach((li,i)=>i===n-1?li.setAttribute('aria-current','step'):li.removeAttribute('aria-current'));
   if(focus){
     const title=document.querySelector(n===1?'#official h2':'[data-step="'+n+'"] h2');
     title.tabIndex=-1;
     title.focus({preventScroll:true});
     document.querySelector('.steps').scrollIntoView({block:'start'});
   }
   update();
 }
 function valid(){
   if(!all('[name=books]:checked').length || !all('[name=chapters]:checked').length || books.some(b=>b.querySelector('[name=books]').checked&&!b.querySelector('[name=chapters]:checked'))){warn('Choose a textbook or select chapters before continuing.');show(1);$('#alert').scrollIntoView();return false;}
   return true;
 }
 form.addEventListener('invalid',e=>{
   const panel=e.target.closest('[data-step]');
   if(panel)show(Number(panel.dataset.step),false);
   if(e.target.closest('details'))e.target.closest('details').open=true;
 },true);
 form.addEventListener('submit',e=>{
   if(!valid()||step!==3){e.preventDefault();e.stopImmediatePropagation();}
   else {remember();sessionStorage.setItem('lastPlanKey',key);}
 },true);
 form.addEventListener('change',update);
 form.addEventListener('input',remember);
 form.addEventListener('click',e=>{
   const b=e.target.closest('button');
   if(!b || b.closest('[hidden]'))return;
   if(b.hasAttribute('data-next') && valid() && form.reportValidity())show(step+1);
   if(b.hasAttribute('data-prev'))show(step-1);
   if(b.dataset.profile)field('depth').value=b.dataset.profile;
   if(b.dataset.choose){
     const book=b.closest('.material'), mode=b.dataset.choose;
     const list=[...book.querySelectorAll('[name=chapters]')];
     for(const box of list)box.checked=mode==='all'||box.dataset[mode]==='1';
     book.querySelector('[name=books]').checked=list.some(c=>c.checked);
   }
   update();
 });
 const refresh=document.querySelector('#refreshModels');
 if(refresh)refresh.onclick=async()=>{
   remember();refresh.disabled=true;
   const data=new FormData();
   data.set('ref',refresh.dataset.ref);
   try{await post('plan_refresh',data);location.reload();}
   catch(err){warn(err.message);refresh.disabled=false;$('#alert').scrollIntoView();}
 };
 const facets=['Curriculum','Class','Subject','Medium','Edition','Textbook'].map((name,i)=>{
   const label=document.createElement('label'),select=document.createElement('select');
   label.append(name,select);document.querySelector('#facets').append(label);
   select.onchange=()=>filter(i);
   return select;
 });
 function filter(changed=-1){
   let matches=books.map(b=>[b,JSON.parse(b.dataset.facets).map(String)]);
   facets.forEach((select,i)=>{
     if(i>changed){
       const options=[...new Set(matches.map(m=>m[1][i]).filter(Boolean))].sort();
       select.replaceChildren(new Option('All',''),...options.map(v=>new Option(v,v)));
     }
     if(select.value)matches=matches.filter(m=>m[1][i]===select.value);
   });
   const visible=new Set(matches.map(m=>m[0]));
   const q=document.querySelector('#material-filter').value.toLowerCase();
   for(const b of books)b.hidden=!visible.has(b)||!b.querySelector('summary').textContent.toLowerCase().includes(q);
 }
 document.querySelector('#material-filter').oninput=()=>filter(facets.length);
 filter();show(step,false);
})();
