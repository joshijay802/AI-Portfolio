// "Decide and save" Code node: check the model's answer against the real stock, update the
// spreadsheets, and write the replies. The model only suggests; prices, stock and order status
// are decided here. n8n needs NODE_FUNCTION_ALLOW_BUILTIN=fs,path for the require calls below.
const fs = require('fs');
const path = require('path');

const MIN_CONFIDENCE = 0.8;
const MAX_TURNS = 8;
const ORDER_COLUMNS = ['OrderID', 'ChatID', 'CustomerName', 'Items', 'Lines', 'Total', 'Status', 'Created', 'Updated'];

function toCsv(columns, rows) {
  const cell = (v) => {
    let s = v == null ? '' : String(v);
    if (/^[=+\-@\t\r]/.test(s) && Number.isNaN(Number(s))) s = `'${s}`; // Excel must not run it as a formula
    return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return [columns, ...rows.map((r) => columns.map((c) => r[c]))].map((r) => r.map(cell).join(',')).join('\r\n') + '\r\n';
}

function writeAtomic(file, content) {
  fs.writeFileSync(`${file}.tmp`, content, 'utf8');
  fs.renameSync(`${file}.tmp`, file);
}

const ctx = $('Prepare').first().json;
const input = $input.first().json;
const { chat_id: chatId, customer, settings } = ctx;
const memory = $getWorkflowStaticData('global');
const chat = ((memory.chats ??= {})[chatId] ??= { turns: [], last_text: '', repeats: 0, questions: 0 });

const inventory = ctx.inventory?.rows ?? [];
const orders = ctx.orders?.rows ?? [];
const byId = new Map(inventory.map((p) => [p.ProductID, p]));
const pending = ctx.pending && orders.find((o) => o.OrderID === ctx.pending.OrderID);
const now = new Date().toISOString();

let reply = '';
let ownerAlert = '';
let asked = false;
let ordersChanged = false;
let inventoryChanged = false;

const num = (n) => String(Number(Number(n).toFixed(3)));
const money = (n) => Number(n).toFixed(2);
const lineText = (l) => `${num(l.qty)} ${byId.get(l.product_id).Unit} ${byId.get(l.product_id).ProductName}`;
const lineCost = (l) => l.qty * Number(byId.get(l.product_id).Price);
const totalOf = (lines) => lines.reduce((sum, l) => sum + lineCost(l), 0);
const ask = (question) => { reply = question; asked = true; };

function shortfall(lines) {
  for (const l of lines) {
    const p = byId.get(l.product_id);
    if (!p) return 'Sorry, one of those items is no longer on our list.';
    if (l.qty > Number(p.StockQuantity)) return `Sorry, we only have ${num(p.StockQuantity)} ${p.Unit} of ${p.ProductName} left.`;
  }
  return '';
}

function callPerson(reason) {
  reply = 'I will ask someone from the shop to help you. They will message you here shortly.';
  ownerAlert = `${customer} (chat ${chatId}) needs a person: ${reason}. Their last message: "${ctx.text}"`;
  chat.repeats = 0;
  chat.questions = 0;
}

function setStatus(order, status) {
  order.Status = status;
  order.Updated = now;
  ordersChanged = true;
}

function readModel() {
  if (input.error) throw new Error(input.error.message || String(input.error));
  const a = JSON.parse(input.choices?.[0]?.message?.content ?? '');
  return {
    intent: String(a.intent ?? '').toUpperCase(),
    items: Array.isArray(a.items) ? a.items : [],
    confidence: Number(a.confidence ?? 0),
    question: String(a.question ?? '').trim(),
    reply: String(a.reply ?? '').trim(),
  };
}

function takeOrder(a) {
  if (a.confidence < MIN_CONFIDENCE || !a.items.length) return ask(a.question || 'Which products would you like, and how much of each?');
  const lines = [];
  for (const item of a.items) {
    const p = byId.get(String(item.product_id));
    const qty = Number(item.qty);
    if (!p) return ask('I could not match one of those items to our list. Could you say it another way?');
    if (!(qty > 0)) return ask(`How much ${p.ProductName} would you like?`);
    const same = lines.find((l) => l.product_id === p.ProductID);
    if (same) same.qty += qty;
    else lines.push({ product_id: p.ProductID, qty });
  }
  const short = shortfall(lines);
  if (short) return ask(`${short} How much would you like instead?`);

  const fields = { Items: lines.map(lineText).join('; '), Lines: JSON.stringify(lines), Total: money(totalOf(lines)) };
  let order = pending;
  if (order) Object.assign(order, fields);
  else {
    const day = now.slice(0, 10).replace(/-/g, '');
    const seq = orders.filter((o) => o.OrderID.startsWith(`ORD-${day}-`)).length + 1;
    order = { OrderID: `ORD-${day}-${String(seq).padStart(3, '0')}`, ChatID: chatId, CustomerName: customer, ...fields, Status: 'PENDING', Created: now };
    orders.push(order);
  }
  setStatus(order, 'PENDING');
  reply = [
    `Here is your order ${order.OrderID}:`,
    ...lines.map((l) => `- ${lineText(l)}: ${money(lineCost(l))}`),
    `Total: ${order.Total}`,
    'Reply CONFIRM to place it, or tell me what to change.',
  ].join('\n');
}

function confirm() {
  if (!pending) {
    reply = 'You do not have an order waiting. What would you like to order?';
    return;
  }
  const lines = JSON.parse(pending.Lines);
  const short = shortfall(lines);
  if (short) return ask(`${short} Please tell me what to change.`);
  for (const l of lines) {
    const p = byId.get(l.product_id);
    p.StockQuantity = num(Number(p.StockQuantity) - l.qty);
  }
  inventoryChanged = true;
  setStatus(pending, 'CONFIRMED');
  reply = `Order ${pending.OrderID} is confirmed: ${pending.Items}. Total ${pending.Total}. Thank you!`;
}

switch (ctx.outcome) {
  case 'not_text':
    reply = 'I can only read text. Please type your order, like "2 kg apples and a loaf of bread".';
    break;
  case 'start':
    reply = `Hi ${customer}! Tell me what you need, like "2 kg apples and a loaf of bread", and I will put the order together.`;
    break;
  case 'setup_error':
    reply = 'Sorry, the shop is not taking orders right now. Please try again later.';
    ownerAlert = `The order bot cannot read its files: ${ctx.error}`;
    break;
  case 'loop':
    callPerson('the conversation is going in circles');
    break;
  default: {
    let a;
    try {
      a = readModel();
    } catch (err) {
      reply = 'Sorry, I could not handle that just now. Please try again in a minute.';
      ownerAlert = `The order bot got no usable answer from the model: ${err.message}`;
      break;
    }
    if (a.intent === 'NEW_ORDER' || a.intent === 'CORRECTION') takeOrder(a);
    else if (a.intent === 'CONFIRM') confirm();
    else if (a.intent === 'CANCEL') {
      if (!pending) reply = 'There is no order waiting, so there is nothing to cancel.';
      else { setStatus(pending, 'CANCELLED'); reply = `Order ${pending.OrderID} is cancelled.`; }
    } else if (a.intent === 'INFO') reply = a.reply || 'Ask me about any product, its price or how much is in stock.';
    else if (a.intent === 'ESCALATE') callPerson('they asked for a person or are unhappy');
    else ask(a.question || 'Sorry, I did not get that. What would you like to order?');
  }
}

// Whole files are read, changed and written back, so two messages saved at the same instant can overwrite each other. Use a database if orders get busy.
try {
  if (ordersChanged) writeAtomic(path.join(settings.data_folder, 'orders.csv'), toCsv(ORDER_COLUMNS, orders));
  if (inventoryChanged) writeAtomic(path.join(settings.data_folder, 'inventory.csv'), toCsv(ctx.inventory.columns, inventory));
} catch (err) {
  reply = 'Sorry, I could not save that. Please try again in a minute.';
  ownerAlert = `The order bot could not save its files (is one open in Excel?): ${err.message}`;
  asked = false;
}

if (ctx.outcome !== 'not_text') {
  chat.turns = [...chat.turns, { role: 'user', content: ctx.text }, { role: 'assistant', content: reply }].slice(-MAX_TURNS);
  chat.questions = asked ? chat.questions + 1 : 0;
}

return [{ json: { chat_id: chatId, reply, owner_chat_id: settings.owner_chat_id, owner_alert: settings.owner_chat_id ? ownerAlert : '' } }];
