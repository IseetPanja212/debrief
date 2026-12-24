// The same answers the Windows app gets from Python, worked out in the browser. Mirrors python/raid_batch.py, desktop/core.py and desktop/follow.py.
// tests/engine.test.js holds the two together.
import { buildMessages, chunkNotes, parseModelJson, normalizeItem, checkQuote, similarity, dedupe, assignIds, SCHEMA } from '../js/raid.js';
import { toXLSX } from './xlsx.js';
import { wordText } from './office.js';
export { assignIds };

const DAY = 864e5, MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' '), MON = MONTHS.map((m) => m.toLowerCase());
const DAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'], DAYRE = `\\b(next |this |coming )?(${DAYS.join('|')})\\b`;
const LANE = { Risk: 'r', Assumption: 'a', Issue: 'i', Decision: 'd', Action: 'c' }, TYPES = ['Risk', 'Assumption', 'Issue', 'Decision', 'Action'], ORDER = ['Action', 'Risk', 'Issue', 'Decision', 'Assumption'];
const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
let pinned = null; export const pinToday = (s) => { pinned = s; };
export const today = () => { if (pinned) return pinned; const d = new Date(); return new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); };
const make = (y, m, d) => { const t = new Date(Date.UTC(y, m - 1, d)); return t.getUTCMonth() === m - 1 && t.getUTCDate() === d ? t : null; };
const day = (s) => { const m = /^(\d{4})-(\d\d)-(\d\d)/.exec(String(s ?? '')), t = m && make(+m[1], +m[2], +m[3]); return t ? t.toISOString().slice(0, 10) : null; };
const iso = (t) => new Date(t).toISOString().slice(0, 10);
const nice = (s) => { const d = day(s); return d ? `${+d.slice(8)} ${MONTHS[+d.slice(5, 7) - 1]}` : s || ''; };

// ---------- due dates. Small models are poor at date sums, so weekdays are worked out here
const onOrAfter = (y, mo, d, base) => { for (const year of [...(y ? [y] : []), base.getUTCFullYear(), base.getUTCFullYear() + 1]) { const got = make(year, mo, d); if (!got) return ''; if (got >= base - 60 * DAY) return iso(got); } return ''; };
function weekday(m, base) { const want = DAYS.indexOf(m[2].toLowerCase()), at = (base.getUTCDay() + 6) % 7; return iso(+base + DAY * ((m[1] || '').trim().toLowerCase() === 'next' ? 7 - at + want : (want - at + 7) % 7 || 7)); }
export function resolveDue(raw, meeting, quote = '') {
  const base = new Date(`${day(meeting) || today()}T00:00:00Z`), one = new RegExp(DAYRE, 'i'); raw = (raw || '').trim(); quote ||= '';
  const said = new Set([...quote.matchAll(new RegExp(DAYRE, 'gi'))].map((m) => m[2].toLowerCase())); let m;
  if (raw && said.size === 1 && !/\d/.test(quote.replace(/\b\d+[,.]?\d*%?\s*(?=[a-z]{4,})/g, ''))) return weekday(one.exec(quote), base);
  if ((m = /\b(\d{4})-(\d{1,2})-(\d{1,2})\b/.exec(raw))) return onOrAfter(+m[1], +m[2], +m[3], base);
  const low = raw.toLowerCase(), plus = (n) => iso(+base + n * DAY);
  if (low.includes('today') || low.includes('end of day') || low === 'eod') return plus(0);
  if (low.includes('tomorrow')) return plus(1);
  if (/end of (the |this )?week|\beow\b/.test(low)) return plus(Math.max(0, 4 - ((base.getUTCDay() + 6) % 7)));
  if (/end of (the |this )?month|\beom\b/.test(low)) return iso(Date.UTC(base.getUTCFullYear(), base.getUTCMonth() + 1, 0));
  if ((m = /\bin (\d+|a|one|two|three|four) (day|week)s?\b/.exec(low))) return plus(({ a: 1, one: 1, two: 2, three: 3, four: 4 }[m[1]] || +m[1]) * (m[2] === 'week' ? 7 : 1));
  const mon = `(${MON.join('|')})[a-z]*`;
  if ((m = new RegExp(`\\b(\\d{1,2})(?:st|nd|rd|th)?(?: of)? ${mon}\\.?,?(?: (\\d{4}))?`).exec(low))) return onOrAfter(+m[3] || 0, MON.indexOf(m[2]) + 1, +m[1], base);
  if ((m = new RegExp(`\\b${mon}\\.? (\\d{1,2})(?:st|nd|rd|th)?,?(?: (\\d{4}))?`).exec(low))) return onOrAfter(+m[3] || 0, MON.indexOf(m[1]) + 1, +m[2], base);
  if ((m = /\b(\d{1,2})\/(\d{1,2})(?:\/(\d{2,4}))?\b/.exec(low))) { const a = +m[1], b = +m[2], y = +m[3] || 0; return onOrAfter(y && y < 100 ? y + 2000 : y, ...(a <= 12 ? [a, b] : [b, a]), base); }
  m = one.exec(low); return m ? weekday(m, base) : '';
}

// ---------- the model's replies
function readReply(raw) {
  try { return parseModelJson(raw); } catch (e) { // cut off part way: keep the items that did arrive whole
    const s = String(raw || '').replace(/<think>[\s\S]*?<\/think>/gi, ''), whole = [];
    for (let at = s.indexOf('['); at >= 0 && (at = s.indexOf('{', at + 1)) >= 0;) { let end = at, got = null; while (!got && (end = s.indexOf('}', end + 1)) >= 0) { try { got = JSON.parse(s.slice(at, end + 1)); } catch { /* a brace inside the item */ } } if (got) { whole.push(got); at = end; } }
    if (!whole.length) throw e; return whole;
  }
}
export async function extract(notes, ask, meeting, source, project, existing) {
  const raw = []; for (const part of chunkNotes(notes)) raw.push(...readReply(await ask(buildMessages(part, { meetingDate: meeting, project }), SCHEMA)));
  const items = dedupe(raw.map(normalizeItem).filter(Boolean)).map((it) => ({ ...it, status: 'Open', source, check: checkQuote(it.quote, notes) }));
  for (const it of items) {
    let said = it.due; const m = !said && it.type === 'Action' && new RegExp(`\\b(?:by|before|on|due) ((?:next |this )?(?:${DAYS.join('|')}))\\b`, 'i').exec(it.quote);
    if (m) said = m[1]; // the model skipped a date that its own quote gives
    it.due = resolveDue(said, meeting, it.quote); if (said && !it.due) it.detail = `${it.detail} Due in the notes: ${said}.`.trim();
  }
  return assignIds(items, existing);
}
const UPDATE_PROMPT = `You check whether meeting notes say anything about items already in a project's RAID log.

You get a list of open items, each with an ID, then the notes from a later meeting.
Report an item only if the notes clearly say something about that same item.

- change: "done" if the notes say it was finished, resolved or no longer applies. "changed" if it is still open but has a new due date or owner.
- due: the new date as YYYY-MM-DD or the words used, only if the notes change it. Otherwise "".
- owner: the new owner, only if the notes change it. Otherwise "".
- quote: copy the words from the notes that show it, word for word.

If the notes say nothing about an item, leave it out. An empty list is a good answer.
Reply with JSON only, shaped like {"updates":[{"id":"AC-001","change":"done","due":"","owner":"","quote":""}]}.`;
const text = { type: 'string' }, UPDATE_SCHEMA = { type: 'object', properties: { updates: { type: 'array', items: { type: 'object', properties: { id: text, change: { type: 'string', enum: ['done', 'changed'] }, due: text, owner: text, quote: text }, required: ['id', 'change', 'due', 'owner', 'quote'] } } }, required: ['updates'] };
const norm = (s) => String(s || '').toLowerCase().replace(/[\u2018\u2019]/g, "'").replace(/[^a-z0-9' ]+/g, ' ').replace(/\s+/g, ' ').trim();
export async function findUpdates(notes, ask, meeting, open) { // anything the notes don't back up word for word is dropped
  if (!open.length) return [];
  const known = new Map(open.map((i) => [i.id, i])), out = new Map(), listing = open.map((i) => `${i.id} | ${i.type} | ${i.title} | owner: ${i.owner || 'nobody'} | due: ${i.due || 'none'}`).join('\n');
  for (const part of chunkNotes(notes)) for (const u of readReply(await ask([{ role: 'system', content: UPDATE_PROMPT }, { role: 'user', content: `Open items:\n${listing}\n\nMeeting date: ${meeting}\nMeeting notes:\n"""\n${part}\n"""` }], UPDATE_SCHEMA))) {
    if (!u || typeof u !== 'object') continue;
    const id = String(u.id ?? '').trim().toUpperCase(), change = String(u.change ?? '').trim().toLowerCase(), quote = String(u.quote || '').trim(), it = known.get(id);
    if (!it || !['done', 'changed'].includes(change) || checkQuote(quote, notes) !== 'found') continue;
    let due = resolveDue(String(u.due || ''), meeting, u.due ? quote : ''), owner = String(u.owner || '').trim();
    if (due === it.due) due = ''; if (/^(n\/?a|none|unknown|unassigned|tbd|null|-)$/i.test(owner) || owner === it.owner || (owner && !norm(notes).includes(norm(owner)))) owner = '';
    if (change === 'changed' && !due && !owner) continue;
    if (!out.has(id) || change === 'done') out.set(id, { id, change, due: change === 'changed' ? due : '', owner: change === 'changed' ? owner : '', quote });
  }
  return [...out.values()];
}
const same = (a, b) => (a.type !== b.type ? 0 : Math.max(similarity(a.title, b.title), similarity(`${a.title} ${a.detail || ''}`, `${b.title} ${b.detail || ''}`)));
export async function build(notes, name, date, project, model, complete, progress = () => {}) {
  const existing = project.meetings.flatMap((m) => m.items), open = existing.filter((i) => isOpen(i) && i.type !== 'Decision'), total = chunkNotes(notes).length * (open.length ? 2 : 1); let n = 0; const t0 = Date.now();
  const ask = async (messages, schema) => { progress(n, total); const r = await complete(messages, schema); n++; return r; };
  const items = await extract(notes, ask, date, name, project.name, [...existing, ...(project.used_ids || []).map((id) => ({ id }))]);
  let updates = []; try { updates = await findUpdates(notes, ask, date, open); } catch { /* the new log still stands if only this second pass fails */ }
  for (const it of items) { let twin = null, best = -1; for (const o of open) { const s = same(o, it); if (s > best) { best = s; twin = o; } } if (twin && best >= 0.5) it.same_as = twin.id; }
  return decorate({ id: crypto.randomUUID().slice(0, 8), name, date, notes, items, updates, model, seconds: Math.round((Date.now() - t0) / 1000) });
}

// ---------- highlights: where each quote sits in the notes
export function findSpan(quote, notes) {
  const words = (quote || '').match(/[A-Za-z0-9']+/g) || []; if (words.length < 2) return null;
  const look = (ws) => { const m = new RegExp(`(?<![\\p{L}\\p{N}_])${ws.map(escapeRe).join("[^A-Za-z0-9']+")}(?![\\p{L}\\p{N}_])`, 'iu').exec(notes); return m && [m.index, m.index + m[0].length]; };
  const all = look(words); if (all) return all;
  for (let n = words.length - 1; n > 3; n--) for (let i = 0; i <= words.length - n; i++) { const m = look(words.slice(i, i + n)); if (m) return m; }
  return null;
}
export function decorate(m) {
  const taken = [], at = new Map(m.items.map((it) => [it, findSpan(it.quote, m.notes)]));
  for (const it of [...m.items].sort((a, b) => (at.get(a) || [1e9])[0] - (at.get(b) || [1e9])[0])) {
    it.lane = LANE[it.type] || 'c'; it.check = checkQuote(it.quote, m.notes); let s = it.check === 'missing' ? null : at.get(it);
    if (s && taken.some(([a, b]) => s[0] < b && a < s[1])) s = null; if (s) taken.push(s); it.span = s;
  }
  return m;
}

// ---------- after the log: risk scores, changes, agenda, status and emails
export const isOpen = (it) => !['Done', 'Closed'].includes(it.status || 'Open');
const allItems = (p) => p.meetings.flatMap((m) => m.items.map((it) => ({ ...it, _meeting: m.name, _date: m.date })));
export function score(it) { const whole = (v) => (/^\s*[+-]?\d+\s*$/.test(String(v ?? '')) ? +v : 0), l = whole(it.likelihood), i = whole(it.impact), [dl, di] = { High: [4, 4], Medium: [3, 3], Low: [2, 2] }[it.severity] || [3, 3]; return [l >= 1 && l <= 5 ? l : dl, i >= 1 && i <= 5 ? i : di]; }
export const rating = (it) => { const [l, i] = score(it); return l * i >= 15 ? 'High' : l * i >= 8 ? 'Medium' : 'Low'; };
export const heat = (p) => allItems(p).filter((it) => it.type === 'Risk' && isOpen(it)).map((it) => { const [likelihood, impact] = score(it); return { id: it.id, title: it.title, likelihood, impact, rating: rating(it), set: !!(it.likelihood && it.impact) }; });
export function changes(p, m) {
  const when = day(m.date) || today(), others = p.meetings.filter((x) => x !== m), earlier = others.filter((x) => (day(x.date) || when) <= when).flatMap((x) => x.items);
  const since = others.map((x) => day(x.date)).filter((d) => d && d <= when).sort().pop() || null, now = when > today() ? when : today();
  const view = (it) => Object.fromEntries(['id', 'type', 'title', 'owner', 'due', 'status'].map((k) => [k, it[k] ?? '']));
  return { new: m.items.map(view), closed: earlier.filter((it) => { const on = day(it.closed_on); return !isOpen(it) && (!on || !since || on >= since); }).map(view), open: earlier.filter(isOpen).map(view),
    overdue: p.meetings.flatMap((x) => x.items).filter((it) => it.type === 'Action' && isOpen(it) && (day(it.due) || now) < now).map(view), first: !earlier.length };
}
export function agenda(p, m) {
  const c = changes(p, m), open = [...new Map(allItems(p).map((i) => [i.id, i])).values()].filter(isOpen), lines = [`Agenda: ${p.name.replace(' (sample)', '')}`, ''], od = new Set(c.overdue.map((i) => i.id)); let n = 1;
  const block = (title, rows) => { if (rows.length) lines.push(`${n++}. ${title}`, ...rows.map((r) => `   - ${r}`)); }, of = (t) => open.filter((i) => i.type === t), big = (i) => { const [a, b] = score(i); return a * b; };
  block('Overdue actions', c.overdue.map((i) => `${i.id} ${i.title} (${i.owner || 'no owner'}, was due ${nice(i.due)})`));
  block('Top risks', of('Risk').sort((a, b) => big(b) - big(a)).slice(0, 5).map((i) => `${i.id} ${i.title} (${rating(i).toLowerCase()})`));
  block('Open issues', of('Issue').map((i) => `${i.id} ${i.title}${i.owner ? ` (${i.owner})` : ''}`));
  block('Assumptions to confirm', of('Assumption').map((i) => `${i.id} ${i.title}`));
  block('Actions in progress', of('Action').filter((i) => !od.has(i.id)).map((i) => `${i.id} ${i.title} (${i.owner || 'no owner'}${i.due ? `, due ${nice(i.due)}` : ''})`));
  return [...lines, `${n}. Anything else`].join('\n');
}
export function status(p, m) {
  const c = changes(p, m), open = allItems(p).filter(isOpen), high = open.filter((i) => i.type === 'Risk' && rating(i) === 'High'), decided = m.items.filter((i) => i.type === 'Decision');
  return [`Status after ${m.name}, ${nice(m.date)}.`, `${plural(c.new.length, 'new item')} logged${c.first ? '.' : `, ${plural(c.closed.length, 'earlier item')} closed.`}`,
    `${plural(open.filter((i) => i.type === 'Action').length, 'action')} open${c.overdue.length ? `, ${c.overdue.length} overdue.` : ', none overdue.'}`,
    high.length ? `High risks: ${high.map((i) => `${i.id} ${i.title}`).join('; ')}.` : 'No open risk is rated high.', ...(decided.length ? [`Decided: ${decided.map((i) => i.title).join('; ')}.`] : [])].join(' ');
}
export function owners(p, m) {
  const n = new Map(); for (const it of m.items) { const o = (it.owner || '').trim(); if (o && isOpen(it) && ['Action', 'Risk', 'Issue'].includes(it.type)) n.set(o, (n.get(o) || 0) + 1); }
  return [...n].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)).map(([name, count]) => ({ name, count, email: (p.emails || {})[name] || '' }));
}
export function recap(p, m, owner) {
  const emails = p.emails || {}, items = m.items.filter((i) => isOpen(i) || i.type === 'Decision'), subject = `${p.name.replace(' (sample)', '')}: follow-ups from ${m.name}, ${nice(m.date)}`;
  const line = (i) => { const extra = [!owner && i.owner ? i.owner : '', i.due ? `due ${nice(i.due)}` : ''].filter(Boolean).join(', '); return `- ${i.id} ${i.title}${extra ? ` (${extra})` : ''}`; };
  if (owner) {
    const mine = items.filter((i) => (i.owner || '').trim() === owner && i.type !== 'Decision'), body = [`Hi ${owner.split(/\s+/)[0]},`, '', `Following up from ${m.name} on ${nice(m.date)}. Here's what's with you:`, ''];
    for (const t of ORDER) { const rows = mine.filter((i) => i.type === t); if (rows.length) body.push(`${{ Action: 'Actions', Risk: 'Risks to keep an eye on', Issue: 'Issues to sort out' }[t] || t + 's'}:`, ...rows.map(line), ''); }
    return { to: emails[owner] || '', subject, body: [...body, "Let me know if any of these dates don't work.", ''].join('\n') };
  }
  const body = ['Hi all,', '', `Here's the recap from ${m.name} on ${nice(m.date)}.`, ''];
  for (const [t, h] of [['Decision', 'Decided'], ['Action', 'Actions'], ['Risk', 'Risks'], ['Issue', 'Issues'], ['Assumption', "Assumptions we're working on"]]) { const rows = items.filter((i) => i.type === t); if (rows.length) body.push(`${h}:`, ...rows.map((i) => (t === 'Decision' ? `- ${i.title}` : line(i))), ''); }
  return { to: owners(p, m).map((o) => o.email).filter(Boolean).join(';'), subject, body: [...body, 'Reply if anything here is wrong or missing.', ''].join('\n') };
}
export const mailto = (to, subject, body) => `mailto:${encodeURIComponent(to).replace(/%40/g, '@').replace(/%3B/g, ';').replace(/%2C/g, ',')}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;

// ---------- files for other tools
const rowsOf = (p) => allItems(p).sort((a, b) => ORDER.indexOf(a.type) - ORDER.indexOf(b.type) || (a.id < b.id ? -1 : 1)), safeName = (s) => s.replace(/[<>:"/\\|?*]+/g, ' ').trim() || 'Project';
const desc = (i) => { const [l, im] = score(i); return [i.detail || '', i.quote ? `From the notes of ${i._meeting} (${nice(i._date)}): "${i.quote}"` : '', i.type === 'Risk' ? `Likelihood ${l} of 5, impact ${im} of 5 (${rating(i).toLowerCase()}).` : ''].filter(Boolean).join('\n\n'); };
// a leading apostrophe stops Excel running text such as "=HYPERLINK(...)" as a formula
const csv = (rows) => '\ufeff' + rows.map((r) => r.map((v) => { let s = String(v ?? ''); if (/^(?:[=+@]|-(?=[\w(=]))/.test(s)) s = `'${s}`; return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; }).join(',')).join('\r\n') + '\r\n';
const cellDate = (s) => { const d = day(s); return d ? new Date(`${d}T00:00:00Z`) : ''; };
const fold = (line) => { const enc = new TextEncoder(); let out = '', used = 0, most = 75; for (const ch of line) { const b = enc.encode(ch).length; if (used + b > most) { out += '\r\n '; used = 0; most = 74; } out += ch; used += b; } return out + '\r\n'; };
export const EXPORTS = {
  jira: (p) => [`${safeName(p.name)} for Jira.csv`, 'text/csv', csv([['Summary', 'Issue Type', 'Description', 'Assignee', 'Due Date', 'Priority', 'Labels', 'Status'],
    ...rowsOf(p).map((i) => { const pri = i.type === 'Risk' ? rating(i) : i.severity || ''; return [`${i.id} ${i.title}`, 'Task', desc(i), i.owner, i.due, ['High', 'Medium', 'Low'].includes(pri) ? pri : '', `raid-${i.type.toLowerCase()}`, isOpen(i) ? 'To Do' : 'Done']; })])],
  asana: (p) => [`${safeName(p.name)} for Asana.csv`, 'text/csv', csv([['Name', 'Description', 'Section', 'Assignee', 'Collaborators', 'Start Date', 'Due Date'],
    ...rowsOf(p).map((i) => { const d = day(i.due); return [`${i.id} ${i.title}`, desc(i), `${i.type}s`, (p.emails || {})[i.owner] || '', '', '', d ? `${d.slice(5, 7)}/${d.slice(8)}/${d.slice(0, 4)}` : '']; })])],
  smartsheet: (p) => [`${safeName(p.name)} for Smartsheet.xlsx`, '', toXLSX([{ name: 'RAID log', filter: false, widths: [9, 11, 40, 50, 14, 12, 10, 11, 9, 9, 12, 26], rows: [['ID', 'Type', 'Title', 'Detail', 'Owner', 'Due', 'Severity', 'Likelihood', 'Impact', 'Rating', 'Status', 'Raised in'],
    ...rowsOf(p).map((i) => { const risk = i.type === 'Risk', [l, im] = risk ? score(i) : ['', '']; return [i.id, i.type, i.title, i.detail || '', i.owner || '', cellDate(i.due), i.severity || '', l, im, risk ? rating(i) : '', i.status || 'Open', `${i._meeting}, ${nice(i._date)}`]; })] }])],
  planner: (p) => { const rows = rowsOf(p).filter((i) => isOpen(i) && i.type !== 'Decision').map((i) => [`${i.id} ${i.title}`, `${i.type}s`, (p.emails || {})[i.owner] ?? i.owner ?? '', cellDate(i.due), (i.type === 'Risk' ? rating(i) : i.severity) === 'High' ? 'High' : 'Medium', desc(i)]);
    return [`${safeName(p.name)} for Planner.xlsx`, '', toXLSX([{ name: 'Tasks', filter: false, table: rows.length ? 'Tasks' : '', widths: [44, 13, 26, 12, 10, 60], rows: [['Title', 'Bucket', 'Assigned to', 'Due date', 'Priority', 'Notes'], ...rows] }])]; },
  calendar: (p) => { // all-day reminders for every open item that has a due date
    const esc = (s) => String(s).replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\n/g, '\\n'), flat = (d) => d.replaceAll('-', ''), stamp = new Date().toISOString().replace(/[-:]|\.\d+/g, ''), out = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Debrief//RAID log//EN', 'CALSCALE:GREGORIAN'];
    for (const i of rowsOf(p)) { const d = day(i.due); if (d && isOpen(i)) out.push('BEGIN:VEVENT', `UID:${i.id}-${p.name.replace(/[^A-Za-z0-9]/g, '').slice(0, 30)}@debrief`, `DTSTAMP:${stamp}`, `DTSTART;VALUE=DATE:${flat(d)}`, `DTEND;VALUE=DATE:${flat(iso(Date.parse(d) + DAY))}`,
      `SUMMARY:${esc(`${i.id} ${i.title}${i.owner ? ` (${i.owner})` : ''}`)}`, `DESCRIPTION:${esc(desc(i))}`, 'TRANSP:TRANSPARENT', 'END:VEVENT'); }
    return [`${safeName(p.name)} due dates.ics`, 'text/calendar', [...out, 'END:VCALENDAR'].map(fold).join('')]; },
};
export function excel(p) {
  const cols = [['id', 'ID', 9], ['type', 'Type', 12], ['title', 'Title', 40], ['detail', 'Detail', 60], ['owner', 'Owner', 18], ['due', 'Due', 12], ['severity', 'Severity', 10], ['status', 'Status', 12], ['source', 'Source', 22], ['quote', 'From the notes', 50], ['check', 'Quote check', 14]];
  const items = p.meetings.flatMap((m) => m.items).sort((a, b) => TYPES.indexOf(a.type) - TYPES.indexOf(b.type) || (a.id < b.id ? -1 : 1)), of = (t) => items.filter((i) => i.type === t);
  return [`${safeName(p.name)} RAID log.xlsx`, toXLSX([{ name: 'RAID Log', widths: cols.map((c) => c[2]), rows: [cols.map((c) => c[1]), ...items.map((i) => cols.map((c) => i[c[0]] ?? ''))] },
    { name: 'Summary', widths: [14, 8, 14, 10], rows: [['Type', 'Total', 'High severity', 'No owner'], ...TYPES.map((t) => [t, of(t).length, of(t).filter((i) => i.severity === 'High').length, of(t).filter((i) => !i.owner).length])] },
    { name: 'Meetings', widths: [36, 14, 8, 9, 50], rows: [['File', 'Meeting date', 'Items', 'Seconds', 'Notes'], ...p.meetings.map((m) => [m.name, m.date, m.items.length, m.seconds || 0, m.model || ''])] }])];
}

// ---------- reading notes and transcripts
export function transcript(t) { // Teams and Zoom files as "Name: what they said", without the timestamps
  const lines = []; let last = null;
  for (const block of t.replace(/^\ufeff/, '').split(/\r?\n\s*\r?\n/)) {
    const rows = block.split(/\r?\n/).filter((r) => r.trim()), at = rows.findIndex((r) => r.includes('-->')); if (at < 0) continue;
    let said = rows.slice(at + 1).join(' '), m = /^\s*<v(?:\.[^ >]*)? ([^>]+)>/.exec(said), who = m ? m[1].trim() : null;
    said = said.replace(/<[^>]+>/g, '').trim(); if (!who && (m = /^([A-Z][\p{L}\p{N}_ .'-]{1,40}): (.+)/u.exec(said))) [, who, said] = m;
    if (!said) continue; if (lines.length && who === last) lines[lines.length - 1] += ` ${said}`; else lines.push(who ? `${who}: ${said}` : said); last = who;
  }
  return lines.join('\n');
}
export async function readFile(name, b) {
  const dot = /\.[^.]+$/.exec(name), ext = dot ? dot[0].toLowerCase() : '', stem = dot ? name.slice(0, -ext.length) : name; let t;
  if (ext === '.docx') { try { t = await wordText(b); } catch (e) { throw e.big ? e : new Error(`${name} looks damaged or password-protected, so Debrief can't read it.`); } }
  else if (['.txt', '.md', '.vtt', '.srt', ''].includes(ext)) {
    if ((b[0] === 0xff && b[1] === 0xfe) || (b[0] === 0xfe && b[1] === 0xff)) t = new TextDecoder(b[0] === 0xff ? 'utf-16le' : 'utf-16be').decode(b);
    else try { t = new TextDecoder('utf-8', { fatal: true }).decode(b); } catch { t = new TextDecoder('windows-1252').decode(b); }
    if (ext === '.vtt' || ext === '.srt') t = transcript(t);
  } else throw new Error(`Debrief reads text, Markdown, Word (.docx) and transcript (.vtt, .srt) files, not ${ext} files.`);
  const when = /(20\d{2})[-_.]?(\d{2})[-_.]?(\d{2})/, m = when.exec(stem);
  return { notes: t.trim(), name: stem.replace(new RegExp(when, 'g'), ' ').replace(/[-_ ]+/g, ' ').trim().slice(0, 60), date: m && m[2] <= '12' && m[3] <= '31' ? `${m[1]}-${m[2]}-${m[3]}` : '' };
}
export function sample(sm, ear) { // the sample project: a kick-off meeting, then the weekly sync
  const first = assignIds(ear.items.map((it) => ({ ...it, source: 'Kick-off notes' })), []), items = assignIds(sm.items.map((it) => ({ ...it, status: 'Open', source: sm.source })), first);
  return { name: `${sm.project} (sample)`, emails: { Priya: 'priya@example.org', Marcus: 'marcus@example.org' }, meetings: [decorate({ id: 'sample0', name: ear.name, date: ear.date, notes: ear.notes, items: first, model: 'sample', seconds: 0 }),
    decorate({ id: 'sample', name: 'Weekly sync', date: sm.meetingDate, notes: sm.notes, items, model: 'sample', seconds: 0, updates: sm.updates && sm.updates.length ? sm.updates : ear.updates_later })] };
}
