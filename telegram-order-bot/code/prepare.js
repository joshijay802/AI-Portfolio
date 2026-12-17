// "Prepare" Code node: read the shop's files, notice loops, and build the request for the model.
// n8n needs NODE_FUNCTION_ALLOW_BUILTIN=fs,path for the require calls below.
const fs = require('fs');
const path = require('path');

const MAX_TURNS = 8; // messages of this chat's history sent to the model
const LOOP_LIMIT = 3; // the same message, or unanswered questions in a row, before a person is called

function parseCsv(src) {
  const rows = [];
  let row = [], cell = '', quoted = false;
  src = src.replace(/^﻿/, '');
  for (let i = 0; i < src.length; i++) {
    const c = src[i];
    if (quoted) {
      if (c === '"' && src[i + 1] === '"') { cell += '"'; i++; }
      else if (c === '"') quoted = false;
      else cell += c;
    } else if (c === '"') quoted = true;
    else if (c === ',') { row.push(cell); cell = ''; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && src[i + 1] === '\n') i++;
      row.push(cell); rows.push(row); row = []; cell = '';
    } else cell += c;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  const [head = [], ...body] = rows.filter((r) => r.some((v) => v.trim() !== ''));
  const columns = head.map((h) => h.trim());
  return { columns, rows: body.map((r) => Object.fromEntries(columns.map((h, i) => [h, (r[i] ?? '').trim()]))) };
}

const input = $input.first().json;
const msg = input.message || {};
const chatId = String(msg.chat?.id ?? '');
const text = (msg.text || '').trim();
const customer = [msg.from?.first_name, msg.from?.last_name].filter(Boolean).join(' ') || 'Customer';
const settings = {
  data_folder: input.data_folder,
  owner_chat_id: String(input.owner_chat_id ?? '').trim(),
  model: input.model || 'gpt-4o',
  openai_url: input.openai_url,
};
const base = { chat_id: chatId, customer, text, settings, ask_ai: false };

if (!text) return [{ json: { ...base, outcome: 'not_text' } }];
if (text === '/start') return [{ json: { ...base, outcome: 'start' } }];

let inventory, orders, examples;
try {
  const read = (name) => fs.readFileSync(path.join(settings.data_folder, name), 'utf8');
  inventory = parseCsv(read('inventory.csv'));
  orders = parseCsv(read('orders.csv'));
  examples = JSON.parse(read('learning_examples.json'));
} catch (err) {
  return [{ json: { ...base, outcome: 'setup_error', error: err.message } }];
}

// Each chat's memory lives in the workflow's static data, which n8n saves after every production run.
// Chat memory lives in this n8n process; move it to a table if several workers handle messages.
const memory = $getWorkflowStaticData('global');
const chat = ((memory.chats ??= {})[chatId] ??= { turns: [], last_text: '', repeats: 0, questions: 0 });
const said = text.toLowerCase().replace(/\s+/g, ' ');
chat.repeats = said === chat.last_text ? chat.repeats + 1 : 1;
chat.last_text = said;

const pending = [...orders.rows].reverse().find((o) => o.ChatID === chatId && o.Status === 'PENDING') || null;
const shop = { ...base, inventory, orders, pending };

if (chat.repeats >= LOOP_LIMIT || chat.questions >= LOOP_LIMIT) return [{ json: { ...shop, outcome: 'loop' } }];

const products = inventory.rows
  .map((p) => `${p.ProductID} | ${p.ProductName} | ${p.StockQuantity} ${p.Unit} in stock | ${p.Price} per ${p.Unit}`)
  .join('\n');
const lessons = examples.map((e) => `- "${e.user_input}": ${e.correct_interpretation}`).join('\n') || '- none yet';

const system = `You take grocery orders for a small shop over Telegram.

Answer with one JSON object and nothing else:
{"intent": "NEW_ORDER", "items": [{"product_id": "PROD_001", "qty": 2}], "confidence": 0.9, "question": "", "reply": ""}

intent is one of:
- NEW_ORDER: the customer says what they want.
- CORRECTION: they change the order that is waiting. Put the full updated list in items.
- CONFIRM: they agree to the order that is waiting.
- CANCEL: they call off the order that is waiting.
- INFO: they ask about products, prices or stock. Answer in reply.
- ESCALATE: they ask for a person, complain, or are abusive.

Rules:
- Only use products from the list below, by product_id. Never invent a product or a price.
- qty is in the product's unit.
- If a product, a variant or a quantity is unclear, set confidence below 0.8 and ask one short question in question.
- Do not work out prices or totals. The shop's system does that.

Products (product_id | name | stock | price):
${products}

Order waiting for confirmation: ${pending ? `${pending.OrderID}: ${pending.Items}` : 'none'}

Mistakes made before. Do not repeat them:
${lessons}`;

const request = {
  model: settings.model,
  temperature: 0,
  response_format: { type: 'json_object' },
  messages: [{ role: 'system', content: system }, ...chat.turns.slice(-MAX_TURNS), { role: 'user', content: text }],
};
return [{ json: { ...shop, outcome: 'ask_ai', ask_ai: true, request } }];
