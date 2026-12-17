"""API checks with a stand-in chain, so no API key or database is needed. Run: python test_app.py"""
from fastapi.testclient import TestClient

import main


class FakeChain:
    def __init__(self, fail=False):
        self.fail, self.calls = fail, []

    def invoke(self, inputs, config):
        if self.fail:
            raise RuntimeError("could not connect to postgresql://postgres:secret@db:5432")
        self.calls.append((inputs["input"], config["configurable"]["session_id"]))
        return {"answer": "You get 20 days of annual leave (Section 2, Annual leave)."}


def client_with(chain):
    main.get_chain = lambda: chain
    return TestClient(main.app)


def test_chat_passes_question_and_session():
    chain = FakeChain()
    res = client_with(chain).post("/chat", json={"query": "How much leave do I get?", "session_id": "abc"})
    assert res.status_code == 200 and "Section 2" in res.json()["answer"]
    assert chain.calls == [("How much leave do I get?", "abc")]


def test_errors_do_not_leak_details():
    res = client_with(FakeChain(fail=True)).post("/chat", json={"query": "Hi", "session_id": "abc"})
    assert res.status_code == 502
    assert "secret" not in res.text and "postgresql" not in res.text


def test_input_limits():
    client = client_with(FakeChain())
    assert client.post("/chat", json={"query": "", "session_id": "abc"}).status_code == 422
    assert client.post("/chat", json={"query": "x" * 2001, "session_id": "abc"}).status_code == 422
    assert client.post("/chat", json={"query": "Hi"}).status_code == 422  # session_id is required


def test_page_and_health():
    client = client_with(FakeChain())
    assert "HR Companion" in client.get("/").text
    assert client.get("/health").json() == {"status": "ok"}


def test_prompt_keeps_answers_to_the_handbook():
    assert "Answer only from the handbook" in main.ANSWER_PROMPT
    assert "{context}" in main.ANSWER_PROMPT


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("All checks passed.")
