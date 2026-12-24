// Stands in for the Windows side of Debrief. Projects are kept in this browser; notes only ever go to a model on this computer.
import * as E from './engine.js';
import { listModels, diagnose, chat } from '../js/llm.js';
import { reword, download, XLSX } from './inside.js';
reword([[' in Documents\\Debrief', ' to your downloads']]);

const box = { get(k) { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } }, set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* storage off or full */ } } };
let s = box.get('debrief-web'), gone = null, looked = false;
if (!s || !Array.isArray(s.projects)) s = { projects: [], current: 0 };
const earlier = box.get('raid-log-v1'); // a log made with the older version of this page
if (!s.moved && Array.isArray(earlier) && earlier.length && !earlier.some((i) => i.sample)) s.projects.push({ name: 'My earlier log', meetings: [{ id: 'earlier', name: 'Earlier log', date: E.today(), notes: '', items: earlier, updates: [] }] });
s.moved = true;
const save = () => box.set('debrief-web', s), clone = (x) => structuredClone(x);
const project = () => s.projects[s.current], meeting = (id) => project().meetings.find((m) => m.id === id), allItems = () => project().meetings.flatMap((m) => m.items);
const state = () => { const p = project(); if (p) p.meetings.forEach(E.decorate); return clone({ theme: s.theme || 'night', system: matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark', current: s.current, projects: s.projects.map((x) => ({ name: x.name, count: x.meetings.reduce((n, m) => n + m.items.length, 0) })), project: p || null }); };
const done = () => { save(); return state(); };
const retire = (id) => { const u = (project().used_ids ||= []); if (!u.includes(id)) u.push(id); }; // a used ID never goes to a different item
const stamp = (it) => { if (E.isOpen(it)) delete it.closed_on; else it.closed_on ??= E.today(); };
const get = async (p) => { const r = await fetch(p); if (!r.ok) throw new Error('The sample could not be loaded.'); return r.json(); };
const go = (url) => { const a = Object.assign(document.createElement('a'), { href: url, target: '_blank' }); document.body.append(a); a.click(); a.remove(); };
const copy = async (t) => { try { await navigator.clipboard.writeText(t); return true; } catch { return false; } };
const SERVERS = [['LM Studio', 'http://localhost:1234/v1'], ['Ollama', 'http://localhost:11434/v1'], ['llama.cpp', 'http://localhost:8080/v1']];
const say = (name, note) => setTimeout(() => { document.getElementById('m-name').textContent = name; document.getElementById('m-note').textContent = note; });

window.pywebview = { api: {
  async get_state() { if (!s.projects.length) await this.open_sample(); return { ...state(), first: false }; },
  async toured() { return true; },
  async detect() {
    // Browsers ask before a page may talk to this computer, so nothing is looked for until someone presses the button.
    if (!looked && !s.model) { looked = true; say('No model connected', 'Needed for your own notes, not for the sample.'); return { servers: [], pick: null }; }
    const servers = await Promise.all(SERVERS.map(async ([name, url]) => { const d = await diagnose(url); return { name, url, up: d.state === 'ok' || d.state === 'nomodel', models: d.models, state: d.state }; }));
    const shut = servers.find((x) => x.state === 'cors');
    if (shut && !servers.some((x) => x.models.length)) say(`${shut.name} is blocking this page`, shut.name === 'LM Studio' ? 'In its Developer tab, turn on CORS, then look again.' : shut.name === 'Ollama' ? `Set OLLAMA_ORIGINS to ${location.origin}, restart Ollama, then look again.` : 'Allow this page in its settings, then look again.');
    return { servers, pick: s.model || null };
  },
  async set_model(url, model) { s.model = { url, model }; save(); return true; },
  async new_project(name) { s.projects.unshift({ name: name.trim().slice(0, 80) || 'Untitled project', meetings: [] }); s.current = 0; return done(); },
  async select_project(i) { s.current = Math.max(0, Math.min(i, s.projects.length - 1)); return done(); },
  async open_sample() { const p = E.sample(await get('desktop/sample.json'), await get('desktop/ui/sample-earlier.json')); s.projects = [p, ...s.projects.filter((x) => x.name !== p.name)]; s.current = 0; return done(); },
  async build(name, date, notes, url, model) {
    if (!notes.trim()) return { error: 'Paste some notes first.' };
    let m; try { m = await E.build(notes, name.trim() || 'Meeting', date, project(), model, (msgs, schema) => chat(url, model, msgs, { schema, timeoutMs: 900000 }), (i, n) => window.debrief.progress(i, n)); }
    catch (e) { return { error: e.kind === 'http' ? 'The model server answered with an error. Check the model is loaded, then try again.' : e.kind ? "Couldn't reach the model. Check LM Studio or Ollama is still running, then try again." : `The model's reply couldn't be read: ${e.message}` }; }
    project().meetings.push(m); s.model = { url, model }; return { meeting: clone(m), state: done() };
  },
  async update_item(mid, id, f) { const it = meeting(mid).items.find((x) => x.id === id); for (const k of ['owner', 'due', 'severity', 'status', 'title', 'detail', 'likelihood', 'impact']) if (k in f) it[k] = String(f[k]).slice(0, k === 'detail' ? 2000 : 500); stamp(it); save(); return true; },
  async add_item(mid, type, title) { const m = meeting(mid), [it] = E.assignIds([{ type, title: title.trim().slice(0, 200), detail: '', owner: '', due: '', severity: '', quote: '', status: 'Open', source: m.name, by_hand: true }], [...allItems(), ...(project().used_ids || []).map((id) => ({ id }))]); m.items.push(it); return { id: it.id, state: done() }; },
  async answer_update(mid, id, yes) {
    const m = meeting(mid), u = m.updates.find((x) => x.id === id); m.updates = m.updates.filter((x) => x !== u);
    if (yes) { const it = allItems().find((i) => i.id === id); if (u.change === 'done') Object.assign(it, { status: 'Done', closed_on: m.date }); else for (const k of ['due', 'owner']) if (u[k]) it[k] = u[k]; (it.history ||= []).push({ date: m.date, meeting: m.name, quote: u.quote, change: u.change }); }
    return done();
  },
  async merge_item(mid, id, merge) {
    const m = meeting(mid), it = m.items.find((x) => x.id === id), was = it.same_as; delete it.same_as;
    if (merge && was) { const old = allItems().find((i) => i.id === was); for (const k of ['due', 'owner', 'severity']) if (it[k]) old[k] = it[k]; (old.history ||= []).push({ date: m.date, meeting: m.name, quote: it.quote || '', change: 'raised again' }); m.items = m.items.filter((x) => x !== it); retire(id); }
    return done();
  },
  async read_file(name, b64) { try { const r = await E.readFile(name, Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))); return r.notes ? r : { error: `${name} has no text in it.` }; } catch (e) { return { error: e.message }; } },
  async edit_meeting(mid, name, date) { const m = meeting(mid); m.name = name.trim().slice(0, 80) || m.name; m.date = date || m.date; return done(); },
  async delete_meeting(mid) { const p = project(), i = p.meetings.findIndex((m) => m.id === mid); gone = [p.meetings, i, p.meetings.splice(i, 1)[0], s.current]; return done(); },
  async delete_project() { const i = s.current; gone = [s.projects, i, s.projects.splice(i, 1)[0], i]; s.current = 0; return done(); },
  async delete_item(mid, id) { const l = meeting(mid).items, i = l.findIndex((x) => x.id === id); gone = [l, i, l.splice(i, 1)[0], s.current]; retire(id); save(); return true; },
  async undo() { if (gone) { const [l, i, x, at] = gone; l.splice(i, 0, x); s.current = at; gone = null; } return done(); },
  async export_excel() { const [name, b] = E.excel(project()); return download(name, b, XLSX); },
  async export_to(kind) { const [name, type, body] = E.EXPORTS[kind](project()); return download(name, body, type || XLSX); },
  async open_file() { return true; },
  async follow(mid) { const p = project(), m = meeting(mid); return { changes: E.changes(p, m), agenda: E.agenda(p, m), status: E.status(p, m), owners: E.owners(p, m), heat: E.heat(p) }; },
  async recap(mid, owner) { return E.recap(project(), meeting(mid), owner); },
  async save_email(name, email) { (project().emails ||= {})[name] = email.trim().slice(0, 200); save(); return true; },
  async send_email(to, subject, body) { copy(body); let url = E.mailto(to, subject, body); const cut = url.length > 1900; if (cut) url = E.mailto(to, subject, 'The full message is on your clipboard. Paste it here.'); go(url); return { cut }; },
  async report() { go('mailto:iseetpanja.work@gmail.com?subject=Debrief%3A%20bad%20AI%20result&body=What%20the%20model%20wrote%3A%0A%0AWhich%20model%3A%0A'); return true; },
  async copy(t) { return copy(t); }, async set_theme(t) { s.theme = t; save(); return true; }, async reveal() { return true; },
} };
