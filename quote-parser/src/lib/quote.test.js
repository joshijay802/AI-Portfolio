import { test } from 'node:test';
import assert from 'node:assert/strict';
import { buildRequest, parseReply, readStreamChunk, toCsv } from './quote.js';

test('the request carries every page, the text, and asks for JSON', () => {
  const req = buildRequest({ images: ['data:image/jpeg;base64,AAA', 'data:image/jpeg;base64,BBB'], text: 'Item A 2 x 5.00' });
  const parts = req.messages[1].content;
  assert.equal(parts.filter((p) => p.type === 'image_url').length, 2);
  assert.ok(parts.some((p) => p.type === 'text' && p.text.includes('Item A 2 x 5.00')));
  assert.deepEqual(req.response_format, { type: 'json_object' });
  assert.equal(req.temperature, 0);
});

test('stream chunks become tokens, and a split line waits for the next chunk', () => {
  const a = readStreamChunk('data: {"choices":[{"delta":{"content":"{\\"su"}}]}\ndata: {"choices":[{"delta":{"con');
  assert.deepEqual(a.tokens, ['{"su']);
  const b = readStreamChunk(a.rest + 'tent":"mmary"}}]}\ndata: [DONE]\n');
  assert.deepEqual(b.tokens, ['mmary']);
  assert.equal(b.rest, '');
});

test('a reply wrapped in prose or code fences still parses', () => {
  const reply = 'Here you go:\n```json\n{"summary":{"total_value":"USD 4,404.07","red_flags":"Freight excluded"},"items":[{"description":"Valve","quantity":12}]}\n```';
  const { summary, items } = parseReply(reply);
  assert.equal(summary.total_value, 'USD 4,404.07');
  assert.deepEqual(summary.red_flags, ['Freight excluded']); // a single string becomes a list
  assert.deepEqual(summary.key_findings, []);
  assert.equal(items.length, 1);
});

test('unusable replies give a readable error', () => {
  assert.throws(() => parseReply('Sorry, I cannot read this.'), /did not return any data/);
  assert.throws(() => parseReply('{"summary": {'), /did not return any data|could not be read/);
});

test('CSV escapes quotes and commas, keeps every column, and defuses formulas', () => {
  const csv = toCsv([
    { description: 'Gasket, "DN50"', quantity: 6 },
    { description: '=HYPERLINK("http://evil.example")', total: -5 },
  ]);
  const [header, first, second] = csv.replace('﻿', '').trim().split('\r\n');
  assert.equal(header, 'description,quantity,total');
  assert.equal(first, '"Gasket, ""DN50""",6,');
  assert.ok(second.startsWith(`"'=HYPERLINK`));
  assert.ok(second.endsWith(',,-5')); // real negative numbers stay numbers
  assert.equal(toCsv([]), '');
});
