# AI Portfolio

[![tests](https://github.com/joshijay802/AI-Portfolio/actions/workflows/tests.yml/badge.svg)](https://github.com/joshijay802/AI-Portfolio/actions/workflows/tests.yml)

Hi, I'm Jay Joshi. I find the repetitive work that slows a team down and build AI that does it for them. These are my own projects. Client work stays private. You can reach me on [LinkedIn](https://www.linkedin.com/in/joshijay802/).

Every folder is a complete project with its own README: what it does, why I built it that way, how to run it, how it is tested, and what it does not do yet.

| Project | What it does | Built with | Worth a look |
|---|---|---|---|
| [Quote Parser](quote-parser) | Reads supplier quotes, scans included, and returns the line items, total and red flags as a table | React, Vite, pdf.js, GPT-4o vision | An eval script that scores the model against known answers, and an API key that never reaches the browser |
| [HR policy assistant](hr-policy-assistant) | Answers employee policy questions from the handbook and names the section it used | FastAPI, LangChain, Postgres with pgvector | A prompt that says "not covered" instead of guessing, and 11 eval questions with known answers |
| [PDF to Markdown](pdf-to-markdown) | Turns PDFs, scans included, into clean Markdown without leaving your computer | Flask, PyMuPDF4LLM, RapidOCR | OCR only where a page has no text layer, and a preview that a hostile PDF cannot run script in |
| [Tribe survival simulation](tribe-simulation) | Three tribes compete for food, water and warmth while their survival habits evolve | PettingZoo, Gymnasium, NumPy, Streamlit | Seeded runs anyone can reproduce, and a README that reports a weak result as it is |

## If you have five minutes

1. Read the [Quote Parser README](quote-parser), then [`src/lib/quote.js`](quote-parser/src/lib/quote.js), where the prompt, the reply parsing and the CSV safety live.
2. Read [`main.py`](hr-policy-assistant/main.py) in the HR assistant. The chat backend is just over 100 lines.
3. Open the [commit history](https://github.com/joshijay802/AI-Portfolio/commits/main). Each project's first commit is the code as I first built it, and the commits after it are what I found and fixed.

## How I work

- **Start from the problem.** Each README says why the project exists before it says how it works.
- **Measure the AI part.** Both LLM projects come with eval sets of known answers, so a prompt or model change gets checked, not hoped about.
- **Keep secrets and other people's data out.** Keys live in `.env` files that git ignores, the projects that need one ship a `.env.example`, and all sample documents are made up.
- **Label the shortcuts.** A comment that starts with `ponytail:` marks a deliberate simplification, the limit it will hit, and what to change when that matters. From the HR assistant:

  ```python
  _sessions = {}  # ponytail: in-memory chat history, lost on restart; move to Postgres if this runs as more than one process
  ```

## Running a project

Each project runs on its own, and its README has the steps. The Python projects need Python 3.10 or newer. Quote Parser needs Node 20.19 or newer. Quote Parser and the HR assistant need an OpenAI API key.

Tests for all four run on every push, on Python 3.12 and Node 22.

## License

[MIT](LICENSE)
