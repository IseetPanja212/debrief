import { PRESETS, diagnose, findAny, advice, chat } from './llm.js';
import { TYPES, SEVERITIES, STATUSES, extractRaid, assignIds } from './raid.js';
import { toCSV, toMarkdown, toXLSX } from './export.js';
import { SAMPLE, SAMPLE_ITEMS } from './sample.js';

const $ = id => document.getElementById(id);
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* storage off or full */ } }
};

let log = store.get('raid-log-v1', []);
let settings = { preset: 'auto', url: PRESETS.lmstudio.url, model: '', ...store.get('raid-settings-v1', {}) };
let connected = false;
let filter = '';
let running = null;
let freshIds = new Set();

const saveLog = () => store.set('raid-log-v1', log);
const saveSettings = () => store.set('raid-settings-v1', settings);

function setMsg(el, text, kind = '') { el.textContent = text; el.className = 'msg' + (kind ? ' ' + kind : ''); }

// ---------- connection ----------
function setConnected(on, label = '') {
  connected = on;
  const pill = $('conn-pill');
  pill.textContent = on ? label : 'No model connected';
  pill.className = 'pill ' + (on ? 'on' : 'off');
  $('extract').disabled = !on;
}

function fillModels(models) {
  const sel = $('model');
  const before = sel.value;
  sel.replaceChildren(...models.map(m => new Option(m, m)));
  sel.value = models.includes(settings.model) ? settings.model : models.includes(before) ? before : models[0] || '';
  settings.model = sel.value;
  $('model-row').hidden = !models.length;
  saveSettings();
}

const APP_NAME = { lmstudio: 'LM Studio', ollama: 'Ollama', custom: 'Model server' };
let checking = false;
let appName = 'Model';

// Find the model server, or explain exactly what's stopping the connection.
async function check() {
  if (checking) return;
  checking = true;
  try {
    let r;
    if (settings.preset === 'auto') r = await findAny();
    else r = { ...(await diagnose(settings.preset === 'custom' ? settings.url : PRESETS[settings.preset].url)), key: settings.preset };
    if (settings.preset === 'auto') $('base-url').value = r.url;
    settings.url = r.url;
    showState(r);
    if (r.state === 'ok') {
      fillModels(r.models);
      appName = APP_NAME[r.key] || 'Model';
      setConnected(true, `${appName}: ${settings.model}`);
    } else {
      $('model-row').hidden = true;
      setConnected(false);
    }
  } finally { checking = false; }
}

function showState(r) {
  const a = advice(r.state, r.key, location.origin);
  const tone = r.state === 'ok' ? 'ok' : r.state === 'down' ? 'bad' : 'fix';
  $('conn-state').className = `conn ${tone}`;
  $('conn-title').textContent = a.title;
  $('conn-body').textContent = a.body;
}

// ---------- extraction ----------
async function runExtract() {
  const notes = $('notes').value;
  if (!notes.trim()) { setMsg($('run-msg'), 'Paste some meeting notes first.', 'err'); return; }
  const meetingDate = $('meeting-date').value;
  const source = $('source').value.trim() || meetingDate;
  running = new AbortController();
  $('extract').disabled = true; $('stop').hidden = false;
  const t0 = performance.now();
  try {
    const items = await extractRaid(notes, {
      meetingDate, project: $('project').value.trim(), source, existing: log,
      complete: (messages, schema) => chat(settings.url, settings.model, messages, { schema, signal: running.signal }),
      onProgress: (i, n) => setMsg($('run-msg'), n > 1 ? `Reading part ${i} of ${n}. Local models can take a minute...` : 'Reading your notes. Local models can take a minute...')
    });
    if (log.some(i => i.sample)) log = [];
    log.push(...items);
    freshIds = new Set(items.map(i => i.id));
    saveLog();
    filter = ''; render();
    const secs = Math.round((performance.now() - t0) / 1000);
    const unverified = items.filter(i => i.check === 'missing').length;
    setMsg($('run-msg'), items.length
      ? `Added ${items.length} item${items.length > 1 ? 's' : ''} in ${secs}s.` + (unverified ? ` ${unverified} couldn't be matched to your notes, so check those.` : '')
      : 'The model found nothing to log in those notes.', items.length ? 'ok' : '');
  } catch (e) {
    setMsg($('run-msg'), e.message, 'err');
  } finally {
    running = null;
    $('extract').disabled = !connected; $('stop').hidden = true;
  }
}

function loadSample() {
  $('project').value = SAMPLE.project;
  $('meeting-date').value = SAMPLE.meetingDate;
  $('source').value = SAMPLE.source;
  $('notes').value = SAMPLE.notes;
  if (connected) { setMsg($('run-msg'), 'Sample notes loaded. Click Build RAID log to run them through your model.'); return; }
  if (log.length && !log.every(i => i.sample) && !confirm('Show the sample output? Your current log stays saved and comes back when you clear the sample.')) return;
  if (!log.every(i => i.sample)) store.set('raid-log-backup-v1', log);
  log = SAMPLE_ITEMS.map(i => ({ ...i, status: 'Open', source: SAMPLE.source, check: 'found', sample: true }));
  freshIds = new Set();
  render();
  setMsg($('run-msg'), 'Showing sample output. Connect your model to run real notes.');
}

// ---------- table ----------
function el(tag, props = {}, ...kids) {
  const n = document.createElement(tag);
  Object.assign(n, props);
  n.append(...kids);
  return n;
}
function select(options, value, cls, onChange, label) {
  const s = el('select', { className: cls, ariaLabel: label });
  s.append(...options.map(o => new Option(o || '-', o)));
  s.value = value || '';
  s.addEventListener('change', () => onChange(s.value, s));
  return s;
}
function field(item, key, props = {}) {
  const tag = props.multiline ? 'textarea' : 'input';
  const n = el(tag, { value: item[key] || '', ariaLabel: props.label || key, placeholder: props.placeholder || '', className: props.className || '' });
  if (props.type) n.type = props.type;
  if (props.multiline) n.rows = Math.min(4, Math.max(1, Math.ceil((item[key] || '').length / 80)));
  n.addEventListener('change', () => update(item, key, n.value));
  return n;
}
function update(item, key, value) {
  item[key] = value;
  if (item.sample) { log.forEach(i => delete i.sample); $('sample-note').hidden = true; }
  saveLog();
}

const QUOTE_LABEL = { found: 'In notes', close: 'Close match', missing: 'Not found in notes' };

function row(item) {
  const tr = el('tr', { className: freshIds.has(item.id) ? 'new' : '' });
  const typeSel = select(TYPES, item.type, 'type-sel ' + item.type, (v, s) => {
    s.className = 'type-sel ' + v;
    const others = log.filter(i => i !== item);
    item.id = assignIds([{ ...item, type: v }], others)[0].id;
    update(item, 'type', v);
    render();
  }, 'Type');
  const text = el('td', { className: 'c-text' },
    field(item, 'title', { className: 'title', label: 'Title' }),
    field(item, 'detail', { multiline: true, label: 'Detail', placeholder: 'Detail' }));
  if (item.source) text.append(el('p', { className: 'meta', textContent: item.source }));
  if (item.quote) {
    const q = el('p', { className: 'quote' });
    if (item.check) q.append(el('span', { className: 'tag ' + item.check, textContent: QUOTE_LABEL[item.check] }));
    q.append('"' + item.quote + '"');
    text.append(q);
  }
  const sev = select(['', ...SEVERITIES], item.severity, 'sev-' + item.severity, (v, s) => { s.className = 'sev-' + v; update(item, 'severity', v); }, 'Severity');
  const del = el('button', { className: 'del', title: 'Remove', ariaLabel: `Remove ${item.id}`, textContent: '\u00d7' });
  del.addEventListener('click', () => { log = log.filter(i => i !== item); saveLog(); render(); });
  tr.append(
    el('td', { className: 'c-id', textContent: item.id }),
    el('td', { className: 'c-type' }, typeSel),
    text,
    el('td', { className: 'c-owner' }, field(item, 'owner', { label: 'Owner', placeholder: 'Unassigned' })),
    el('td', { className: 'c-due' }, field(item, 'due', { label: 'Due', placeholder: 'YYYY-MM-DD' })),
    el('td', { className: 'c-sev' }, sev),
    el('td', { className: 'c-status' }, select(STATUSES, item.status || 'Open', '', v => update(item, 'status', v), 'Status')),
    el('td', {}, del)
  );
  return tr;
}

function visible() {
  const q = $('search').value.trim().toLowerCase();
  return log.filter(i => (!filter || i.type === filter) &&
    (!q || [i.id, i.title, i.detail, i.owner, i.source].join(' ').toLowerCase().includes(q)));
}

function render() {
  const order = Object.fromEntries(TYPES.map((t, i) => [t, i]));
  const rows = visible().sort((a, b) => order[a.type] - order[b.type] || a.id.localeCompare(b.id, undefined, { numeric: true }));
  $('rows').replaceChildren(...rows.map(row));
  $('empty').hidden = log.length > 0;
  $('n-all').textContent = log.length;
  for (const t of TYPES) $('n-' + t).textContent = log.filter(i => i.type === t).length;
  document.querySelectorAll('.chip').forEach(c => c.classList.toggle('on', c.dataset.type === filter));
  const sample = log.some(i => i.sample);
  $('sample-note').hidden = !sample;
  $('clear').textContent = sample ? 'Clear sample' : 'Clear log';
  for (const id of ['xlsx', 'csv', 'md', 'clear']) $(id).disabled = !log.length;
}

// ---------- export ----------
function download(data, name, type) {
  const url = URL.createObjectURL(new Blob([data], { type }));
  const a = el('a', { href: url, download: name });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
const fileBase = () => {
  const p = ($('project').value.trim() || 'raid-log').replace(/[^\w\- ]+/g, '').trim().replace(/\s+/g, '-');
  return `${p}-${new Date().toISOString().slice(0, 10)}`;
};
const exportRows = () => visible().map(({ sample, check, ...rest }) => rest);

// ---------- wire up ----------
function init() {
  $('preset').value = settings.preset;
  if (!$('preset').value) { settings.preset = 'auto'; $('preset').value = 'auto'; }
  $('base-url').value = settings.url;
  $('meeting-date').value = new Date().toLocaleDateString('en-CA');

  $('preset').addEventListener('change', e => {
    settings.preset = e.target.value;
    if (PRESETS[settings.preset]) $('base-url').value = PRESETS[settings.preset].url;
    saveSettings();
    check();
  });
  $('base-url').addEventListener('change', e => { settings.preset = 'custom'; $('preset').value = 'custom'; settings.url = e.target.value.trim(); saveSettings(); check(); });
  $('connect').addEventListener('click', check);
  $('model').addEventListener('change', e => {
    settings.model = e.target.value; saveSettings();
    if (connected) setConnected(true, `${appName}: ${settings.model}`);
  });
  $('extract').addEventListener('click', runExtract);
  $('stop').addEventListener('click', () => running?.abort());
  $('sample').addEventListener('click', loadSample);
  $('search').addEventListener('input', render);
  document.querySelectorAll('.chip').forEach(c => c.addEventListener('click', () => { filter = c.dataset.type; render(); }));
  $('add').addEventListener('click', () => {
    if (log.some(i => i.sample)) log = [];
    const type = filter || 'Action';
    const [item] = assignIds([{ type, title: '', detail: '', owner: '', due: '', severity: '', status: 'Open', source: $('source').value.trim(), quote: '' }], log);
    log.push(item); freshIds = new Set([item.id]); saveLog(); render();
    document.querySelector('tr.new .title')?.focus();
  });
  $('clear').addEventListener('click', () => {
    if (log.some(i => i.sample)) { log = store.get('raid-log-backup-v1', []); saveLog(); render(); return; }
    if (!confirm(`Delete all ${log.length} items from this log? This can't be undone.`)) return;
    log = []; saveLog(); render();
  });
  $('xlsx').addEventListener('click', () => download(toXLSX(exportRows()), fileBase() + '.xlsx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'));
  $('csv').addEventListener('click', () => download(toCSV(exportRows()), fileBase() + '.csv', 'text/csv;charset=utf-8'));
  $('md').addEventListener('click', async () => {
    const md = toMarkdown(exportRows(), $('project').value.trim() ? `RAID log: ${$('project').value.trim()}` : 'RAID log');
    try { await navigator.clipboard.writeText(md); setMsg($('run-msg'), 'Copied. Paste it into Confluence, Notion, GitHub or Jira.', 'ok'); }
    catch { download(md, fileBase() + '.md', 'text/markdown'); }
  });

  render();
  check();
  // Keep checking quietly until connected, so flipping a setting in LM Studio is all it takes.
  setInterval(() => { if (!connected && document.visibilityState === 'visible') check(); }, 4000);
}

init();
