// RAID extraction logic. No DOM here, so it runs in the browser and in Node tests.

export const TYPES = ['Risk', 'Assumption', 'Issue', 'Decision', 'Action'];
export const PREFIX = { Risk: 'R', Assumption: 'A', Issue: 'I', Decision: 'D', Action: 'AC' };
export const SEVERITIES = ['High', 'Medium', 'Low'];
export const STATUSES = ['Open', 'In progress', 'Closed'];

export const SCHEMA = {
  type: 'object',
  properties: {
    items: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          type: { type: 'string', enum: TYPES },
          title: { type: 'string' },
          detail: { type: 'string' },
          owner: { type: 'string' },
          due: { type: 'string' },
          severity: { type: 'string', enum: ['High', 'Medium', 'Low', ''] },
          quote: { type: 'string' }
        },
        required: ['type', 'title', 'detail', 'owner', 'due', 'severity', 'quote']
      }
    }
  },
  required: ['items']
};

export function buildMessages(notes, { meetingDate = '', project = '' } = {}) {
  const system = `You turn meeting notes into a RAID log for a project manager.

Item types:
- Risk: something that might go wrong in the future and would hurt the project.
- Assumption: something the team is treating as true without confirming it.
- Issue: a problem that is already happening.
- Decision: something the group agreed or someone with authority decided.
- Action: a task someone has to do.

Rules:
- Only use what is in the notes. Never invent owners, dates or facts.
- owner: the person's name exactly as written in the notes, or "" if nobody owns it.
- due: a date as YYYY-MM-DD if the notes give one. Work out relative dates like "next Friday" from the meeting date. Otherwise "".
- severity: High, Medium or Low for Risks and Issues, based on how the notes describe the impact. "" for other types.
- title: a short label, under 12 words.
- detail: one or two plain sentences.
- quote: copy a short phrase from the notes word for word that supports the item.
- One item per distinct point. Skip small talk and status updates with no risk, decision or task in them.

Reply with JSON only, shaped like {"items":[{"type":"Risk","title":"","detail":"","owner":"","due":"","severity":"","quote":""}]}.`;
  const header = [project && `Project: ${project}`, meetingDate && `Meeting date: ${meetingDate}`].filter(Boolean).join('\n');
  return [
    { role: 'system', content: system },
    { role: 'user', content: `${header ? header + '\n\n' : ''}Meeting notes:\n"""\n${notes}\n"""` }
  ];
}

// Split long notes on paragraph (then line) boundaries so each piece fits a small context window.
export function chunkNotes(text, maxChars = 6000) {
  const clean = String(text || '').replace(/\r\n?/g, '\n').trim();
  if (!clean) return [];
  if (clean.length <= maxChars) return [clean];
  const parts = clean.split(/\n\s*\n/).flatMap(p => (p.length > maxChars ? p.split('\n') : [p]));
  const chunks = [];
  let cur = '';
  for (let p of parts) {
    while (p.length > maxChars) { // a single huge line: hard split
      if (cur) { chunks.push(cur); cur = ''; }
      chunks.push(p.slice(0, maxChars));
      p = p.slice(maxChars);
    }
    if (cur && cur.length + p.length + 2 > maxChars) { chunks.push(cur); cur = ''; }
    cur = cur ? cur + '\n\n' + p : p;
  }
  if (cur) chunks.push(cur);
  return chunks;
}

// Pull a JSON object out of whatever the model said: reasoning blocks, code fences, chatter.
export function parseModelJson(raw) {
  let s = String(raw || '');
  s = s.replace(/<think>[\s\S]*?<\/think>/gi, '').replace(/<think>[\s\S]*$/i, '');
  const fence = s.match(/```(?:json)?\s*([\s\S]*?)```/i);
  if (fence) s = fence[1];
  const tryParse = t => { try { return JSON.parse(t); } catch { return undefined; } };
  let obj = tryParse(s.trim());
  if (obj === undefined) {
    const a = s.indexOf('{'), b = s.lastIndexOf('}');
    if (a !== -1 && b > a) obj = tryParse(s.slice(a, b + 1).replace(/,\s*([}\]])/g, '$1'));
  }
  if (obj === undefined) {
    const a = s.indexOf('['), b = s.lastIndexOf(']');
    if (a !== -1 && b > a) obj = tryParse(s.slice(a, b + 1).replace(/,\s*([}\]])/g, '$1'));
  }
  if (obj === undefined) throw new Error('The model did not return readable JSON.');
  const items = Array.isArray(obj) ? obj : Array.isArray(obj.items) ? obj.items
    : Object.values(obj).find(Array.isArray) || [];
  return items;
}

const canonType = t => {
  const v = String(t || '').trim().toLowerCase();
  if (v.startsWith('risk')) return 'Risk';
  if (v.startsWith('assum')) return 'Assumption';
  if (v.startsWith('issue') || v === 'problem') return 'Issue';
  if (v.startsWith('decis')) return 'Decision';
  if (v.startsWith('action') || v === 'task' || v === 'todo') return 'Action';
  return null;
};
const canonSeverity = s => {
  const v = String(s || '').trim().toLowerCase();
  if (v.startsWith('h') || v === 'critical') return 'High';
  if (v.startsWith('m')) return 'Medium';
  if (v.startsWith('l')) return 'Low';
  return '';
};
const str = v => (v == null ? '' : String(v)).trim();
const NO_ONE = /^(n\/?a|none|unknown|unassigned|tbd|null|-)$/i;

export function normalizeItem(raw) {
  if (!raw || typeof raw !== 'object') return null;
  const type = canonType(raw.type ?? raw.category ?? raw.kind);
  const title = str(raw.title ?? raw.summary ?? raw.name);
  if (!type || !title) return null;
  let owner = str(raw.owner ?? raw.assignee);
  if (NO_ONE.test(owner)) owner = '';
  let due = str(raw.due ?? raw.due_date ?? raw.dueDate);
  if (NO_ONE.test(due)) due = '';
  return {
    type,
    title,
    detail: str(raw.detail ?? raw.description),
    owner,
    due,
    severity: type === 'Risk' || type === 'Issue' ? canonSeverity(raw.severity ?? raw.impact) : '',
    quote: str(raw.quote ?? raw.source_quote ?? raw.evidence)
  };
}

const norm = s => String(s || '').toLowerCase().replace(/[\u2018\u2019]/g, "'").replace(/[\u201c\u201d]/g, '"')
  .replace(/[^a-z0-9' ]+/g, ' ').replace(/\s+/g, ' ').trim();

// Did the model's supporting quote really come from the notes? 'found' | 'close' | 'missing'
export function checkQuote(quote, notes) {
  const q = norm(quote), n = norm(notes);
  if (!q) return 'missing';
  if (n.includes(q)) return 'found';
  const words = q.split(' ');
  if (words.length < 3) return 'missing';
  const grams = new Set();
  for (let i = 0; i + 2 < words.length; i++) grams.add(words.slice(i, i + 3).join(' '));
  let hit = 0;
  for (const g of grams) if (n.includes(g)) hit++;
  return hit / grams.size >= 0.6 ? 'close' : 'missing';
}

const wordSet = s => new Set(norm(s).split(' ').filter(w => w.length > 2));
export function similarity(a, b) {
  const A = wordSet(a), B = wordSet(b);
  if (!A.size || !B.size) return 0;
  let inter = 0;
  for (const w of A) if (B.has(w)) inter++;
  return inter / (A.size + B.size - inter);
}

// Merge near-duplicates (same type, similar title), keeping the fuller version of each field.
export function dedupe(items, threshold = 0.6) {
  const out = [];
  for (const it of items) {
    const twin = out.find(o => o.type === it.type && similarity(o.title, it.title) >= threshold);
    if (!twin) { out.push({ ...it }); continue; }
    for (const k of ['detail', 'owner', 'due', 'severity', 'quote']) {
      if ((it[k] || '').length > (twin[k] || '').length) twin[k] = it[k];
    }
  }
  return out;
}

export function assignIds(newItems, existing = []) {
  const next = {};
  for (const t of TYPES) {
    const re = new RegExp(`^${PREFIX[t]}-(\\d+)$`);
    next[t] = existing.reduce((m, e) => { const x = re.exec(e.id || ''); return x ? Math.max(m, +x[1]) : m; }, 0);
  }
  return newItems.map(it => ({ ...it, id: `${PREFIX[it.type]}-${String(++next[it.type]).padStart(3, '0')}` }));
}

// Full pipeline: notes -> chunks -> model -> clean, checked, numbered items.
export async function extractRaid(notes, { complete, meetingDate = '', project = '', source = '', existing = [], maxChars = 6000, onProgress = () => {} }) {
  const chunks = chunkNotes(notes, maxChars);
  if (!chunks.length) throw new Error('Paste some meeting notes first.');
  const raw = [];
  for (let i = 0; i < chunks.length; i++) {
    onProgress(i + 1, chunks.length);
    const reply = await complete(buildMessages(chunks[i], { meetingDate, project }), SCHEMA);
    raw.push(...parseModelJson(reply));
  }
  const items = dedupe(raw.map(normalizeItem).filter(Boolean)).map(it => ({
    ...it,
    status: 'Open',
    source: source || meetingDate,
    check: checkQuote(it.quote, notes)
  }));
  return assignIds(items, existing);
}
