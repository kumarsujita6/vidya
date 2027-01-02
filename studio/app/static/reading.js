(() => {
 const reader=$('#reader'), tools=$('#lessonLanguage');
 if(!tools)return;
 const sections=[...reader.querySelectorAll('.reading-section')];
 const blocks=[...reader.querySelectorAll('.passage')];
 // Collapse only consecutive identical headings with identical evidence.
 // Leave the source mappings and the saved answer untouched.
 for (const [index,block] of blocks.entries()) {
   const prior=blocks[index-1];
   if(block.dataset.block!=='heading'||prior?.dataset.block!=='heading'||
      !block.dataset.sources||block.dataset.sources!==prior.dataset.sources||
      block.dataset.kind!==prior.dataset.kind||block.querySelector('figure,pre'))continue;
   const heading=el=>[...el.querySelectorAll('[lang] h3')].map(h=>[h.parentElement.lang,h.textContent.trim()]);
   if(heading(block).length && JSON.stringify(heading(block))===JSON.stringify(heading(prior))){
     block.querySelector('.copies').hidden=true;
   }
 }
 const key='reading:'+reader.dataset.location;
 localStorage.lastLesson=reader.dataset.call;
 const toc=$('#toc');
 function jump(index){
   const section=sections[index];
   if(section){section.scrollIntoView();toc.selectedIndex=index;}
 }
 toc.onchange=()=>jump(toc.selectedIndex);
 $('#nextSection').onclick=()=>jump(toc.selectedIndex+1);
 $('#previousSection').onclick=()=>jump(toc.selectedIndex-1);
 let waiting=false;
 function position(){
   waiting=false;
   const top=$('.reading-tools').getBoundingClientRect().height+24;
   const index=Math.max(0,sections.findLastIndex(s=>s.getBoundingClientRect().top<=top+140));
   toc.selectedIndex=index;
   $('#previousSection').disabled=index===0;
   $('#nextSection').disabled=index===sections.length-1;
   const first=sections[0].getBoundingClientRect().top;
   const last=sections.at(-1).getBoundingClientRect().bottom;
   $('#readingProgress').value=Math.min(1,Math.max(0,(innerHeight-first)/Math.max(1,last-first)));
   const block=blocks.findIndex(b=>!b.hidden&&b.getBoundingClientRect().bottom>top);
   if(block>=0 && first<innerHeight && !$('#lessonSearch').value)
     localStorage.setItem(key,String(block));
 }
 function track(){
   if(!waiting) requestAnimationFrame(position);
   waiting=true;
 }
 addEventListener('scroll',track,{passive:true});
 function layout(){
   reader.classList.toggle('dual',$('#arrangement').value==='parallel');
   reader.classList.toggle('odia-first',$('#odiaFirst').checked);
   reader.style.setProperty('--leading',$('#leading').value);
   reader.style.setProperty('--measure',$('#measure').value);
   let missing=false;
   for (const el of reader.querySelectorAll('.copies')){
     for(const copy of el.querySelectorAll('[lang]'))copy.hidden=tools.value!=='both' && tools.value!==copy.lang;
     let msg=el.querySelector('small');
     if(!msg){msg=document.createElement('small');el.append(msg);}
     const absent=['en','or'].filter(lang=>(tools.value==='both'||tools.value===lang)&&!el.querySelector('[lang="'+lang+'"]'));
     msg.hidden=!absent.length;
     msg.textContent=absent.map(l=>l==='or'?'Odia unavailable':'English unavailable').join(' · ');
     if(absent.length)missing=true;
   }
   $('#missingLanguage').hidden=!missing;
   track();
 }
 if(!reader.querySelector('[lang=or]'))tools.value='en';
 else if(!reader.querySelector('[lang=en]'))tools.value='or';
 for(const field of reader.querySelectorAll('.reading-options select,.reading-options input')){
   const pref='reader-'+field.id;
   if(field.id!=='lessonLanguage'&&localStorage[pref]!==undefined){
     if(field.type==='checkbox')field.checked=localStorage[pref]==='true';
     else if([...field.options].some(o=>o.value===localStorage[pref]))field.value=localStorage[pref];
   }
   field.onchange=()=>{localStorage[pref]=field.type==='checkbox'?field.checked:field.value;layout();};
 }
 reader.addEventListener('scroll',track,{passive:true});
 const resume=blocks[Number(localStorage.getItem(key)??-1)];
 layout();
 if(resume && !resume.hidden && !location.hash)requestAnimationFrame(()=>resume.scrollIntoView());
 $('#hideAnswers').onclick=()=>reader.querySelectorAll('.passage details').forEach(d=>d.open=false);
 $('#present').onclick=async()=>{
   try{
     if(document.fullscreenElement)await document.exitFullscreen();
     else await reader.requestFullscreen();
   }catch{warn('Full screen unavailable. Use Focus and increase text size.');}
 };
 document.addEventListener('fullscreenchange',()=>{
   track();
   $('#present').textContent=document.fullscreenElement?'Exit full screen':'Teach full screen';
 });
 $('#compareLesson').addEventListener('click',()=>{
   $('#comparisonOptions').hidden=!document.body.classList.contains('lesson-compare');
 });
 $('#split').oninput=e=>reader.style.setProperty('--split',e.target.value+'%');
 const dialog=$('#enlarge');
 function enlarge(img){
   dialog.querySelector('img').alt=img.alt;
   dialog.querySelector('img').src=img.src;
   dialog.showModal();
 }
 dialog.querySelector('input').oninput=e=>dialog.querySelector('img').style.width=e.target.value+'%';
 function interactive(el,fn){
   el.onclick=fn;
   el.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();fn();}};
 }
 function zoomable(img){
   img.tabIndex=0;img.setAttribute('role','button');
   interactive(img,()=>enlarge(img));
   img.onerror=()=>img.replaceWith('Image unavailable. Inspect the original PDF.');
 }
 reader.querySelectorAll('figure img').forEach(zoomable);
 $('#sourcePage').onchange=e=>{
   for(const pane of reader.querySelectorAll('.source-pane')){
     pane.querySelector('img')?.remove();
     if(e.target.value){
       const img=new Image();
       img.alt=e.target.selectedOptions[0].text;
       img.loading='lazy';img.src='/image/'+e.target.value;
       zoomable(img);pane.prepend(img);pane.scrollTop=0;
     }
   }
 };
 for(const source of reader.querySelectorAll('[data-origin]'))interactive(source,()=>{
   const pair=source.closest('.reading-pair');
   for(const el of pair.querySelectorAll('[data-origin]'))el.classList.toggle('linked',el===source);
   for(const block of pair.querySelectorAll('.passage'))block.classList.toggle('linked',block.dataset.sources.split(' ').includes(source.dataset.origin));
   const target=pair.querySelector('.passage.linked:not([hidden])');
   if(target)target.scrollIntoView({block:'nearest'});
 });
})();
