"""HR policy assistant: a chat API that answers from the employee handbook only.

Run: python main.py, then open http://127.0.0.1:8000
"""
import logging
import os
from functools import cache
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

load_dotenv()
log = logging.getLogger("hr-assistant")

COLLECTION_NAME = "company_policies"
MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")
TOP_K = 6

CONTEXTUALIZE_PROMPT = """Given the chat history and the latest question, which may refer to earlier \
messages, rewrite it as a standalone question that makes sense without the history. \
Do not answer it. If it already stands alone, return it unchanged."""

ANSWER_PROMPT = """You are HR Companion, a friendly assistant that answers employees' questions \
about company policy.

Rules:
1. Answer only from the handbook passages below. Do not use outside knowledge and do not guess.
2. Name the handbook section you used, for example "(Section 2, Annual leave)".
3. If the passages do not answer the question, say that the handbook does not cover it and \
suggest contacting HR through the HR portal. Never invent a number, date or rule.
4. Keep answers short and plain. If the rule differs for interns, part-time staff or managers, say so.

Handbook passages:
{context}
"""

app = FastAPI(title="HR policy assistant")
_sessions = {}  # ponytail: in-memory chat history, lost on restart; move to Postgres if this runs as more than one process


@cache
def get_chain():
    """Build the retrieval chain on first use, so importing this module needs no database or API key."""
    from langchain_classic.chains import create_history_aware_retriever, create_retrieval_chain
    from langchain_classic.chains.combine_documents import create_stuff_documents_chain
    from langchain_core.chat_history import InMemoryChatMessageHistory
    from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
    from langchain_core.runnables.history import RunnableWithMessageHistory
    from langchain_openai import ChatOpenAI, OpenAIEmbeddings
    from langchain_postgres import PGVector

    store = PGVector(
        embeddings=OpenAIEmbeddings(),
        collection_name=COLLECTION_NAME,
        connection=os.environ["POSTGRES_CONNECTION_STRING"],
        use_jsonb=True,
    )
    llm = ChatOpenAI(model=MODEL, temperature=0)

    def prompt(system):
        return ChatPromptTemplate.from_messages(
            [("system", system), MessagesPlaceholder("chat_history"), ("human", "{input}")]
        )

    retriever = create_history_aware_retriever(
        llm, store.as_retriever(search_kwargs={"k": TOP_K}), prompt(CONTEXTUALIZE_PROMPT)
    )
    rag = create_retrieval_chain(retriever, create_stuff_documents_chain(llm, prompt(ANSWER_PROMPT)))
    return RunnableWithMessageHistory(
        rag,
        lambda session_id: _sessions.setdefault(session_id, InMemoryChatMessageHistory()),
        input_messages_key="input",
        history_messages_key="chat_history",
        output_messages_key="answer",
    )


class ChatRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    session_id: str = Field(min_length=1, max_length=100)


class ChatResponse(BaseModel):
    answer: str


@app.get("/")
def page():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    try:
        result = get_chain().invoke(
            {"input": request.query},
            config={"configurable": {"session_id": request.session_id}},
        )
    except Exception:
        # The details can include connection strings or provider errors, so they stay in the server log.
        log.exception("Chat failed")
        raise HTTPException(status_code=502, detail="The assistant could not answer right now. Please try again.")
    return ChatResponse(answer=result["answer"])


@app.get("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8000")))
