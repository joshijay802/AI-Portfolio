import os
import glob
from dotenv import load_dotenv
from langchain_community.document_loaders import PyPDFLoader, TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings
from langchain_postgres import PGVector
from sqlalchemy import create_engine

# Load environment variables
load_dotenv()

# Configuration
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
CONNECTION_STRING = os.getenv("POSTGRES_CONNECTION_STRING")
COLLECTION_NAME = "company_policies"
DOCS_DIR = "Company Policy"

def load_documents():
    documents = []
    
    # Check if directory exists
    if not os.path.exists(DOCS_DIR):
        os.makedirs(DOCS_DIR)
        print(f"Created directory {DOCS_DIR}. Please add your policy documents there.")
        return []

    # Load PDFs
    pdf_files = glob.glob(os.path.join(DOCS_DIR, "*.pdf"))
    for file_path in pdf_files:
        print(f"Loading {file_path}...")
        loader = PyPDFLoader(file_path)
        documents.extend(loader.load())

    # Load Text files
    txt_files = glob.glob(os.path.join(DOCS_DIR, "*.txt"))
    for file_path in txt_files:
        print(f"Loading {file_path}...")
        loader = TextLoader(file_path)
        documents.extend(loader.load())

    return documents

def ingest_data():
    docs = load_documents()
    if not docs:
        print("No documents found to ingest.")
        return

    print(f"Loaded {len(docs)} document pages.")

    # Split documents into chunks
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200
    )
    splits = text_splitter.split_documents(docs)
    print(f"Created {len(splits)} chunks.")

    # Initialize Embeddings
    embeddings = OpenAIEmbeddings(api_key=OPENAI_API_KEY)

    # Store in pgvector
    print("Storing embeddings in pgvector...")
    
    # Check if we can connect to the DB first
    try:
        engine = create_engine(CONNECTION_STRING)
        with engine.connect() as conn:
            pass
    except Exception as e:
        print(f"Error connecting to database: {e}")
        print("Make sure your Docker container is running: docker-compose up -d")
        return

    PGVector.from_documents(
        embedding=embeddings,
        documents=splits,
        collection_name=COLLECTION_NAME,
        connection=CONNECTION_STRING,
        pre_delete_collection=True # Optional: clears previous data in this collection
    )
    print("Ingestion complete!")

if __name__ == "__main__":
    ingest_data()
