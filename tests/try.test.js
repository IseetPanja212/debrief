import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { build } from '../tools/make-try.mjs';
test("try.html is the app's own page (if not: node tools/make-try.mjs)", () => assert.equal(readFileSync(new URL('../try.html', import.meta.url), 'utf8'), build()));
