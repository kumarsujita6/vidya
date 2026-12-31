const $ = selector => document.querySelector(selector);
document.documentElement.dataset.theme = localStorage.theme || 'light';
$('#theme').onclick = () => {
  document.documentElement.dataset.theme = localStorage.theme = localStorage.theme === 'dark' ? 'light' : 'dark';
};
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
  if (!form.hasAttribute('action')) return;
  e.preventDefault();
  const op = e.submitter?.dataset.op || form.getAttribute('action');
  if (form.dataset.confirm && !confirm(form.dataset.confirm)) return;
  if (op === 'merge' && !confirm('Merge with the next item? The original evidence stays in the audit log.')) return;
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
async function processPages(work) {
  const res = await fetch('/pending/' + work.doc);
  const pending = await res.json();
  for (const page of pending) {
    $('#processing').textContent = 'Extracting page ' + page.num + ' of ' + work.pages + ' · Close to pause, resume from Textbooks.';
    const data = new FormData();
    data.set('key',page.id);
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
