import { test } from 'node:test';
import assert from 'node:assert/strict';
import { chunkNotes, parseModelJson, normalizeItem, checkQuote, dedupe, assignIds, extractRaid } from '../js/raid.js';
import { toCSV, toMarkdown, toXLSX } from '../js/export.js';
import { isLocalUrl } from '../js/llm.js';
import { SAMPLE, SAMPLE_ITEMS } from '../js/sample.js';

test('parses plain, fenced, wrapped and reasoning-model replies', () => {
  const item = { type: 'Risk', title: 'x' };
  assert.equal(parseModelJson(JSON.stringify({ items: [item] })).length, 1);
  assert.equal(parseModelJson('```json\n{"items":[{"type":"Risk","title":"x"}]}\n```').length, 1);
  assert.equal(parseModelJson('Sure! Here you go: {"items":[{"type":"Risk","title":"x"},]} Hope it helps').length, 1);
  assert.equal(parseModelJson('<think>{"items":[]} hmm</think>{"items":[{"type":"Issue","title":"y"}]}')[0].type, 'Issue');
  assert.equal(parseModelJson('[{"type":"Decision","title":"z"}]').length, 1);
  assert.equal(parseModelJson('{"raid":[{"type":"Decision","title":"z"}]}').length, 1);
  assert.throws(() => parseModelJson('no json here'));
});

test('normalizes loose model output', () => {
  const n = normalizeItem({ category: 'risks', summary: ' Vendor late ', assignee: 'N/A', due_date: 'TBD', impact: 'critical' });
  assert.deepEqual(n, { type: 'Risk', title: 'Vendor late', detail: '', owner: '', due: '', severity: 'High', quote: '' });
  assert.equal(normalizeItem({ type: 'Decision', title: 'x', severity: 'High' }).severity, '');
  assert.equal(normalizeItem({ type: 'banana', title: 'x' }), null);
  assert.equal(normalizeItem({ type: 'Risk', title: '' }), null);
  assert.equal(normalizeItem('nope'), null);
});

test('checks quotes against the notes', () => {
  const notes = 'Dev said single sign-on is still failing for volunteers with personal Gmail accounts.';
  assert.equal(checkQuote('single sign-on is still failing', notes), 'found');
  assert.equal(checkQuote('Single Sign-On is STILL failing for volunteers', notes), 'found');
  assert.equal(checkQuote('sign-on is still failing for all the volunteers with personal Gmail', notes), 'close');
  assert.equal(checkQuote('budget was cut by half', notes), 'missing');
  assert.equal(checkQuote('', notes), 'missing');
});

test('every sample quote really is in the sample notes', () => {
  for (const it of SAMPLE_ITEMS) assert.equal(checkQuote(it.quote, SAMPLE.notes), 'found', it.id);
});

test('chunks long notes on paragraph boundaries', () => {
  assert.deepEqual(chunkNotes('  '), []);
  assert.deepEqual(chunkNotes('short'), ['short']);
  const para = 'word '.repeat(200).trim();
  const chunks = chunkNotes(Array(10).fill(para).join('\n\n'), 2500);
  assert.ok(chunks.length > 1);
  assert.ok(chunks.every(c => c.length <= 2500));
  assert.equal(chunks.join('\n\n'), Array(10).fill(para).join('\n\n'));
  assert.ok(chunkNotes('x'.repeat(9000), 4000).every(c => c.length <= 4000));
});

test('merges duplicates and keeps the fuller fields', () => {
  const out = dedupe([
    { type: 'Risk', title: 'Vendor may deliver late', detail: '', owner: '', due: '', severity: 'High', quote: '' },
    { type: 'Risk', title: 'Vendor may deliver late again', detail: 'Longer detail', owner: 'Sam', due: '', severity: '', quote: '' },
    { type: 'Issue', title: 'Vendor may deliver late', detail: '', owner: '', due: '', severity: '', quote: '' }
  ]);
  assert.equal(out.length, 2);
  assert.equal(out[0].owner, 'Sam');
  assert.equal(out[0].detail, 'Longer detail');
  assert.equal(out[0].severity, 'High');
});

test('numbers items per type and continues an existing log', () => {
  const existing = [{ id: 'R-002', type: 'Risk' }, { id: 'AC-009', type: 'Action' }];
  const ids = assignIds([{ type: 'Risk' }, { type: 'Action' }, { type: 'Decision' }, { type: 'Risk' }], existing).map(i => i.id);
  assert.deepEqual(ids, ['R-003', 'AC-010', 'D-001', 'R-004']);
});

test('full pipeline with a fake model', async () => {
  const calls = [];
  const complete = async messages => {
    calls.push(messages);
    return JSON.stringify({ items: [
      { type: 'Issue', title: 'SSO failing for Gmail users', detail: 'd', owner: 'Dev', due: '', severity: 'high', quote: 'single sign-on is still failing' },
      { type: 'Risk', title: 'Made up risk', detail: 'd', owner: '', due: '', severity: 'Low', quote: 'the office might flood' }
    ] });
  };
  const items = await extractRaid(SAMPLE.notes, { complete, meetingDate: '2026-12-14', source: 'Sync', existing: [{ id: 'I-004', type: 'Issue' }] });
  assert.equal(calls.length, 1);
  assert.match(calls[0][1].content, /Meeting date: 2026-12-14/);
  assert.equal(items[0].id, 'I-005');
  assert.equal(items[0].severity, 'High');
  assert.equal(items[0].check, 'found');
  assert.equal(items[1].check, 'missing');
  assert.equal(items[1].status, 'Open');
  assert.equal(items[1].source, 'Sync');
  await assert.rejects(extractRaid('   ', { complete }));
});

test('CSV quotes fields and blocks formula injection', () => {
  const csv = toCSV([{ id: 'R-001', type: 'Risk', title: '=HYPERLINK("x")', detail: 'a, "b"\nc', owner: '@me' }]);
  assert.ok(csv.startsWith('\uFEFFID,Type,Title'));
  assert.ok(csv.includes(`"'=HYPERLINK(""x"")"`));
  assert.ok(csv.includes('"a, ""b""\nc"'));
  assert.ok(csv.includes(",'@me,"));
});

test('Markdown escapes pipes and newlines', () => {
  const md = toMarkdown([{ id: 'D-001', type: 'Decision', title: 'a | b', detail: 'x\ny' }], 'Log');
  assert.ok(md.includes('a \\| b'));
  assert.ok(md.includes('x y'));
});

test('XLSX is a valid zip with the expected parts', () => {
  const bytes = toXLSX(SAMPLE_ITEMS.map(i => ({ ...i, status: 'Open' })));
  assert.equal(bytes[0], 0x50); assert.equal(bytes[1], 0x4b);
  const text = new TextDecoder().decode(bytes);
  for (const part of ['[Content_Types].xml', 'xl/workbook.xml', 'xl/worksheets/sheet1.xml', 'xl/worksheets/sheet2.xml', 'xl/styles.xml']) assert.ok(text.includes(part), part);
});

test('only local addresses are allowed', () => {
  assert.ok(isLocalUrl('http://localhost:1234/v1'));
  assert.ok(isLocalUrl('http://127.0.0.1:11434/v1'));
  assert.ok(!isLocalUrl('http://[::1]:1234')); // CSP can't list IPv6 localhost
  assert.ok(!isLocalUrl('https://api.openai.com/v1'));
  assert.ok(!isLocalUrl('http://localhost.evil.com/v1'));
  assert.ok(!isLocalUrl('http://192.168.1.5:1234/v1'));
});
