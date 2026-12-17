# Telegram order bot

Customers order groceries in a Telegram chat. The bot reads each message against the shop's stock, asks when something is unclear, and holds the order until the customer confirms. Only then does it write the order to the shop's spreadsheet and take it off stock. If a chat goes in circles, or someone asks for a person, it messages the owner.

```text
Customer: Hi! 2 kg of the red apples and a litre of milk please
Bot:      Here is your order ORD-20261217-001:
          - 2 kg Red Delicious Apple: 6.40
          - 1 liter Milk: 1.50
          Total: 7.90
          Reply CONFIRM to place it, or tell me what to change.

Customer: add 30 kg of tomatoes too
Bot:      Sorry, we only have 25 kg of Tomato left. How much would you like instead?

Customer: ok, 5 kg of tomatoes then
Bot:      Here is your order ORD-20261217-001:
          - 2 kg Red Delicious Apple: 6.40
          - 1 liter Milk: 1.50
          - 5 kg Tomato: 6.00
          Total: 13.90
          Reply CONFIRM to place it, or tell me what to change.

Customer: confirm
Bot:      Order ORD-20261217-001 is confirmed: 2 kg Red Delicious Apple; 1 liter Milk; 5 kg Tomato. Total 13.90. Thank you!
```

*A sample chat using the shop data in [`data/`](data). Prices, totals and the stock check come from the spreadsheet, not the model.*

## Why I built it

Small shops take orders over chat, then retype them into a sheet, and items and quantities get lost on the way. A language model reads messy messages well, but it should never set a price or touch stock on its own. So here the model only suggests what the customer wants, and plain code checks it against the sheet.

## How it works

```mermaid
flowchart LR
    T[Telegram message] --> S[Shop settings]
    S --> P[Prepare: read the sheets, spot loops, build the prompt]
    P -->|needs the model| M[GPT-4o, JSON mode]
    P -->|loop, /start, photo, setup problem| D
    M -->|answer or error| D[Decide and save: check stock, price from the sheet, update the files]
    D --> R[Reply to the customer]
    D -->|needs a person| O[Message the owner]
```

| Decision | Why |
|---|---|
| The model suggests, the code decides | The model returns an intent and product IDs. Prices, totals, stock checks and order status are worked out in code from the spreadsheet, so "make it free" changes nothing. |
| Orders wait as `PENDING` until the customer confirms | Stock only moves on a confirmation, and the owner can see waiting orders in the sheet. A change replaces the waiting order rather than adding a second one. |
| Each chat has a short memory | The last 8 messages go to the model, so "3" after "how many kg?" makes sense. The memory lives in n8n's workflow static data, so there is no database to run. |
| Loops go to a person | The same message three times, or three unanswered questions in a row, stops the bot and alerts the owner. So does a failed model call or a file it cannot save. |
| Cells that look like formulas are defused | A customer named `=HYPERLINK(...)` must not run anything when the owner opens `orders.csv` in Excel. |
| The order logic lives in two plain JavaScript files | [`code/prepare.js`](code/prepare.js) and [`code/decide.js`](code/decide.js) are readable and testable. [`build.mjs`](build.mjs) copies them into the workflow's Code nodes, and a test fails if the two drift apart. |

## Files

| Path | What it is |
|---|---|
| [`workflow.json`](workflow.json) | The n8n workflow to import |
| [`code/`](code) | The two Code nodes as plain files |
| [`data/`](data) | `inventory.csv`, `orders.csv` and `learning_examples.json`, the past mistakes the model is told to avoid |
| [`test_bot.mjs`](test_bot.mjs) | Unit tests for the two Code nodes |

## Run it

You need a self-hosted n8n 2.x, a Telegram bot from [@BotFather](https://t.me/BotFather) and an OpenAI API key. Telegram only sends messages to a public HTTPS address, so n8n needs one (a tunnel is fine for trying it out).

1. Start n8n with the shop files mounted and the Code nodes allowed to read them:

   ```bash
   docker run -it --rm -p 5678:5678 \
     -e NODE_FUNCTION_ALLOW_BUILTIN=fs,path \
     -e WEBHOOK_URL=https://your-public-address/ \
     -v n8n_data:/home/node/.n8n \
     -v "$PWD/data":/home/node/.n8n/grocery_data \
     docker.n8n.io/n8nio/n8n
   ```

2. In n8n, add a Telegram credential named **Telegram bot** and an OpenAI credential named **OpenAI**.
3. Import `workflow.json`. In the **Shop settings** node, set `owner_chat_id` to your own Telegram chat ID. Send your bot a message first, so it is allowed to message you.
4. Publish the workflow and message your bot.

## Test

```bash
node --test test_bot.mjs
```

Ten tests run the two Code nodes exactly as they sit in `workflow.json`, against a temporary copy of the shop files, with scripted model answers. They cover:

- an order priced from the sheet, held, changed, then confirmed and taken off stock;
- unclear, unknown and too-large orders, which only get a question;
- confirm and cancel with nothing waiting;
- loops and requests for a person;
- a failed or garbled model answer;
- formula defusing and CSV quoting;
- photos, `/start` and missing files.

## Limits

- It reads and writes whole CSV files. Two messages saved at the same instant can overwrite each other. That is fine for one small shop; a busier one needs a database.
- If the owner has `orders.csv` open in Excel on Windows, saving fails. The customer gets an apology and the owner gets a message.
- The whole inventory goes into every prompt. That works for a few hundred products, not thousands.
- Chat memory lives in one n8n instance. Running n8n with several workers would need a shared table.
