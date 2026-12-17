"""Build the Chroma vector store from the curated knowledge base.

Run once (and whenever the knowledge/ docs change):

    cd backend
    python -m app.rag.ingest

Pipeline (all LangChain): load .md files -> split into chunks -> embed with a
local sentence-transformers model (free, offline, no API quota) -> persist to
Chroma on disk. The crew's `knowledge_base` tool then retrieves from this store.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

KNOWLEDGE_DIR = Path(__file__).resolve().parent / "knowledge"
DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_EMBEDDING_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"


def _resolve_ingest_config() -> tuple[str, str, dict[str, str]]:
    """Read RAG settings from app.config when present, or fall back to defaults.

    Allowing `python -m app.rag.ingest` to run before `app/config.py` is copied
    lets `backend/Dockerfile` cache the Chroma vector store across ordinary
    application and config edits unless `app/rag/` itself changes.
    """
    try:
        from ..config import get_settings
    except ModuleNotFoundError as exc:
        if exc.name not in {"app.config", "config"}:
            raise
        chroma_dir = os.environ.get("CHROMA_DIR") or str(
            Path(__file__).resolve().parent / "chroma_store"
        )
        embedding_model = os.environ.get("EMBEDDING_MODEL") or DEFAULT_EMBEDDING_MODEL
        revision = os.environ.get("EMBEDDING_REVISION")
        if revision is None and embedding_model == DEFAULT_EMBEDDING_MODEL:
            revision = DEFAULT_EMBEDDING_REVISION
        kwargs: dict[str, str] = {"device": "cpu"}
        if revision:
            kwargs["revision"] = revision
        return chroma_dir, embedding_model, kwargs

    settings = get_settings()
    return settings.chroma_dir, settings.embedding_model, settings.embedding_model_kwargs


def load_documents():
    from langchain_community.document_loaders import TextLoader

    docs = []
    for path in sorted(KNOWLEDGE_DIR.glob("*.md")):
        loaded = TextLoader(str(path), encoding="utf-8").load()
        for d in loaded:
            d.metadata["source"] = path.stem  # e.g. "tokyo", "budgeting"
        docs.extend(loaded)
    return docs


def main() -> None:
    chroma_dir, embedding_model, embedding_model_kwargs = _resolve_ingest_config()
    from langchain_chroma import Chroma
    from langchain_huggingface import HuggingFaceEmbeddings
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    docs = load_documents()
    if not docs:
        raise SystemExit(f"No .md documents found in {KNOWLEDGE_DIR}")

    splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=100)
    chunks = splitter.split_documents(docs)
    print(f"Loaded {len(docs)} documents -> {len(chunks)} chunks")

    # Rebuild from scratch for a clean, reproducible store.
    chroma_path = Path(chroma_dir)
    if chroma_path.exists():
        shutil.rmtree(chroma_path)

    print(f"Embedding with {embedding_model} (first run downloads the model)...")
    # Same device pin as crew/tools.py::_get_retriever — keeps ingest and
    # runtime retrieval on identical hardware paths (CPU), and sidesteps
    # PyTorch MPS's thread-safety issues on Apple Silicon dev machines.
    embeddings = HuggingFaceEmbeddings(model_name=embedding_model, model_kwargs=embedding_model_kwargs)
    Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        collection_name="travel_kb",
        persist_directory=chroma_dir,
    )
    print(f"Vector store written to {chroma_dir}")


if __name__ == "__main__":
    main()
