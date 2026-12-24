// The online version must give the same answers as the Windows app. They come from: python3 tests/make_answers.py
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as E from '../web/engine.js';
const json = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url))), w = json('./fixtures/app-answers.json'), p = w.edited, m = p.meetings.at(-1);
E.pinToday('2026-12-22');
test('the sample project', () => assert.deepEqual(E.sample(json('../desktop/sample.json'), json('../desktop/ui/sample-earlier.json')), w.sample));
test('changes, agenda, status, owners, risks', () => { assert.deepEqual(p.meetings.map((x) => E.changes(p, x)), w.changes); assert.equal(E.agenda(p, m), w.agenda); assert.equal(E.status(p, m), w.status); assert.deepEqual(E.owners(p, m), w.owners); assert.deepEqual(E.heat(p), w.heat); });
test('emails', () => { assert.deepEqual([...w.owners.map((o) => E.recap(p, m, o.name)), E.recap(p, m)], w.recap); assert.equal(decodeURIComponent(E.mailto('a@b.org;c@d.org', 'Hi & bye', 'Line 1\nLine (2)')), decodeURIComponent(w.mail)); });
for (const k of ['jira', 'asana', 'calendar']) test(`the ${k} file`, () => { const [name, , body] = E.EXPORTS[k](p), z = (s) => s.replace(/DTSTAMP:\w+/g, ''); assert.equal(name, w.files[k][0]); assert.equal(z(body), z(w.files[k][1])); });
test('due dates in words', () => { for (const [r, d, q, want] of w.dues) assert.equal(E.resolveDue(r, d, q), want, `${r} | ${d} | ${q}`); });
test('finds quotes in the notes', () => { for (const [q, want] of w.spans) assert.deepEqual(E.findSpan(q, m.notes), want, q); });
test('reads model replies', async () => { assert.deepEqual(await E.extract(w.notes, async () => w.reply, '2026-12-14', 'Sync', 'P', w.open), w.extract); assert.deepEqual(await E.extract(w.notes, async () => w.cut, '2026-12-14', 'Sync', 'P', []), w.extract_cut); assert.deepEqual(await E.findUpdates(w.notes, async () => w.ups, '2026-12-14', w.open), w.updates); });
test('transcripts', async () => { assert.equal(E.transcript(w.vtt), w.said); assert.deepEqual(await E.readFile('2026-12-18 weekly_sync notes.vtt', new TextEncoder().encode(w.vtt)), w.file); });
