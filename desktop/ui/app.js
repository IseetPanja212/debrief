// Debrief window. Inside the app it talks to Python through window.pywebview.api.
// In a plain browser it runs on an in-memory copy of the sample, for previews and tests.
'use strict';
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const still = matchMedia('(prefers-reduced-motion:reduce)').matches;
const MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ');
const LANES = [['r', 'Risk', 'Risks'], ['a', 'Assumption', 'Assumptions'], ['i', 'Issue', 'Issues'], ['d', 'Decision', 'Decisions'], ['c', 'Action', 'Actions']];
const S = { tab: 'notes', follow: null, st: null, meeting: null, scope: 'meeting', open: null, pref: 'system', system: 'night', model: null, animate: false };

// ---------- browser stand-in for the Python side
const mock = (() => {
  let store = { projects: [], current: 0, theme: 'system' }, demo = null;
  const sample = () => fetch('sample.json').then((r) => r.json());
  const lane = { Risk: 'r', Assumption: 'a', Issue: 'i', Decision: 'd', Action: 'c' };
  const deco = (m) => { m.items.forEach((it) => { it.lane = lane[it.type]; const i = m.notes.toLowerCase().indexOf(it.quote.toLowerCase()); it.span = i >= 0 ? [i, i + it.quote.length] : null; it.check = it.span ? 'found' : 'missing'; }); return m; };
  const state = () => ({ theme: store.theme, system: 'night', projects: store.projects.map((p) => ({ name: p.name, count: p.meetings.reduce((a, m) => a + m.items.length, 0) })), current: store.current, project: store.projects[store.current] || null });
  return {
    async get_state() { return state(); },
    async detect() { return { servers: [{ name: 'LM Studio', url: 'http://localhost:1234/v1', up: true, models: ['qwen3-14b-instruct'] }], pick: null }; },
    async set_model() { return true; },
    async new_project(name) { store.projects.unshift({ name, meetings: [] }); store.current = 0; return state(); },
    async select_project(i) { store.current = i; return state(); },
    async open_sample() { const d = await fetch('demo.json').then((r) => r.json()); demo = d; store.projects.unshift(JSON.parse(JSON.stringify(d.project))); store.current = 0; return state(); },
    async build(name, date, notes) { const s = await sample(); await new Promise((r) => setTimeout(r, 1500)); const m = deco({ id: Math.random().toString(16).slice(2, 10), name, date, notes, items: s.items.map((x) => ({ ...x, status: 'Open' })), model: 'qwen3-14b-instruct' }); store.projects[store.current].meetings.push(m); return { meeting: m, state: state() }; },
    async update_item(mid, id, f) { const it = store.projects[store.current].meetings.find((m) => m.id === mid).items.find((x) => x.id === id); Object.assign(it, f); return true; },
    async delete_item(mid, id) { const m = store.projects[store.current].meetings.find((x) => x.id === mid); m.items = m.items.filter((x) => x.id !== id); return true; },
    async export_excel() { return { path: 'Debrief\\Donor CRM migration RAID log.xlsx' }; },
    async set_theme(t) { store.theme = t; return true; },
    async reveal() { return true; },
    async follow(mid) {
      const p = store.projects[store.current], m = p.meetings.find((x) => x.id === mid);
      const def = { High: [4, 4], Medium: [3, 3], Low: [2, 2] };
      const heat = p.meetings.flatMap((x) => x.items).filter((it) => it.type === 'Risk' && !['Done', 'Closed'].includes(it.status)).map((it) => {
        const d = def[it.severity] || [3, 3], lk = +it.likelihood || d[0], im = +it.impact || d[1], n = lk * im;
        return { id: it.id, title: it.title, likelihood: lk, impact: im, rating: n >= 15 ? 'High' : n >= 8 ? 'Medium' : 'Low' };
      });
      if (demo && m === p.meetings[p.meetings.length - 1] && p.name === demo.project.name) return { ...demo.follow, heat };
      return { changes: { new: m.items, closed: [], open: [], overdue: [], first: true }, agenda: 'Agenda', status: 'Status', owners: [], heat: [] };
    },
    async recap(mid, owner) { return (demo && demo.recap[owner || '']) || { to: '', subject: 'Follow-ups', body: '' }; },
    async save_email(n, e) { (store.projects[store.current].emails ||= {})[n] = e; return true; },
    async send_email() { return { cut: false }; },
    async copy(t) { try { await navigator.clipboard.writeText(t); } catch (e) { /* preview only */ } return true; },
    async export_to(kind) { return { path: `Documents\\Debrief\\Donor CRM migration ${kind}` }; },
    async open_file() { return true; },
  };
})();
const api = () => (window.pywebview && window.pywebview.api) || mock;

function fmt(d) { if (!d) return ''; const [y, m, dd] = d.split('-').map(Number); return m ? `${dd} ${MONTHS[m - 1]} ${y}` : d; }
function toast(msg, action) {
  const t = $('toast');
  t.innerHTML = esc(msg) + (action ? ` <a id="ta">${esc(action.label)}</a>` : '');
  if (action) $('ta').onclick = action.run;
  t.classList.add('show'); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove('show'), action ? 6000 : 4000);
}

// ---------- theme
function applyTheme() {
  document.body.className = S.pref === 'system' ? S.system : S.pref;
  document.querySelectorAll('.themes button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.t === S.pref)));
}
document.querySelectorAll('.themes button').forEach((b) => (b.onclick = () => { S.pref = b.dataset.t; applyTheme(); api().set_theme(S.pref); }));

// ---------- the model
async function detect() {
  const box = $('model'); box.className = 'model wait'; $('m-name').textContent = 'Looking for a model'; $('m-note').textContent = ''; $('m-pick').hidden = true;
  const r = await api().detect();
  const opts = r.servers.filter((s) => s.up).flatMap((s) => s.models.map((m) => ({ v: `${s.url}|${m}`, l: `${m}`, s: s.name })));
  if (!opts.length) {
    box.className = 'model off';
    const up = r.servers.find((s) => s.up);
    $('m-name').textContent = up ? `${up.name} has no model loaded` : 'No model found';
    $('m-note').textContent = up ? 'Load a chat model, then check again.' : 'Open LM Studio, load a model and start its server, or start Ollama.';
    S.model = null;
  } else {
    box.className = 'model';
    const pick = opts.find((o) => r.pick && o.v === `${r.pick.url}|${r.pick.model}`) || opts[0];
    $('m-name').textContent = pick.s;
    $('m-pick').innerHTML = opts.map((o) => `<option value="${esc(o.v)}"${o === pick ? ' selected' : ''}>${esc(o.l)}${opts.some((x) => x.s !== o.s) ? ` (${esc(o.s)})` : ''}</option>`).join('');
    $('m-pick').hidden = false;
    S.model = pick.v;
  }
  updateBuild();
}
$('m-pick').onchange = (e) => { S.model = e.target.value; const [u, m] = S.model.split('|'); api().set_model(u, m); $('m-name').textContent = e.target.selectedOptions[0].textContent.match(/\(([^)]+)\)$/)?.[1] || $('m-name').textContent; };
$('m-check').onclick = detect;
function updateBuild() { $('e-build').disabled = !S.model; $('e-hint').textContent = S.model ? '' : 'Connect a model to build the log. Your notes stay on this computer.'; }

// ---------- views
function setState(st) { S.st = st; renderSide(); }
const project = () => S.st && S.st.project;
function view(which) { $('wire').innerHTML = ''; $('tabs').hidden = !['notes', 'follow'].includes(which); for (const id of ['notes', 'follow', 'editor', 'busy', 'start']) $(id).hidden = id !== which && !(which === 'busy' && id === 'editor'); }

function renderSide() {
  const p = project();
  $('projects').innerHTML = S.st.projects.map((x, i) => `<a data-i="${i}" class="${i === S.st.current ? 'on' : ''}"><svg class="ic" viewBox="0 0 24 24"><path d="M3 6h6l2 2h10v11H3z"/></svg><span class="t">${esc(x.name)}</span><span class="n">${x.count}</span></a>`).join('');
  $('projects').querySelectorAll('a').forEach((a) => (a.onclick = async () => { setState(await api().select_project(+a.dataset.i)); S.meeting = null; openLatest(); }));
  const ms = p ? [...p.meetings].reverse() : [];
  $('meetings').innerHTML = ms.length ? ms.map((m) => `<a data-id="${esc(m.id)}" class="${S.meeting && S.meeting.id === m.id ? 'on' : ''}"><svg class="ic" viewBox="0 0 24 24"><path d="M5 4h14v16H5z"/><path d="M9 9h6M9 13h6M9 17h3"/></svg><span class="t">${esc(m.name)}, ${esc(fmt(m.date))}</span></a>`).join('')
    : `<p class="empty-board" style="padding:4px 10px">${p ? 'No meetings yet' : 'Start a project first'}</p>`;
  $('meetings').querySelectorAll('a').forEach((a) => (a.onclick = () => openMeeting(p.meetings.find((m) => m.id === a.dataset.id), true)));
  $('new-meeting').hidden = !p;
  $('export').hidden = !p || !p.meetings.length;
  $('add').hidden = !p;
}

function openLatest() {
  const p = project();
  if (!p) { $('title').textContent = 'Debrief'; $('sub').textContent = ''; view('start'); renderBoard(); return; }
  if (!p.meetings.length) { newMeeting(); renderBoard(); return; }
  openMeeting(p.meetings[p.meetings.length - 1], true);
}

function openMeeting(m, animate) {
  S.meeting = m; S.open = null; S.animate = animate && !still;
  $('title').textContent = project().name;
  const found = m.items.filter((i) => i.span).length;
  $('sub').textContent = `${m.name}, ${fmt(m.date)}. ${m.items.length} items${m.model && m.model !== 'sample' ? `, read by ${m.model}` : m.model === 'sample' ? ', sample notes' : ''}.${found < m.items.length ? ` ${m.items.length - found} not found word for word in the notes.` : ''}`;
  renderNotes(); setTab('notes'); renderSide(); renderBoard();
  if (S.animate) sweep();
}

function renderNotes() {
  const m = S.meeting, items = m.items.filter((i) => i.span).sort((a, b) => a.span[0] - b.span[0]);
  let html = '', at = 0;
  for (const it of items) {
    html += esc(m.notes.slice(at, it.span[0]));
    html += `<span class="hl ${it.lane}${S.animate ? '' : ' on'}" data-k="${esc(it.id)}">${esc(m.notes.slice(it.span[0], it.span[1]))}<sup>${esc(it.id)}</sup></span>`;
    at = it.span[1];
  }
  html += esc(m.notes.slice(at));
  $('notes').innerHTML = `<div class="body">${html}</div>`;
}

function sweep() {
  const marks = [...document.querySelectorAll('#notes .hl')];
  let n = 0;
  const total = S.meeting.items.length;
  $('found').textContent = '0 items found';
  marks.forEach((mk, i) => setTimeout(() => {
    mk.classList.add('on');
    setTimeout(() => { document.querySelector(`.card[data-k="${CSS.escape(mk.dataset.k)}"]`)?.classList.add('in'); $('found').textContent = `${++n} of ${total} items found`; if (n === marks.length) finishSweep(); }, 450);
  }, 300 + i * 380));
  if (!marks.length) finishSweep();
}
function finishSweep() { document.querySelectorAll('.card').forEach((c) => c.classList.add('in')); $('found').textContent = countLabel(); S.animate = false; }
function countLabel() { const n = boardItems().length; return n === 1 ? '1 item' : `${n} items`; }

// ---------- board
function boardItems() {
  const p = project(); if (!p) return [];
  if (S.scope === 'project') return p.meetings.flatMap((m) => m.items.map((it) => ({ ...it, _m: m })));
  return S.meeting ? S.meeting.items.map((it) => ({ ...it, _m: S.meeting })) : [];
}
function renderBoard() {
  const items = boardItems();
  $('found').textContent = items.length ? countLabel() : 'No items yet';
  if (!items.length) { $('lanes').innerHTML = `<p class="empty-board">${project() ? 'Add meeting notes and Debrief fills this board with what it finds. Hover an item to see the sentence it came from.' : 'Your RAID log shows up here.'}</p>`; return; }
  $('lanes').innerHTML = LANES.map(([k, type, label]) => {
    const list = items.filter((i) => i.type === type);
    if (!list.length) return '';
    return `<div class="lane"><div class="lh"><i style="background:var(--${k})"></i>${label}<span>${list.length}</span></div>${list.map(card).join('')}</div>`;
  }).join('');
  document.querySelectorAll('.card').forEach((c) => {
    if (!S.animate) c.classList.add('in');
    c.onclick = (e) => { if (e.target.closest('.det')) return; S.open = S.open === c.dataset.k ? null : c.dataset.k; renderBoard(); focusMark(c.dataset.k); };
    c.onkeydown = (e) => { if (e.key === 'Enter' && !e.target.closest('.det')) c.click(); };
  });
  wireDetails();
}
function card(it) {
  const k = it.lane, other = S.scope === 'project' && S.meeting && it._m.id !== S.meeting.id;
  const meta = [it.owner, it.due && fmt(it.due), it.severity].filter(Boolean).join(', ') || (it.type === 'Decision' ? 'Agreed' : 'No owner');
  const open = S.open === it.id;
  return `<div class="card${open ? ' open lit' : ''}${it.status === 'Done' || it.status === 'Closed' ? ' done' : ''}" tabindex="0" data-k="${esc(it.id)}" data-m="${esc(it._m.id)}" style="--k:var(--${k})">
    <span class="id">${esc(it.id)}</span><span class="t">${esc(it.title)}</span><span class="o">${esc(meta)}</span>
    ${it.check === 'missing' ? '<span class="warn">Not found in the notes word for word. Check this one.</span>' : ''}
    ${other ? `<span class="from">From ${esc(it._m.name)}, ${esc(fmt(it._m.date))}</span>` : ''}
    ${open ? `<div class="det"><p>${esc(it.detail)}</p>
      <label>Owner<input data-f="owner" value="${esc(it.owner)}"></label><label>Due<input data-f="due" type="date" value="${esc(/^\d{4}-\d\d-\d\d$/.test(it.due) ? it.due : '')}"></label>
      ${it.type === 'Risk' || it.type === 'Issue' ? `<label>Severity<select data-f="severity">${['High', 'Medium', 'Low', ''].map((v) => `<option${v === it.severity ? ' selected' : ''} value="${v}">${v || 'Not set'}</option>`).join('')}</select></label>` : '<span></span>'}
      <label>Status<select data-f="status">${['Open', 'In progress', 'Done', 'Closed'].map((v) => `<option${v === (it.status || 'Open') ? ' selected' : ''}>${v}</option>`).join('')}</select></label>
      <div class="row"><span class="o">${it.quote ? `"${esc(it.quote)}"` : ''}</span><button class="link del">Delete</button></div></div>` : ''}
  </div>`;
}
function wireDetails() {
  const box = document.querySelector('.card.open'); if (!box) return;
  const mid = box.dataset.m, id = box.dataset.k, m = project().meetings.find((x) => x.id === mid), it = m.items.find((x) => x.id === id);
  box.querySelectorAll('[data-f]').forEach((el) => (el.onchange = async () => { it[el.dataset.f] = el.value; await api().update_item(mid, id, { [el.dataset.f]: el.value }); const o = S.open; renderBoard(); S.open = o; }));
  box.querySelector('.del').onclick = async () => {
    await api().delete_item(mid, id); m.items = m.items.filter((x) => x.id !== id); S.open = null;
    if (S.meeting && S.meeting.id === mid) { renderNotes(); document.querySelectorAll('#notes .hl').forEach((h) => h.classList.add('on')); }
    renderBoard(); toast(`Deleted ${id}`);
  };
}
document.querySelectorAll('#scope button').forEach((b) => (b.onclick = () => { S.scope = b.dataset.s; document.querySelectorAll('#scope button').forEach((x) => x.setAttribute('aria-pressed', String(x === b))); S.open = null; renderBoard(); }));

// ---------- the line between a card and its sentence
const app = $('app'), wire = $('wire');
function link(k) {
  document.querySelectorAll('.hl.lit').forEach((e) => e.classList.remove('lit')); wire.innerHTML = '';
  if (!k || !S.meeting) return;
  const mk = document.querySelector(`#notes .hl[data-k="${CSS.escape(k)}"]`), c = document.querySelector(`.card[data-k="${CSS.escape(k)}"][data-m="${CSS.escape(S.meeting.id)}"]`);
  if (!mk || !c || $('notes').hidden) return;
  mk.classList.add('lit');
  const A = app.getBoundingClientRect(), N = $('notes').getBoundingClientRect(), rs = mk.getClientRects(), r = rs[rs.length - 1], cr = c.getBoundingClientRect();
  if (r.bottom < N.top || r.top > N.bottom) return;
  const x1 = r.right - A.left + 4, y1 = r.top - A.top + r.height / 2, x2 = cr.left - A.left, y2 = cr.top - A.top + Math.min(cr.height / 2, 22);
  const len = Math.hypot(x2 - x1, y2 - y1) * 1.4;
  wire.innerHTML = `<path d="M${x1} ${y1} C ${x1 + 90} ${y1}, ${x2 - 90} ${y2}, ${x2} ${y2}" style="stroke:var(--ink)">${still ? '' : `<animate attributeName="stroke-dashoffset" from="${len}" to="0" dur=".45s" fill="freeze"/>`}</path><circle cx="${x1}" cy="${y1}" r="4" fill="var(--paper)" stroke="var(--ink)"/><circle cx="${x2}" cy="${y2}" r="4" fill="var(--ink)" stroke="var(--ink)"/>`;
}
function focusMark(k) { const mk = document.querySelector(`#notes .hl[data-k="${CSS.escape(k)}"]`); if (mk) { const N = $('notes').getBoundingClientRect(), r = mk.getBoundingClientRect(); if (r.top < N.top || r.bottom > N.bottom) mk.scrollIntoView({ block: 'center', behavior: still ? 'auto' : 'smooth' }); setTimeout(() => link(k), 350); } }
document.addEventListener('pointerover', (e) => { const t = e.target.closest('.card,.hl'); link(t ? t.dataset.k : (S.open || null)); });
$('notes').addEventListener('scroll', () => wire.innerHTML = '');
$('notes').addEventListener('click', (e) => { const h = e.target.closest('.hl'); if (h) { S.open = h.dataset.k; renderBoard(); document.querySelector(`.card[data-k="${CSS.escape(h.dataset.k)}"]`)?.scrollIntoView({ block: 'nearest' }); link(h.dataset.k); } });

// ---------- new meetings and building the log
function newMeeting() {
  S.meeting = null; renderSide();
  $('title').textContent = project().name; $('sub').textContent = 'Paste the notes from one meeting.';
  $('e-name').value = ''; $('e-date').value = new Date(Date.now() - new Date().getTimezoneOffset() * 6e4).toISOString().slice(0, 10); $('e-notes').value = '';
  view('editor'); updateBuild(); $('e-name').focus(); renderBoard();
}
$('add').onclick = $('new-meeting').onclick = newMeeting;
$('e-cancel').onclick = () => openLatest();
$('editor').onsubmit = async (e) => {
  e.preventDefault();
  if (!S.model) return;
  const [url, model] = S.model.split('|');
  view('busy'); $('busy-t').textContent = 'Reading your notes'; $('busy-s').textContent = `${model} is working on it. Long notes can take a minute.`;
  const t0 = Date.now(), tick = setInterval(() => { $('busy-s').textContent = `${model} is working on it, ${Math.round((Date.now() - t0) / 1000)} seconds so far.`; }, 1000);
  try {
    const r = await api().build($('e-name').value.trim(), $('e-date').value, $('e-notes').value, url, model);
    if (r.error) { toast(r.error); view('editor'); return; }
    setState(r.state);
    openMeeting(project().meetings.find((m) => m.id === r.meeting.id) || r.meeting, true);
    if (!r.meeting.items.length) toast('The model found nothing to log in these notes.');
  } catch (err) { toast(`Something went wrong: ${err.message || err}`); view('editor'); }
  finally { clearInterval(tick); $('busy').hidden = true; }
};
window.debrief = { progress(i, n) { if (n > 1) $('busy-t').textContent = `Reading part ${Math.min(i + 1, n)} of ${n}`; } };

// ---------- projects, sample, export
$('new-project').onclick = () => { S.st.project = null; view('start'); $('title').textContent = 'Debrief'; $('sub').textContent = ''; $('p-name').focus(); renderBoard(); };
$('p-form').onsubmit = async (e) => { e.preventDefault(); const n = $('p-name').value.trim(); if (!n) return; setState(await api().new_project(n)); $('p-name').value = ''; openLatest(); };
$('sample').onclick = async () => { setState(await api().open_sample()); openLatest(); };
$('export').onclick = async () => {
  const r = await api().export_excel();
  if (r.error) toast(r.error); else toast(`Saved ${r.path.split(/[\\/]/).pop()} in Documents\\Debrief`, { label: 'Show in folder', run: () => api().reveal(r.path) });
};


// ---------- follow through: what you do once the log exists
const TRACKERS = [
  ['jira', 'Jira', 'CSV for Jira\'s import wizard. When it asks for the date format, use yyyy-MM-dd.'],
  ['asana', 'Asana', 'CSV in Asana\'s column order. Items are assigned when the owner has an email saved below.'],
  ['smartsheet', 'Smartsheet', 'Excel file. In Smartsheet, choose Import, then Microsoft Excel.'],
  ['planner', 'Microsoft Planner', 'Planner has no import button, so this is an Excel table set up for a Power Automate flow that creates the tasks.'],
  ['calendar', 'Calendar', 'Every open due date as an all-day reminder. Open the file to add them to Outlook or Google Calendar.'],
];
function setTab(v) {
  S.tab = v;
  document.querySelectorAll('#tabs button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.v === v)));
  view(v);
  if (v === 'follow') renderFollow();
}
document.querySelectorAll('#tabs button').forEach((b) => (b.onclick = () => setTab(b.dataset.v)));

async function copyText(t, what) { await api().copy(t); toast(`Copied the ${what}`); }
const list = (rows, empty) => rows.length ? `<ul>${rows.map((i) => `<li><b>${esc(i.id)}</b> ${esc(i.title)}${i.owner ? ` <span>${esc(i.owner)}</span>` : ''}</li>`).join('')}</ul>` : `<p class="none">${empty}</p>`;

async function renderFollow() {
  const m = S.meeting; if (!m) return;
  const f = await api().follow(m.id); S.follow = f;
  const c = f.changes;
  const cells = [];
  for (let lk = 5; lk >= 1; lk--) for (let im = 1; im <= 5; im++) {
    const here = f.heat.filter((r) => r.likelihood === lk && r.impact === im), n = lk * im;
    cells.push(`<div class="cell ${n >= 15 ? 'hot' : n >= 8 ? 'warm' : 'cool'}">${here.map((r) => `<button class="chip" data-k="${esc(r.id)}" title="${esc(r.title)}">${esc(r.id)}</button>`).join('')}</div>`);
  }
  const risks = project().meetings.flatMap((x) => x.items.map((it) => ({ it, m: x }))).filter(({ it }) => it.type === 'Risk' && !['Done', 'Closed'].includes(it.status));
  const pick = (it, f2, v) => `<select data-f="${f2}" data-k="${esc(it.id)}">${[1, 2, 3, 4, 5].map((n) => `<option${n === v ? ' selected' : ''}>${n}</option>`).join('')}</select>`;
  $('follow').innerHTML = `
  <section class="fs"><h3>Send the follow-ups</h3>
    <p class="lead">One email per person with only their items, or a recap for everyone. It opens in your email app, so you can read it before you send it.</p>
    <div class="people">${f.owners.map((o) => `<div class="person"><span class="nm">${esc(o.name)}</span><span class="ct">${o.count === 1 ? '1 item' : `${o.count} items`}</span>
      <input type="email" data-n="${esc(o.name)}" value="${esc(o.email)}" placeholder="Email address" aria-label="${esc(o.name)}'s email"><button class="btn" data-o="${esc(o.name)}">Write email</button></div>`).join('') || '<p class="none">No one owns an open item from this meeting.</p>'}
    </div>
    <div class="acts2"><button class="btn" data-o="">Write a recap for everyone</button></div>
    <div class="compose" id="compose" hidden>
      <label>To<input id="c-to"></label><label>Subject<input id="c-subj"></label><label class="g">Message<textarea id="c-body"></textarea></label>
      <div class="erow"><span class="hint">Nothing is sent until you press Send in your email app.</span><button class="btn" id="c-copy">Copy text</button><button class="btn pri" id="c-open">Open in email app</button></div>
    </div>
  </section>
  <section class="fs"><h3>Put it where your team tracks work</h3>
    <div class="trackers">${TRACKERS.map(([k, n, h]) => `<div class="tr"><b>${n}</b><span>${h}</span><button class="btn" data-x="${k}">Save file</button></div>`).join('')}</div>
  </section>
  <section class="fs"><h3>Since the last meeting</h3>
    ${c.first ? '<p class="lead">This is the first meeting in the project. Next time, this shows what\'s new, what got closed and what\'s overdue.</p>' : ''}
    <div class="diff">
      <div><h4>New <span>${c.new.length}</span></h4>${list(c.new, 'Nothing new.')}</div>
      ${c.first ? '' : `<div><h4>Closed <span>${c.closed.length}</span></h4>${list(c.closed, 'Nothing closed yet.')}</div>
      <div><h4>Still open <span>${c.open.length}</span></h4>${list(c.open, 'Nothing carried over.')}</div>`}
      <div class="od"><h4>Overdue <span>${c.overdue.length}</span></h4>${list(c.overdue, 'Nothing overdue.')}</div>
    </div>
    <div class="txt"><div class="th"><h4>Next meeting's agenda</h4><button class="btn" id="cp-agenda">Copy agenda</button></div><pre>${esc(f.agenda)}</pre></div>
  </section>
  <section class="fs"><h3>Risks</h3>
    <p class="lead">Rate how likely each open risk is and how bad it would be, from 1 to 5. Until you rate one, its severity sets a starting point.</p>
    <div class="riskgrid">
      <div class="heat"><span class="ax y">Likelihood</span><div class="cells">${cells.join('')}</div><span class="ax x">Impact</span></div>
      <div class="rlist">${risks.map(({ it, m: rm }) => { const r = f.heat.find((h) => h.id === it.id) || { likelihood: 3, impact: 3, rating: 'Medium' }; return `<div class="rr" data-k="${esc(it.id)}"><span class="id">${esc(it.id)}</span><span class="t">${esc(it.title)}</span>
        <label>Likelihood ${pick(it, 'likelihood', r.likelihood)}</label><label>Impact ${pick(it, 'impact', r.impact)}</label><span class="rt ${r.rating.toLowerCase()}">${r.rating}</span></div>`; }).join('') || '<p class="none">No open risks.</p>'}</div>
    </div>
    <div class="txt"><div class="th"><h4>Status summary</h4><button class="btn" id="cp-status">Copy summary</button></div><p class="sum">${esc(f.status)}</p></div>
  </section>`;
  const F = $('follow');
  F.querySelectorAll('.person input').forEach((el) => (el.onchange = () => api().save_email(el.dataset.n, el.value)));
  F.querySelectorAll('[data-o]').forEach((b) => (b.onclick = async () => {
    const r = await api().recap(m.id, b.dataset.o);
    $('compose').hidden = false; $('c-to').value = r.to; $('c-subj').value = r.subject; $('c-body').value = r.body;
    $('compose').scrollIntoView({ block: 'nearest', behavior: still ? 'auto' : 'smooth' });
  }));
  $('c-copy').onclick = () => copyText($('c-body').value, 'email');
  $('c-open').onclick = async () => { const r = await api().send_email($('c-to').value, $('c-subj').value, $('c-body').value); toast(r.cut ? 'Opened a new email. The message was too long for a link, so paste it from your clipboard.' : 'Opened a new email in your email app.'); };
  F.querySelectorAll('[data-x]').forEach((b) => (b.onclick = async () => {
    const r = await api().export_to(b.dataset.x);
    if (r.error) toast(r.error); else toast(`Saved ${r.path.split(/[\\/]/).pop()}`, b.dataset.x === 'calendar' ? { label: 'Open', run: () => api().open_file(r.path) } : { label: 'Show in folder', run: () => api().reveal(r.path) });
  }));
  $('cp-agenda').onclick = () => copyText(f.agenda, 'agenda');
  $('cp-status').onclick = () => copyText(f.status, 'summary');
  F.querySelectorAll('.rr select').forEach((el) => (el.onchange = async () => {
    const it = project().meetings.flatMap((x) => x.items.map((i) => ({ i, x }))).find(({ i }) => i.id === el.dataset.k);
    const row = el.closest('.rr'), lk = row.querySelector('[data-f=likelihood]').value, im = row.querySelector('[data-f=impact]').value;
    Object.assign(it.i, { likelihood: lk, impact: im });
    await api().update_item(it.x.id, it.i.id, { likelihood: lk, impact: im });
    const y = F.scrollTop; await renderFollow(); F.scrollTop = y;
  }));
  F.querySelectorAll('.chip').forEach((b) => (b.onclick = () => { const r = F.querySelector(`.rr[data-k="${CSS.escape(b.dataset.k)}"]`); r?.classList.add('flash'); setTimeout(() => r?.classList.remove('flash'), 900); }));
}

// ---------- start
async function start() {
  if (start.done) return; start.done = true;
  const st = await api().get_state();
  S.pref = st.theme || 'system'; S.system = st.system === 'light' ? 'day' : 'night';
  applyTheme(); setState(st); openLatest(); detect();
  if (new URLSearchParams(location.search).has('sample') && !st.projects.length) $('sample').click();
}
if (window.pywebview) start(); else { addEventListener('pywebviewready', start); setTimeout(() => { if (!window.pywebview) start(); }, 400); }
