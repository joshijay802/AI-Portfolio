// Pure logic for the quote reader: the prompt, the request, and turning the model's reply into rows.
// No browser APIs here, so it runs under `node --test`.

export const MODEL = 'gpt-4o';
export const MAX_PAGES = 5;

export const SYSTEM_PROMPT = `You read supplier quotes and invoices for a purchasing team.

Return one JSON object with exactly two keys:
1. "summary": an object with
   - "total_value": the grand total with its currency, as printed.
   - "key_findings": 3 or 4 short points a buyer needs (delivery, validity, warranty and similar).
   - "payment_terms": the payment conditions in one short sentence.
   - "red_flags": a list of points a buyer should question, such as short validity, large advances or costs that are excluded. Empty list if none.
2. "items": every line item, each with "description", "quantity", "unit_price", "tax" and "total".

Rules:
- Read every page you are given.
- Copy numbers exactly as printed. Never calculate a value the document does not show.
- Use null for anything the document does not state.`;

/**
 * Build the chat request. `images` are data URLs of rendered pages; `text` is the content of a text file.
 */
export function buildRequest({ images = [], text = '' }) {
  const content = [{ type: 'text', text: 'Extract the summary and every line item from this document.' }];
  if (text) content.push({ type: 'text', text: `Document content:\n${text}` });
  for (const url of images) content.push({ type: 'image_url', image_url: { url, detail: 'high' } });
  return {
    model: MODEL,
    messages: [
      { role: 'system', content: SYSTEM_PROMPT },
      { role: 'user', content },
    ],
    response_format: { type: 'json_object' },
    temperature: 0,
    stream: true,
  };
}

/**
 * Split a server-sent-events buffer into content tokens. Returns the tokens and the unfinished tail.
 */
export function readStreamChunk(buffer) {
  const lines = buffer.split('\n');
  const rest = lines.pop() ?? '';
  const tokens = [];
  for (const line of lines) {
    const data = line.trim();
    if (!data.startsWith('data: ') || data === 'data: [DONE]') continue;
    try {
      const token = JSON.parse(data.slice(6)).choices?.[0]?.delta?.content;
      if (token) tokens.push(token);
    } catch {
      // A partial line split across chunks; the next chunk completes it.
    }
  }
  return { tokens, rest };
}

/**
 * Turn the model's full reply into { summary, items }. Throws with a readable message if it is not usable.
 */
export function parseReply(reply) {
  const start = reply.indexOf('{');
  const end = reply.lastIndexOf('}');
  if (start === -1 || end <= start) throw new Error('The model did not return any data. Try a clearer scan.');
  let data;
  try {
    data = JSON.parse(reply.slice(start, end + 1));
  } catch {
    throw new Error('The model returned data that could not be read. Please try again.');
  }
  const summary = data.summary ?? {};
  const flags = summary.red_flags;
  return {
    summary: {
      total_value: summary.total_value ?? null,
      key_findings: Array.isArray(summary.key_findings) ? summary.key_findings : [],
      payment_terms: summary.payment_terms ?? null,
      red_flags: Array.isArray(flags) ? flags : flags ? [String(flags)] : [],
    },
    items: Array.isArray(data.items) ? data.items.filter((row) => row && typeof row === 'object') : [],
  };
}

/** CSV that Excel opens correctly, accents included. */
export function toCsv(items) {
  if (!items.length) return '';
  const columns = [...new Set(items.flatMap((row) => Object.keys(row)))];
  const cell = (value) => {
    let s = value == null ? '' : String(value);
    // Text from a supplier's document must not run as an Excel formula.
    if (typeof value !== 'number' && /^[=+\-@\t\r]/.test(s)) s = `'${s}`;
    return /[",\n\r]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
  };
  const lines = [columns.join(','), ...items.map((row) => columns.map((c) => cell(row[c])).join(','))];
  return '﻿' + lines.join('\r\n') + '\r\n';
}
