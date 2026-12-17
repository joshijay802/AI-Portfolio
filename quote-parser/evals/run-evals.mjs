// Run the parser's prompt on the sample quotes and score the answers against samples/expected.json.
// Needs OPENAI_API_KEY in the environment or in .env. Run: npm run eval
import { readFile, readdir } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { buildRequest, parseReply } from '../src/lib/quote.js';

const here = (p) => fileURLToPath(new URL(p, import.meta.url));
const number = (v) => (typeof v === 'number' ? v : Number(String(v ?? '').replace(/[^0-9.-]/g, '')));

/** Score one parsed result. Each check is a share from 0 to 1. */
export function score(result, expected) {
  const totals = result.items.map((row) => number(row.total));
  const matched = expected.items.filter((want) => totals.some((t) => Math.abs(t - want.total) < 0.01)).length;
  const flags = result.summary.red_flags.join(' ').toLowerCase();
  return {
    item_count: result.items.length === expected.items.length ? 1 : 0,
    line_totals: matched / expected.items.length,
    grand_total: number(result.summary.total_value) === expected.grand_total ? 1 : 0,
    red_flags: expected.red_flags_mention.filter((group) => group.some((w) => flags.includes(w))).length / expected.red_flags_mention.length,
  };
}

async function main() {
  try { process.loadEnvFile(here('../.env')); } catch { /* no .env: use the environment */ }
  if (!process.env.OPENAI_API_KEY) throw new Error('Set OPENAI_API_KEY (or add it to .env) to run the evals.');

  const expected = JSON.parse(await readFile(here('../samples/expected.json'), 'utf8'));
  const pageFiles = await readdir(here('./pages'));
  console.log('| Sample | Items found | Line totals right | Grand total right | Red flags caught | Seconds |\n|---|---|---|---|---|---|');

  for (const [pdf, want] of Object.entries(expected)) {
    const stem = pdf.replace('.pdf', '');
    const images = await Promise.all(
      pageFiles.filter((f) => f.startsWith(`${stem}-`)).sort().map(async (f) =>
        `data:image/jpeg;base64,${(await readFile(here(`./pages/${f}`))).toString('base64')}`),
    );
    const started = Date.now();
    const res = await fetch('https://api.openai.com/v1/chat/completions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${process.env.OPENAI_API_KEY}` },
      body: JSON.stringify({ ...buildRequest({ images }), stream: false }),
    });
    if (!res.ok) throw new Error(`OpenAI returned HTTP ${res.status} for ${pdf}`);
    const reply = (await res.json()).choices[0].message.content;
    const s = score(parseReply(reply), want);
    const pct = (v) => `${Math.round(v * 100)}%`;
    console.log(`| ${pdf} | ${result(s.item_count)} | ${pct(s.line_totals)} | ${result(s.grand_total)} | ${pct(s.red_flags)} | ${((Date.now() - started) / 1000).toFixed(1)} |`);
  }
}

const result = (v) => (v ? 'yes' : 'no');

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  main().catch((err) => { console.error(err.message); process.exit(1); });
}
