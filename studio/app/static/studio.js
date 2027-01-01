const $ = selector => document.querySelector(selector);
document.documentElement.dataset.theme = localStorage.theme || 'light';
$('#theme').onclick = () => {
  document.documentElement.dataset.theme = localStorage.theme = localStorage.theme === 'dark' ? 'light' : 'dark';
};
if ($('#toggleSidebar')) {
  if (localStorage.sidebarCollapsed === '1') document.body.classList.add('sidebar-collapsed');
  $('#toggleSidebar').onclick = () => {
    const collapsed = document.body.classList.toggle('sidebar-collapsed');
    localStorage.sidebarCollapsed = collapsed ? '1' : '0';
  };
}
function warn(message) {
  $('#alert').hidden = false;
  $('#alert').textContent = message;
}
function dpi() { return localStorage.dpi || '130'; }
if ($('#dpi')) {
  $('#dpi').value = dpi();
  $('#saveDpi').onclick = () => {
    if ($('#dpi').value && $('#dpi').reportValidity()) {
      localStorage.dpi = $('#dpi').value;
      $('#saveDpi').textContent = 'Saved';
    }
  };
}
async function post(op, data) {
  data.set('dpi', dpi());
  const res = await fetch('/action/' + op, {method:'POST',body:data,headers:{'X-Vidya':'studio'}});
  const result = await res.json();
  if (!res.ok) throw Error(result.error || result.detail || 'Request failed');
  return result.url;
}
for (const select of document.querySelectorAll('[data-jump]')) select.onchange = () => select.form.submit();
document.addEventListener('submit', async e => {
  const form = e.target;
  if (form.method === 'get' && form.hasAttribute('method')) return;
  if (!/^[a-z_]+$/.test(form.getAttribute('action') || '') || form.id === 'bulkForm') return;
  e.preventDefault();
  const op = e.submitter?.dataset.op || form.getAttribute('action');
  if (form.dataset.confirm && !confirm(form.dataset.confirm)) return;
  if (op === 'merge' && !confirm('Join with the next item? The original evidence stays in the audit log.')) return;
  if (e.submitter) e.submitter.disabled = true;
  try {
    const url = await post(op, new FormData(form));
    if (op === 'upload') sessionStorage.setItem('processing',url);
    if (location.pathname + location.search === url.split('#')[0]) {
      history.replaceState(null,'',url);
      location.reload();
    } else location.assign(url);
  } catch (err) {
    warn(err.message);
    if (e.submitter) e.submitter.disabled = false;
  }
});
if ($('#copy')) $('#copy').onclick = async () => {
  try { await navigator.clipboard.writeText($('#prompt').value); $('#copy').textContent = 'Copied'; }
  catch { $('#prompt').select(); warn('Use Ctrl+C to copy the selected prompt.'); }
};
if ($('#zoom')) $('#zoom').oninput = e => $('#sheet').style.width = e.target.value + '%';
if ($('#fitWidth')) $('#fitWidth').onclick = () => {
  if ($('#sheet')) $('#sheet').style.width = '100%';
  if ($('#zoom')) $('#zoom').value = '100';
};
if ($('#fitPage')) $('#fitPage').onclick = () => {
  if ($('#sheet')) $('#sheet').style.width = '68%';
  if ($('#zoom')) $('#zoom').value = '68';
};
// Render reading-order, figure, table and math overlays on the PDF Inspector image.
function renderOverlays() {
  const host = $('#overlays');
  if (!host) return;
  host.innerHTML = '';
  let items = [];
  try { items = JSON.parse(host.dataset.regions || '[]'); } catch { return; }
  const show=k=>document.querySelector('[data-layer="'+k+'"]')?.checked ?? true;
  let previous=-10;
  for (const ov of items) {
    const layer=ov.decorative?'decorative':ov.math?'math':['figure','table'].includes(ov.kind)?ov.kind:'text';
    if (!show(layer) || (ov.unresolved && !show('unresolved'))) continue;
    if (!ov.box || ov.box.length !== 4) continue;
    const [x, y, r, b] = ov.box;
    const div = document.createElement('div');
    let cls = 'ov-box';
    let tag = ov.order ? String(ov.order) : '';
    if (ov.kind === 'figure') { cls += ' ov-fig'; tag = 'FIG'; }
    else if (ov.kind === 'table') { cls += ' ov-tbl'; tag = 'TBL'; }
    else if (ov.math) { cls += ' ov-math'; tag += ' ∑'; }
    div.className = cls;
    Object.assign(div.style, {left:x+'%', top:y+'%', width:Math.max(0.5,r-x)+'%', height:Math.max(0.5,b-y)+'%'});
    if (tag && show('order') && Math.abs(y-previous)>4) {
      previous=y;
      const sp = document.createElement('span');
      sp.textContent = tag;
      div.appendChild(sp);
    }
    host.appendChild(div);
  }
}
renderOverlays();
for (const el of document.querySelectorAll('[data-layer]')) el.onchange=renderOverlays;
if ($('#toggleOverlays')) {
  $('#toggleOverlays').onchange = e => {
    if ($('#overlays')) $('#overlays').hidden = !e.target.checked;
  };
}
function highlight(el) {
  if (!$('#region')) return;
  $('#region').hidden = !el.dataset.box;
  if (!el.dataset.box) return;
  const [x,y,right,bottom] = JSON.parse(el.dataset.box);
  Object.assign($('#region').style,{left:x+'%', top:y+'%',width:(right-x)+'%',height:(bottom-y)+'%'});
  const viewer = $('.viewer');
  viewer.scrollTo({top:$('#region').offsetTop-viewer.clientHeight/3,left:$('#region').offsetLeft-viewer.clientWidth/4});
}
for (const el of document.querySelectorAll('[data-box]')) {
  el.ontoggle = () => { if (el.open) highlight(el); };
  el.onfocusin = () => highlight(el);
}
const focus = document.getElementById(location.hash.slice(1));
if (focus && focus.tagName==='DETAILS') {
  focus.open = true;
  window.addEventListener('load', () => {focus.scrollIntoView({block:'center'}); highlight(focus);});
}
// Unresolved issue traversal and keyboard navigation.
let issueCursor = -1;
function jumpIssue(delta) {
  const nodes = [...document.querySelectorAll('details.source[data-status="Pending"], details.source[data-status="Uncertain"]')];
  if (!nodes.length) return;
  issueCursor = (issueCursor + delta + nodes.length) % nodes.length;
  const target = nodes[issueCursor];
  target.open = true;
  target.scrollIntoView({block:'center'});
  highlight(target);
}
if ($('#nextUnresolved')) $('#nextUnresolved').onclick = () => jumpIssue(1);
if ($('#prevUnresolved')) $('#prevUnresolved').onclick = () => jumpIssue(-1);
document.addEventListener('keydown', e => {
  const tag = (e.target && e.target.tagName) || '';
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
  if (e.altKey && e.key === 'ArrowDown') { e.preventDefault(); jumpIssue(1); }
  else if (e.altKey && e.key === 'ArrowUp') { e.preventDefault(); jumpIssue(-1); }
  else if (e.key === '[' && $('#prevPage')) $('#prevPage').click();
  else if (e.key === ']' && $('#nextPage')) $('#nextPage').click();
});
// Bulk local PDF preview with natural numeric chapter ordering.
let bulkList = [];
function guessChNum(name) {
  const lower = name.toLowerCase();
  if (/(prelim|preface|front|cover|ps\.)/.test(lower)) return 0;
  let m = lower.match(/(?:chapter|chap|ch|unit|lesson)[_\-\s]*0*(\d{1,3})/);
  if (m) return Number(m[1]);
  m = lower.match(/^[a-z]{3,6}\d(\d{2})\.pdf$/);
  if (m) return Number(m[1]);
  m = lower.match(/(?:^|[^a-z0-9])0*(\d{1,3})(?:[^0-9]|$)/);
  return m ? Number(m[1]) : 999;
}
function renderBulkPreview(fileList) {
  bulkList = [...fileList].filter(f => f.name.toLowerCase().endsWith('.pdf'))
    .sort((a,b) => guessChNum(a.name) - guessChNum(b.name) || a.name.localeCompare(b.name, undefined, {numeric:true}));
  const host = $('#bulkPreview');
  if (!host) return;
  if (!bulkList.length) { host.innerHTML = '<p>No PDF files selected.</p>'; return; }
  const rows = bulkList.map((f, idx) => {
    const ch = guessChNum(f.name);
    const numVal = ch === 999 ? idx + 1 : ch;
    const titleVal = f.name.replace(/\.pdf$/i,'').replace(/[_\-]+/g,' ');
    return `<tr><td><input type="number" min="0" data-bulk-num="${idx}" value="${numVal}"></td><td>${f.name}</td><td><input type="text" data-bulk-title="${idx}" value="${titleVal}"></td><td>${(f.size/1024).toFixed(0)} KiB</td></tr>`;
  }).join('');
  host.innerHTML = `<table><thead><tr><th>Ch #</th><th>Filename</th><th>Title</th><th>Size</th></tr></thead><tbody>${rows}</tbody></table>`;
}
if ($('#bulkFiles')) $('#bulkFiles').onchange = e => renderBulkPreview(e.target.files);
if ($('#bulkFolder')) $('#bulkFolder').onchange = e => renderBulkPreview(e.target.files);
if ($('#bulkForm')) {
  $('#bulkForm').onsubmit = async e => {
    e.preventDefault();
    if (!bulkList.length) { warn('Select one or more PDF files first.'); return; }
    const meta = {};
    const fd = new FormData();
    fd.set('book', e.target.book.value);
    if (e.target.create_chapters?.checked) fd.set('create_chapters', '1');
    bulkList.forEach((f, idx) => {
      const numEl = document.querySelector(`[data-bulk-num="${idx}"]`);
      const titleEl = document.querySelector(`[data-bulk-title="${idx}"]`);
      meta[f.name] = {chapter_num: Number(numEl?.value || idx + 1), title: titleEl?.value || f.name};
      fd.append('files', f, f.name);
    });
    fd.set('meta_json', JSON.stringify(meta));
    $('#bulkSubmit').disabled = true;
    try {
      const url = await post('bulk_upload', fd);
      location.assign(url);
    } catch (err) {
      warn(err.message);
      $('#bulkSubmit').disabled = false;
    }
  };
}
async function processPages(work) {
  const res = await fetch('/pending/' + work.doc);
  const pending = await res.json();
  for (const page of pending) {
    $('#processing').textContent = 'Extracting page ' + page.num + ' of ' + work.pages + ' · Close to pause, resume from Textbooks.';
    const data = new FormData();
    data.set('key',page.id);
    data.set('intelligent','1');
    await post('extract',data);
  }
  location.replace('/inspector?page=' + work.first);
}
for (const link of document.querySelectorAll('.resume')) {
  link.onclick = () => sessionStorage.setItem('processing',link.getAttribute('href'));
}
if ($('#work') && sessionStorage.getItem('processing') === location.pathname + location.search) {
  sessionStorage.removeItem('processing');
  processPages($('#work').dataset).catch(err => warn(err.message));
}

function transferLabel(job, last, now) {
  const bytes = job.bytes_downloaded, total = job.total_bytes;
  const speed = last && now > last.time ? (bytes-last.bytes)*1000/(now-last.time) : 0;
  let text = bytes + (total ? ' / '+total+' bytes · '+(100*bytes/total).toFixed(1)+'%' : ' bytes');
  if (speed>0) text += ' · '+(speed/1024).toFixed(1)+' KiB/s'+(total?' · ~'+Math.ceil((total-bytes)/speed)+' s remaining':'');
  return text+' · Retries '+job.retries+(job.error?' · '+job.error:'');
}
const samples = new Map();
async function refreshDownloads(left=900) {
  if (!left) return warn('Live updates paused after 30 minutes. Refresh to continue.');
  try {
    const res = await fetch('/download-jobs');
    if (!res.ok) throw Error();
    let active = false;
    for (const job of await res.json()) {
      const el = document.querySelector('[data-download="'+job.id+'"]');
      if (!el) continue;
      if (job.state !== el.dataset.state) return location.reload();
      if (!['Queued','Running'].includes(job.state)) continue;
      active = true;
      const now = performance.now();
      el.querySelector('[data-transfer]').textContent=transferLabel(job,samples.get(job.id),now);
      samples.set(job.id,{time:now,bytes:job.bytes_downloaded});
      if (job.total_bytes) {
        const bar = el.querySelector('progress') || el.firstElementChild.appendChild(document.createElement('progress'));
        bar.max=job.total_bytes;
        bar.value=job.bytes_downloaded;
      }
    }
    if (active) setTimeout(()=>refreshDownloads(left-1),2000);
  } catch { warn('Download status unavailable. Refresh to reconnect.'); }
}
if (document.querySelector('[data-download][data-state="Running"],[data-download][data-state="Queued"]')) refreshDownloads();

async function refreshProcess(el,left=1800) {
  if (!left) return warn('Refresh for further progress updates.');
  const s=await (await fetch('/processing/'+el.dataset.doc)).json();
  if (!['Queued','Running'].includes(s.state)) return location.reload();
  el.textContent=s.state+' · page '+(s.current||'—')+' · '+s.processed+'/'+s.total+' ('+s.percent+'%) · '+s.pending+' pending · '+s.failed+' failed · '+s.ocr+' OCR · '+s.review+' to review · '+s.elapsed+' s';
  $('#processBar').value=s.percent;
  setTimeout(()=>refreshProcess(el,left-1),2000);
}
const processPanel=$('#processingStatus');
if (processPanel && ['Queued','Running'].includes(processPanel.dataset.state)) refreshProcess(processPanel);

for (const button of document.querySelectorAll('[data-copy]')) button.onclick=async()=>{
  const input=document.getElementById(button.dataset.copy);
  try { await navigator.clipboard.writeText(input.value); button.textContent='Copied'; }
  catch { input.select(); warn('Use Ctrl+C to copy.'); }
};
if ($('#selectAll')) $('#selectAll').onclick=()=>{
  const seen=new Set();
  for (const el of document.querySelectorAll('[form="sendPackets"]')) {
    el.checked=el.dataset.approved!=='1' && !seen.has(el.dataset.section);
    seen.add(el.dataset.section);
  }
};
async function aiStatus(left) {
  const jobs=await (await fetch('/ai-state')).json();
  if (!jobs.length) return location.reload();
  $('#liveAI').textContent=jobs.map(j=>'#'+j.id+' '+j.state).join(' · ');
  if(left) setTimeout(()=>aiStatus(left-1),3000);
}
if ($('#liveAI')) aiStatus(900);
async function pollBookJobs(left=600, wasActive=false) {
  if (!left) return;
  const rows = [...document.querySelectorAll('[data-book-job]')];
  if (!rows.length) return;
  try {
    const res = await fetch('/book-jobs');
    if (!res.ok) return;
    const jobs = await res.json();
    const active = jobs.some(j => ['Queued','Running'].includes(j.state));
    if (wasActive && !active) return location.reload();
    if (active) setTimeout(() => pollBookJobs(left - 1, true), 2500);
  } catch { /* ignore transient poll failure */ }
}
if (document.querySelector('[data-book-job]')) pollBookJobs();

const welcomePlan = $('#welcomePlan');
if (welcomePlan) welcomePlan.showModal();
if ($('#planSend')) {
  const choices = [...document.querySelectorAll('input[form="planSend"]')];
  const select = $('#pickPlan');
  function countPlan() {
    const n = choices.filter(x => x.checked).length;
    $('#planCount').textContent = n + ' selected · maximum ' + select.dataset.max;
    $('#planSend').querySelector('button:last-child').disabled = !n || n > Number(select.dataset.max);
  }
  select.onclick = () => {
    choices.forEach((x,i) => { x.checked = i < Number(select.dataset.max); });
    countPlan();
  };
  choices.forEach(x => x.addEventListener('change', countPlan));
  countPlan();
}
