"""Index data/sources/text/ into Chroma with LlamaIndex (e5-small embeddings).

The index is built at startup if missing and never committed (chroma_db/ is gitignored).

    python -m signal_doctor.rag.ingest            # build if missing
    python -m signal_doctor.rag.ingest --rebuild  # rebuild from scratch
"""

import functools
import sys
from pathlib import Path

import chromadb
from llama_index.core import Document, StorageContext, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.vector_stores.chroma import ChromaVectorStore

ROOT = Path(__file__).resolve().parents[2]
TEXT_DIR = ROOT / "data" / "sources" / "text"
DB_DIR = ROOT / "chroma_db"
COLLECTION = "sources"
EMBED_MODEL = "intfloat/multilingual-e5-small"
CHUNK_TOKENS, OVERLAP = 300, 40  # well under e5-small's 512-token limit


@functools.cache  # one e5-small in memory, shared by the index, the retriever and the router
def embed_model():
    from llama_index.embeddings.huggingface import HuggingFaceEmbedding  # heavy import, only when needed

    return HuggingFaceEmbedding(model_name=EMBED_MODEL, query_instruction="query: ", text_instruction="passage: ")


def load_documents(text_dir: Path = TEXT_DIR) -> list[Document]:
    """One Document per text file; the 'Key: value' header lines become metadata."""
    docs = []
    for path in sorted(text_dir.glob("*.txt")):
        head, _, body = path.read_text(encoding="utf-8").partition("\n\n")
        meta = dict(line.split(": ", 1) for line in head.splitlines())
        metadata = {"file": path.name, "source": meta["Ids"], "url": meta["Source"],
                    "license": meta["License"], "lang": meta["Lang"], "title": meta.get("Title", path.stem)}
        docs.append(Document(text=body.strip(), metadata=metadata,
                             # embed "title: ..." + the passage, so a "Wi-Fi calling" question finds the VoIP page
                             excluded_embed_metadata_keys=[k for k in metadata if k != "title"],
                             excluded_llm_metadata_keys=list(metadata)))
    return docs


def build_index(rebuild: bool = False, db_dir: Path = DB_DIR, text_dir: Path = TEXT_DIR, embed=None):
    """Return the VectorStoreIndex, building it only if the collection is empty (or rebuild=True)."""
    embed = embed or embed_model()
    client = chromadb.PersistentClient(path=str(db_dir))
    if rebuild and COLLECTION in [c.name for c in client.list_collections()]:
        client.delete_collection(COLLECTION)
    collection = client.get_or_create_collection(COLLECTION)
    store = ChromaVectorStore(chroma_collection=collection)
    if collection.count():
        return VectorStoreIndex.from_vector_store(store, embed_model=embed)
    docs = load_documents(text_dir)
    if not docs:
        raise FileNotFoundError(f"no source text in {text_dir}; run scripts/fetch_sources.py")
    nodes = SentenceSplitter(chunk_size=CHUNK_TOKENS, chunk_overlap=OVERLAP).get_nodes_from_documents(docs)
    storage = StorageContext.from_defaults(vector_store=store)
    return VectorStoreIndex(nodes, storage_context=storage, embed_model=embed)


if __name__ == "__main__":
    index = build_index(rebuild="--rebuild" in sys.argv)
    print(f"{index.vector_store._collection.count()} chunks in {DB_DIR}")
