# AI Portfolio

**Jay Joshi** · I build AI tools that take repetitive work off a team.

[![tests](https://github.com/joshijay802/AI-Portfolio/actions/workflows/tests.yml/badge.svg)](https://github.com/joshijay802/AI-Portfolio/actions/workflows/tests.yml)

Five projects I built on my own, from reading supplier quotes to taking orders in a chat. Each folder is a complete project that runs on its own, with its own README, tests and sample data. My client work is private, so it is not included here.

Contact: [LinkedIn](https://www.linkedin.com/in/joshijay802/)

## Projects

| Project | What it does | Built with |
|---|---|---|
| [Quote Parser](quote-parser) | Reads supplier quotes in any layout, scans included, and returns the line items, total and red flags as a table | React, Vite, pdf.js, GPT-4o vision |
| [HR policy assistant](hr-policy-assistant) | Answers employee policy questions from the handbook and names the section it used | Python, FastAPI, LangChain, Postgres with pgvector |
| [Telegram order bot](telegram-order-bot) | Takes grocery orders in a Telegram chat, checks them against stock and saves confirmed orders to the shop's spreadsheet | n8n, GPT-4o, Telegram Bot API |
| [PDF to Markdown](pdf-to-markdown) | Turns PDFs, scans included, into clean Markdown on your own computer | Python, Flask, PyMuPDF4LLM, RapidOCR |
| [Tribe survival simulation](tribe-simulation) | Three tribes compete for food, water and warmth while their survival habits evolve | Python, PettingZoo, NumPy, Streamlit |

## Skills shown

| Skill | Where to see it |
|---|---|
| Vision models for reading documents | Quote Parser |
| Retrieval-augmented generation (RAG) with sources | HR policy assistant |
| Chatbots and workflow automation | Telegram order bot |
| Measuring AI quality with test sets of known answers | Quote Parser, HR policy assistant |
| Document processing and OCR | PDF to Markdown, Quote Parser |
| Simulation and multi-agent systems | Tribe survival simulation |
| Full-stack web apps | React, FastAPI, Flask and Streamlit apps |
| Security | API keys kept off the browser, spreadsheet-safe exports, sanitised previews |
| Testing and CI | Every project's tests run automatically on each push |

## A closer look

### Quote Parser

Purchasing teams compare quotes that never share a layout, and many are scans. Quote Parser sends each page to a vision model and turns the reply into a clean table with the total and the terms a buyer should question, such as a short validity or a large advance.

- An evaluation script scores the model against known answers: items found, line totals, grand total and red flags caught.
- The OpenAI key stays on the server and never reaches the browser.

<img src="quote-parser/evals/pages/quote-scanned-1.jpg" width="320" alt="A fictional scanned supplier quote with a five-line price table">

*A made-up scanned quote of the kind it reads. It has no text layer, so it has to be read as an image.*

[Read more](quote-parser)

### HR policy assistant

Employees ask questions in plain words, such as "how much leave do interns get?", and get an answer from the handbook with the section named. Follow-up questions work, because each question is rewritten with the chat history before searching.

- It says "not covered" instead of guessing when the handbook has no answer.
- An evaluation set of 11 questions checks answers, follow-ups and gaps.

[Read more](hr-policy-assistant)

### Telegram order bot

Customers order in a Telegram chat. The bot checks every item against the shop's stock, asks when something is unclear, and saves the order only when the customer confirms.

```text
Customer: Hi! 2 kg of the red apples and a litre of milk please
Bot:      Here is your order ORD-20261217-001:
          - 2 kg Red Delicious Apple: 6.40
          - 1 liter Milk: 1.50
          Total: 7.90
          Reply CONFIRM to place it, or tell me what to change.
```

- The model only reads the message. Prices, totals and stock are worked out in code from the spreadsheet.
- When a chat goes in circles or a customer asks for a person, the owner gets a message.

[Read more](telegram-order-bot)

### PDF to Markdown

AI tools read Markdown far better than PDFs. This local app converts PDFs, scans included, into clean Markdown with tables intact. Nothing leaves your computer.

- OCR runs only on pages that have no text layer.
- The preview is sanitised, so a hostile PDF cannot run code in the page.

<img src="pdf-to-markdown/docs/preview.png" width="640" alt="A scanned quote converted to Markdown, with the price table rebuilt">

[Read more](pdf-to-markdown)

### Tribe survival simulation

Ten people in three tribes share a world where food, water and warmth run short. Each tribe's survival habits evolve from one generation to the next.

- Body heat, getting wet, shelter, and day and night all affect survival.
- Runs are seeded, so anyone can reproduce the results.

<img src="tribe-simulation/docs/night.png" width="640" alt="The world at 21:30: the map darkens, a tribe member has hypothermia, and adults feed an infant">

[Read more](tribe-simulation)

## Running a project

Each project's README has the setup steps. The Python projects need Python 3.10 or newer, Quote Parser needs Node 20.19 or newer, and the order bot runs in n8n. Quote Parser, the HR assistant and the order bot need an OpenAI API key. All sample documents and data are made up.

## License

[MIT](LICENSE)
