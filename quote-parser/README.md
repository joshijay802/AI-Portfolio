# Quote Parser

Reads supplier quotes in any layout, scans and photos included, and gives back the line items, the total, the payment terms and the red flags a buyer should question. Download the table as CSV for Excel.

<img src="evals/pages/quote-scanned-1.jpg" width="420" alt="A fictional scanned supplier quote with a five-line price table">

*A fictional scanned quote from [`samples/`](samples). It has no text layer, so a text-based PDF tool gets nothing from it.*

## Why I built it

Comparing supplier quotes means retyping line items from PDFs that never share a layout, and many of them are scans. Template-based extractors break on every new supplier. A vision model reads the page the way a person does, so one prompt works across layouts.

## How it works

```mermaid
flowchart LR
    F[PDF, scan, photo, .txt or .csv] --> R[pdf.js renders up to 5 pages as images in the browser]
    R --> P["/api/chat on the local server adds the API key"]
    P --> M[GPT-4o vision, JSON mode, temperature 0]
    M --> V[Parse and normalise the reply]
    V --> T[Summary, red flags, line-item table, CSV]
```

| Decision | Why |
|---|---|
| Every PDF page goes to the model as an image | Scans and digital PDFs take the same path, and table layout survives. |
| The API key stays on the server | The browser calls `/api/chat`. Vite's server adds the key and forwards to OpenAI, so the key never reaches the page. |
| JSON mode, temperature 0, "copy numbers exactly as printed" | The output is data for a purchasing team, so it must be parseable and repeatable, and must never contain calculated numbers. |
| The parsing and CSV logic lives in [`src/lib/quote.js`](src/lib/quote.js), apart from React | It can be tested in Node without a browser or a key. |
| CSV cells that start with `=`, `+`, `-` or `@` are prefixed | Text from a supplier's document must not run as a formula when the file opens in Excel. |
| pdf.js is loaded only when a PDF is opened | The main bundle stays at about 73 KB gzipped. |

## Run it

Needs Node 20.19 or newer and an OpenAI API key.

```bash
npm install
cp .env.example .env        # then add your OPENAI_API_KEY
npm run dev                 # http://localhost:3000
```

Try it with the fictional quotes in [`samples/`](samples).

## Test

```bash
npm test
```

Seven checks, no key needed. They cover the request (every page, text files included, JSON mode), the streaming reader (including a line split across chunks), replies wrapped in prose or code fences, readable errors for unusable replies, CSV escaping and formula defusing, and the eval scorer.

## Evaluate

```bash
npm run eval                # needs the key
```

Sends the digital and the scanned sample quote to the model with the same prompt as the app, then scores the reply against [`samples/expected.json`](samples/expected.json):

- whether it found all 5 line items
- how many line totals match to the cent
- whether the grand total matches
- how many of the three planted red flags it caught (7-day validity, 50% advance, freight excluded)

The samples and their expected values come from [`samples/make_samples.py`](samples/make_samples.py), so they can be regenerated or extended.

## Limits

- Up to 5 pages per document, to keep requests small. Longer documents get a note saying how many pages were skipped.
- The local proxy only exists under `npm run dev` and `npm run preview`. A hosted version needs its own small server with rate limiting.
- The model can still misread a number on a poor scan. The table is a first draft for a person to check, not a final record.
