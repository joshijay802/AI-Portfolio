# PDF to Markdown

A local web app that turns PDFs, scans included, into clean Markdown. Nothing leaves your computer.

![A scanned two-page quote converted to Markdown, with the price table rebuilt](docs/preview.png)

## Why I built it

AI tools read Markdown far better than PDFs. Most converters I tried either lost the tables or needed the file uploaded to someone else's server, which rules them out for supplier quotes and contracts. This is the step I run before any document AI or RAG work.

## What it does

- Converts one or many PDFs. Headings, lists, tables, footnotes and code blocks become proper Markdown.
- Reads scanned pages with OCR (RapidOCR) on your own machine. Its models, about 30 MB, download once on the first scan; after that it works offline. Pages that already have a text layer keep their own text.
- Shows a rendered preview or the raw Markdown. Copy it, download a `.md`, or download every file as one `.zip`.
- Options: embed figures as images, mark page breaks (`---` and `<!-- Page N -->`), keep running headers and footers.

![The same file as raw Markdown](docs/markdown.png)

## How it works

```mermaid
flowchart LR
    A[PDF upload] --> B{Page has a text layer?}
    B -- yes --> C[PyMuPDF4LLM layout analysis]
    B -- no --> D[RapidOCR, offline] --> C
    C --> E[Tidy: tight lists, plain headings, no trailing noise]
    E --> F[Markdown preview, .md or .zip]
```

| Decision | Why |
|---|---|
| OCR only pages with under 50 characters of text | Running OCR on every page doubled the time on digital PDFs and leaked diagram labels into the text. |
| One conversion at a time, behind a lock | MuPDF is not thread-safe. A process pool is the upgrade if several people share one server. |
| Binds to `127.0.0.1` only | It is a personal tool. Files never cross the network. |
| Preview is sanitised with DOMPurify, plus a strict Content Security Policy | Markdown can carry HTML. A PDF should not be able to run script in the page. |
| Clear errors for the cases people actually hit | Not a PDF, damaged, password-protected, empty, or over 100 MB, each with its own message. |

## Run it

Windows: double-click `start.bat`. The first run sets up a Python environment, then the app opens at http://127.0.0.1:8000.

Any OS, Python 3.10 or newer:

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip
.venv/bin/python app.py                        # add --no-browser to skip opening a tab
```

## Test

```bash
.venv/bin/python test_app.py
```

The smoke test builds PDFs in memory and checks headings, lists, tables, page markers, a scanned page that only OCR can read, the errors for a file that is not a PDF and a password-protected one, and zip names that try to escape the folder (`../../evil.pdf` becomes `evil.md`).

## Limits

- OCR on scans is good, not perfect. In the screenshot above, a table cell on the scanned page splits as `Grand t|otal`.
- Password-protected PDFs need the password removed first.
- 100 MB per file.

## Files

| File | Purpose |
|---|---|
| `app.py` | Web server and conversion |
| `static/` | The page: `index.html`, `styles.css`, `app.js`, Geist fonts (OFL-1.1) and two vendored libraries, marked (MIT) and DOMPurify (Apache-2.0 or MPL-2.0) |
| `test_app.py` | Smoke test |

## License note

PyMuPDF and PyMuPDF4LLM are AGPL-3.0. Running this tool yourself is fine. If you host it for other people, the AGPL asks you to publish your source, or you need a commercial license from Artifex.
