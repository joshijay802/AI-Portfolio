# HR policy assistant

Employees ask policy questions in plain words and get answers from the handbook, with the section named. It follows the conversation, so a follow-up like "and for interns?" still works.

## Why I built it

HR teams answer the same questions again and again, while the answers sit in a long handbook nobody reads. A chatbot that makes up a leave rule is worse than no chatbot, so the design goal was: answer from the handbook or say it is not there.

## How it works

```mermaid
flowchart LR
    Q[Question + chat history] --> R[Rewrite as a standalone question]
    R --> S[Search the handbook in pgvector, top 6 chunks]
    S --> A[GPT-4o answers from those chunks only and names the section]
    A --> U[Answer]
    H[(handbook/*.md, .pdf, .txt)] -- ingest.py --> V[(Postgres + pgvector)]
    V --> S
```

| Decision | Why |
|---|---|
| Rewrite each question with the chat history before searching | "And for interns?" alone retrieves nothing useful. Rewritten as "How much annual leave do interns get?" it finds the right section. |
| Answer only from retrieved passages, name the section, admit gaps | Employees act on these answers. An invented number does real damage, and the section reference lets them check. |
| Split the handbook on section headings first | A chunk rarely mixes two policies, so retrieval returns whole rules. |
| Build the chain on first use | The API imports without a database or key, so the tests run anywhere. |
| Errors stay in the server log | Raw exceptions can contain connection strings. The browser gets a short message. |

The handbook in [`handbook/`](handbook/employee-handbook.md) is fictional, written for this demo. Drop your own `.md`, `.pdf` or `.txt` files there and run `ingest.py` again.

## Run it

Needs Python 3.10 or newer, Docker and an OpenAI API key.

```bash
cp .env.example .env                  # then add your OPENAI_API_KEY
docker compose up -d                  # Postgres with pgvector on localhost:5434
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip
.venv/bin/python ingest.py            # embed the handbook
.venv/bin/python main.py              # open http://127.0.0.1:8000
```

## Test

```bash
.venv/bin/python test_app.py
```

These run without a key or database, using a stand-in chain. They check that the question and session reach the chain, that errors never expose details such as a connection string, the input limits, the page and health routes, and that the answer prompt still restricts answers to the handbook.

## Evaluate

[`evals/cases.json`](evals/cases.json) has 11 questions with the facts the handbook gives. They include two follow-ups that only work if the chat history is used, a question the handbook does not cover (the right answer is to say so), and a check that the section is named.

```bash
.venv/bin/python evals/run_evals.py   # needs the key, the database and ingest.py done
```

It prints a pass or fail table and the full answer for every failure.

## Limits

- Chat history is kept in memory, so it resets when the server restarts. It needs to move to Postgres before this runs as more than one process.
- There is no login. Anyone who can reach the server can ask questions, so keep it on a private network.
