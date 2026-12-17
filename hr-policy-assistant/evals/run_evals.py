"""Ask the assistant the questions in cases.json and check each answer for the facts the handbook gives.

Needs OPENAI_API_KEY, a running database and `python ingest.py` done first.
Run from the project folder: python evals/run_evals.py

Cases that share a session are asked in order, so follow-ups like "And for interns?"
test that the question is rewritten with the chat history before searching.
"""
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import main  # noqa: E402

CASES = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))


def passes(answer, expect):
    """Every group must match: at least one phrase from each group appears in the answer."""
    text = answer.lower()
    return all(any(phrase.lower() in text for phrase in group) for group in expect)


def run(chain=None):
    chain = chain or main.get_chain()
    run_id = uuid.uuid4().hex[:8]  # fresh sessions every run, so old history never leaks in
    results = []
    for case in CASES:
        answer = chain.invoke(
            {"input": case["ask"]},
            config={"configurable": {"session_id": f"{run_id}-{case['session']}"}},
        )["answer"]
        results.append((case, answer, passes(answer, case["expect"])))

    print("| Case | Question | Result |\n|---|---|---|")
    for case, answer, ok in results:
        print(f"| {case['id']} | {case['ask']} | {'pass' if ok else 'FAIL'} |")
    failed = [(c, a) for c, a, ok in results if not ok]
    print(f"\n{len(results) - len(failed)} of {len(results)} passed")
    for case, answer in failed:
        print(f"\n{case['id']}: expected {case['expect']}\n  got: {answer}")
    return len(failed) == 0


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
