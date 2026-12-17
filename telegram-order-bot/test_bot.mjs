// Runs the workflow's two Code nodes, as shipped in workflow.json, against a copy of the shop files
// with scripted model answers. No n8n, Telegram or OpenAI needed. Usage: node --test test_bot.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import os from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const workflow = JSON.parse(fs.readFileSync(path.join(here, 'workflow.json'), 'utf8'));
const codeOf = (name) => workflow.nodes.find((n) => n.name === name).parameters.jsCode;
const AsyncFunction = (async () => {}).constructor;
const run = (code, scope) => new AsyncFunction(...Object.keys(scope), code)(...Object.values(scope));
const require = createRequire(import.meta.url);
const items = (json) => ({ first: () => ({ json }) });

/** A fresh shop in a temp folder, and a send() that plays one Telegram message through both nodes. */
function shop({ owner = '999' } = {}) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'order-bot-'));
  for (const f of ['inventory.csv', 'orders.csv', 'learning_examples.json']) {
    fs.copyFileSync(path.join(here, 'data', f), path.join(dir, f));
  }
  const staticData = {};
  const read = (f) => fs.readFileSync(path.join(dir, f), 'utf8');

  async function send(text, model, { name = 'Asha', chat = 42 } = {}) {
    const trigger = {
      message: { chat: { id: chat }, from: { first_name: name }, ...(text == null ? {} : { text }) },
      data_folder: dir, owner_chat_id: owner, model: 'gpt-4o', openai_url: 'unused',
    };
    const prepared = (await run(codeOf('Prepare'), { $input: items(trigger), $getWorkflowStaticData: () => staticData, require }))[0].json;
    let next = prepared;
    if (prepared.ask_ai) {
      assert.ok(model, `"${text}" needed a model answer`);
      next = model instanceof Error ? { error: { message: model.message } } : { choices: [{ message: { content: typeof model === 'string' ? model : JSON.stringify(model) } }] };
    }
    const $ = (node) => (assert.equal(node, 'Prepare'), items(prepared));
    const [out] = await run(codeOf('Decide and save'), { $input: items(next), $, $getWorkflowStaticData: () => staticData, require });
    return { ...out.json, prepared };
  }
  return { dir, send, read };
}

const order = (items, extra = {}) => ({ intent: 'NEW_ORDER', items, confidence: 0.95, question: '', reply: '', ...extra });
const stockOf = (csv, id) => csv.split(/\r?\n/).find((l) => l.startsWith(id)).split(',')[2];

test('workflow.json carries the current code/*.js (run node build.mjs after editing)', () => {
  for (const [node, file] of [['Prepare', 'prepare.js'], ['Decide and save', 'decide.js']]) {
    assert.equal(codeOf(node), fs.readFileSync(path.join(here, 'code', file), 'utf8').replace(/\r\n/g, '\n'), node);
  }
});

test('the model sees every product, the lessons and the waiting order', async () => {
  const s = shop();
  const first = await s.send('2 kg apples', order([{ product_id: 'PROD_001', qty: 2 }]));
  const prompt = first.prepared.request.messages[0].content;
  for (let i = 1; i <= 7; i++) assert.match(prompt, new RegExp(`PROD_00${i} \\|`));
  assert.match(prompt, /Red Delicious Apple \(PROD_005\)/);
  assert.match(prompt, /Order waiting for confirmation: none/);

  const second = await s.send('and a loaf of bread', order([{ product_id: 'PROD_001', qty: 2 }, { product_id: 'PROD_003', qty: 1 }], { intent: 'CORRECTION' }));
  const { messages } = second.prepared.request;
  assert.match(messages[0].content, /Order waiting for confirmation: ORD-\d{8}-001: 2 kg Apple/);
  assert.deepEqual(messages.slice(1).map((m) => m.role), ['user', 'assistant', 'user'], 'earlier turns are sent');
});

test('an order is priced from the sheet, held as pending, then confirmed and taken off stock', async () => {
  const s = shop();
  const placed = await s.send('2 kg apples and a litre of milk', order([{ product_id: 'PROD_001', qty: 2, price: 0.01 }, { product_id: 'PROD_002', qty: 1 }]));
  assert.match(placed.reply, /- 2 kg Apple: 5\.00\n- 1 liter Milk: 1\.50\nTotal: 6\.50\nReply CONFIRM/);
  assert.match(s.read('orders.csv'), /,PENDING,/);
  assert.equal(stockOf(s.read('inventory.csv'), 'PROD_001'), '100', 'stock waits for the confirmation');

  const done = await s.send('yes please', { intent: 'CONFIRM', items: [], confidence: 0.99 });
  assert.match(done.reply, /^Order ORD-\d{8}-001 is confirmed: 2 kg Apple; 1 liter Milk\. Total 6\.50/);
  assert.match(s.read('orders.csv'), /,CONFIRMED,/);
  assert.equal(stockOf(s.read('inventory.csv'), 'PROD_001'), '98');
  assert.equal(stockOf(s.read('inventory.csv'), 'PROD_002'), '49');
  assert.equal(done.owner_alert, '');
});

test('a change replaces the waiting order instead of adding a second one', async () => {
  const s = shop();
  await s.send('3 kg rice', order([{ product_id: 'PROD_006', qty: 3 }]));
  const changed = await s.send('make it 5', order([{ product_id: 'PROD_006', qty: 5 }], { intent: 'CORRECTION' }));
  assert.match(changed.reply, /5 kg Basmati Rice: 9\.00/);
  const rows = s.read('orders.csv').trim().split(/\r?\n/);
  assert.equal(rows.length, 2, 'header plus one order');
});

test('unclear, unknown or too much: the bot asks and saves nothing', async () => {
  const s = shop();
  const unsure = await s.send('some apples', order([{ product_id: 'PROD_001', qty: 1 }], { confidence: 0.5, question: 'Plain or Red Delicious apples, and how many kg?' }));
  assert.equal(unsure.reply, 'Plain or Red Delicious apples, and how many kg?');
  const unknown = await s.send('a mango', order([{ product_id: 'PROD_999', qty: 1 }]));
  assert.match(unknown.reply, /could not match/);
  const tooMuch = await s.send('40 loaves', order([{ product_id: 'PROD_003', qty: 40 }]));
  assert.match(tooMuch.reply, /only have 30 loaf of Bread left/);
  assert.equal(s.read('orders.csv').trim().split(/\r?\n/).length, 1, 'no order written');
});

test('confirm, cancel and questions always get a reply', async () => {
  const s = shop();
  assert.match((await s.send('confirm', { intent: 'CONFIRM', confidence: 1 })).reply, /do not have an order waiting/);
  assert.match((await s.send('cancel it', { intent: 'CANCEL', confidence: 1 })).reply, /nothing to cancel/);
  assert.equal((await s.send('is milk in stock?', { intent: 'INFO', confidence: 1, reply: 'Yes, 50 liters.' })).reply, 'Yes, 50 liters.');

  await s.send('2 tomatoes', order([{ product_id: 'PROD_007', qty: 2 }]));
  assert.match((await s.send('actually cancel', { intent: 'CANCEL', confidence: 1 })).reply, /is cancelled/);
  assert.match(s.read('orders.csv'), /,CANCELLED,/);
});

test('loops and requests for a person reach the owner', async () => {
  const s = shop();
  const hello = { intent: 'INFO', confidence: 1, reply: 'Hello!' };
  await s.send('hello?', hello);
  await s.send('hello?', hello);
  const third = await s.send('hello?');
  assert.equal(third.prepared.ask_ai, false, 'no model call once a loop is spotted');
  assert.match(third.reply, /someone from the shop/);
  assert.match(third.owner_alert, /^Asha \(chat 42\) needs a person: the conversation is going in circles/);

  const unsure = (q) => order([], { confidence: 0.3, question: q });
  await s.send('food', unsure('What food?'));
  await s.send('the usual', unsure('What is the usual?'));
  await s.send('you know', unsure('Could you list the items?'));
  assert.match((await s.send('just send it')).owner_alert, /going in circles/);

  assert.match((await s.send('I want a human', { intent: 'ESCALATE', confidence: 1 })).owner_alert, /asked for a person/);
  assert.equal((await shop({ owner: '' }).send('human please', { intent: 'ESCALATE', confidence: 1 })).owner_alert, '', 'no owner chat set, no alert');
});

test('a failed or garbled model answer gets an apology and alerts the owner', async () => {
  const s = shop();
  const failed = await s.send('2 kg apples', new Error('401 Unauthorized'));
  assert.match(failed.reply, /^Sorry, I could not handle that/);
  assert.match(failed.owner_alert, /401 Unauthorized/);
  const garbled = await s.send('2 kg apples', 'not json');
  assert.match(garbled.owner_alert, /no usable answer/);
});

test('text that looks like a formula is defused in the sheet, and quoting survives a round trip', async () => {
  const s = shop();
  await s.send('2 kg apples', order([{ product_id: 'PROD_001', qty: 2 }]), { name: '=HYPERLINK("http://x","a, b")' });
  const csv = s.read('orders.csv');
  assert.match(csv, /,"'=HYPERLINK\(""http:\/\/x"",""a, b""\)",/);
  assert.match(csv, /"\[\{""product_id"":""PROD_001"",""qty"":2\}\]"/);
  const next = await s.send('confirm', { intent: 'CONFIRM', confidence: 1 }, { name: '=HYPERLINK("http://x","a, b")' });
  assert.match(next.reply, /is confirmed/, 'the pending order was read back from the quoted CSV');
});

test('photos, /start and a broken setup are answered without the model', async () => {
  const s = shop();
  assert.match((await s.send(null)).reply, /can only read text/);
  assert.match((await s.send('/start')).reply, /^Hi Asha!/);
  fs.rmSync(path.join(s.dir, 'inventory.csv'));
  const broken = await s.send('2 kg apples');
  assert.match(broken.reply, /not taking orders right now/);
  assert.match(broken.owner_alert, /cannot read its files/);
});
