import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { score } from './run-evals.mjs';

const expected = JSON.parse(await readFile(new URL('../samples/expected.json', import.meta.url), 'utf8'))['quote-digital.pdf'];

test('a perfect answer scores 100% on every check', () => {
  const result = {
    items: expected.items.map((row) => ({ ...row, total: row.total.toLocaleString('en-US', { minimumFractionDigits: 2 }) })),
    summary: { total_value: 'USD 4,404.07', red_flags: ['Valid for only 7 days', '50% advance required', 'Freight not included'] },
  };
  assert.deepEqual(score(result, expected), { item_count: 1, line_totals: 1, grand_total: 1, red_flags: 1 });
});

test('a misread total and a missed flag are counted', () => {
  const items = expected.items.map((row, i) => ({ ...row, total: i === 1 ? 2278 : row.total }));
  const result = { items, summary: { total_value: '4,404.70', red_flags: ['Freight extra'] } };
  const s = score(result, expected);
  assert.equal(s.line_totals, 4 / 5);
  assert.equal(s.grand_total, 0);
  assert.equal(s.red_flags, 1 / 3);
});
