(() => {
  const root = document.querySelector('.factory, body[data-view=home] article');
  if (!root) return;
  const shelf = root.querySelector('.shelf'), toggle = root.querySelector('#shelfToggle');
  if (shelf) {
    const change = list => {
      shelf.classList.toggle('list',list);
      toggle.textContent = list?'Grid view':'List view';
    };
    change(localStorage.shelf==='list');
    toggle.onclick = () => {
      const list=!shelf.classList.contains('list');
      localStorage.shelf=list?'list':'grid';
      change(list);
    };
  }
  let busy = false;
  const confirmBox = root.querySelector('[data-factory=start] [name=confirm]');
  if (confirmBox) window.addEventListener('pageshow', e => {
    confirmBox.checked = false;
    if (e.persisted) location.reload();
  });
  const submit = async (op, data, button) => {
    if (busy) return;
    busy = true;
    button.disabled = true;
    try {
      const res = await fetch('/factory/action/' + op, {
        method:'POST', headers:{'X-Vidya':'studio','Content-Type':'application/json'},
        body: JSON.stringify(data)
      });
      const result = await res.json();
      if (!res.ok) throw Error(result.error || 'Unable to perform this action.');
      if (result.message) {
        button.closest('form').querySelector('output').textContent=result.message;
        button.disabled=false;busy=false;return;
      }
      if (op==='preview' || op==='start') {
        sessionStorage.removeItem(sessionStorage.getItem('lastPlanKey'));
        sessionStorage.removeItem('studioPlan:?edit='+data.job);
      }
      location.assign(result.url);
    } catch (err) {
      warn(err.message);
      document.querySelector('#alert').scrollIntoView();
      button.disabled = false;
      busy = false;
    }
  };
  root.addEventListener('click', event => {
    const button = event.target.closest('[data-command]');
    if (!button) return;
    const {command, job, work} = button.dataset;
    if (['cancel','revoke'].includes(command) && !confirm('Stop further production? A request may already have been sent.')) return;
    submit(command,{job,work},button);
  });
  root.addEventListener('submit', event => {
    const form = event.target;
    const op = form.dataset.factory;
    if (!op) return;
    event.preventDefault();
    const f = new FormData(form);
    let data = Object.fromEntries(f);
    for (const box of form.querySelectorAll('input[type=checkbox]')) data[box.name] = box.checked;
    if (op === 'preview') {
      const budget = {};
      for (const input of form.querySelectorAll('[data-budget]')) budget[input.name] = Number(input.value);
      const minutes = v => Number(v.slice(0,2))*60 + Number(v.slice(3));
      const {zone,start,begin,end,resume,awake,battery,name,scope,section,task,language,depth,audience,strategy,effort,format,hours,priority} = data;
      const images = f.get("diagram");
      const offset = zone === 'UTC' ? 'Z' : '+05:30';
      const schedule = {zone,start:start ? Date.parse(start+offset)/1000 : 0,begin:minutes(begin),end:minutes(end),resume,awake,battery};
      data = {books:f.getAll('books'),chapters:f.getAll('chapters'),additions:f.getAll('additions'),budget,schedule,name,scope,section,task,language,depth,audience,strategy,effort,images,format,hours,priority};
    }
    submit(op,data,event.submitter || form.querySelector('button'));
  });
  const preset = root.querySelector('#preset');
  if (preset) {
    preset.onchange = () => {
      const values = JSON.parse(preset.dataset.presets)[preset.value];
      if (values) for (const el of root.querySelectorAll('[data-budget]')) el.value = values[el.name];
    };
    for (const el of root.querySelectorAll('[data-budget]')) el.oninput = () => preset.value = 'Custom';
    root.querySelector('#material-filter').oninput = e => {
      for (const m of root.querySelectorAll('.material')) m.hidden = !m.querySelector('summary').textContent.toLowerCase().includes(e.target.value.toLowerCase());
    };
    for (const m of root.querySelectorAll('.material')) m.onchange = e => {
      const book = m.querySelector('[name=books]');
      if (e.target === book) {
        for (const box of m.querySelectorAll('[name=chapters]')) box.checked = book.checked;
      } else book.checked = !!m.querySelector('[name=chapters]:checked');
      if (!book.checked) for (const box of m.querySelectorAll('input')) box.checked = false;
    };
  }
  const state=root.querySelector('#jobState'), query=root.querySelector('#jobQuery');
  function decorate(){
    for(const table of root.querySelectorAll('.chapter-grid table')){
      for(const row of table.tBodies[0].rows) [...row.cells].forEach((cell,i)=>cell.dataset.label=table.rows[0].cells[i].textContent);
    }
    if(!state)return;
    let count=0;
    for(const row of root.querySelectorAll('.job-entry')){
      const value=row.dataset.state;
      const ok=state.value==='All jobs'||state.value===value||
        (state.value==='Needs attention' && ['Attention','Quota','Network','Provider','Authentication'].includes(value))||
        (state.value==='Running' && value==='Queued');
      row.hidden=!ok||!row.textContent.toLowerCase().includes(query.value.toLowerCase());
      if(!row.hidden)count++;
    }
    root.querySelector('#jobCount').textContent=count+' matching jobs';
  }
  if(state)state.onchange=query.oninput=decorate;
  decorate();
  async function poll() {
    const live = document.querySelector('#production-live[data-poll]');
    if (!live || busy) return;
    try {
      if (!document.hidden && !live.contains(document.activeElement)) {
        const res = await fetch(location.href);
        if (!res.ok) throw Error();
        const next = new DOMParser().parseFromString(await res.text(),'text/html').querySelector('#production-live');
        if (next && !busy && !live.contains(document.activeElement) && next.textContent !== live.textContent && !live.querySelector('details[open], [name=cap]:valid')) {
          const y = scrollY;
          for (const box of live.querySelectorAll('.f-scroll')) {
            const replacement = next.querySelector('.f-scroll');
            if (replacement) replacement.dataset.left = box.scrollLeft;
          }
          live.replaceWith(next);
          decorate();
          for (const box of next.querySelectorAll('[data-left]')) box.scrollLeft = Number(box.dataset.left);
          scrollTo(0,y);
        }
      }
    } catch { warn('Connection interrupted. Reconnecting to local Studio.'); }
    setTimeout(poll,3500);
  }
  setTimeout(poll,3500);
})();
