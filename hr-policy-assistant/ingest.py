"""Load the handbook into Postgres (pgvector). Run once, and again whenever the handbook changes.

Reads every .pdf, .md and .txt file in handbook/.
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_postgres import PGVector
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from sqlalchemy import create_engine

from main import COLLECTION_NAME

load_dotenv()
DOCS_DIR = Path(__file__).with_name("handbook")


def load_documents():
    docs = []
    for path in sorted(DOCS_DIR.iterdir()):
        if path.suffix.lower() == ".pdf":
            for number, page in enumerate(PdfReader(path).pages, 1):
                docs.append(Document(page_content=page.extract_text() or "", metadata={"source": path.name, "page": number}))
        elif path.suffix.lower() in (".md", ".txt"):
            docs.append(Document(page_content=path.read_text(encoding="utf-8"), metadata={"source": path.name}))
        else:
            continue
        print(f"Loaded {path.name}")
    return docs


def ingest():
    docs = load_documents()
    if not docs:
        raise SystemExit(f"No .pdf, .md or .txt files in {DOCS_DIR}")

    # Split on section headings first, so a chunk rarely mixes two policies.
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000, chunk_overlap=200, separators=["\n## ", "\n\n", "\n", " ", ""]
    )
    chunks = splitter.split_documents(docs)
    print(f"{len(chunks)} chunks")

    connection = os.environ["POSTGRES_CONNECTION_STRING"]
    try:
        with create_engine(connection).connect():
            pass
    except Exception as e:
        raise SystemExit(f"Cannot reach Postgres ({type(e).__name__}). Is it running? docker compose up -d")

    PGVector.from_documents(
        documents=chunks,
        embedding=OpenAIEmbeddings(),
        collection_name=COLLECTION_NAME,
        connection=connection,
        pre_delete_collection=True,  # re-running replaces the old handbook instead of duplicating it
        use_jsonb=True,
    )
    print("Ingestion complete")


if __name__ == "__main__":
    ingest()
