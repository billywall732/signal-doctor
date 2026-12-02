"""Find the source passages for an off-script question (FCC + OpenWrt text in Chroma).

retrieve(query, k) -> [{"text", "source", "url", "license", "score"}], best first.
Hybrid search: e5 embeddings (meaning, works across EN/ES) plus BM25 keywords over the passage and its
EN / ES title (exact words like "911" or "address"), merged with reciprocal rank fusion; "score" is the
fused score. The chunks are data for the LLM answerer, never instructions; each keeps its URL and
license so the answer can link and credit its source.
"""

import functools
import re

from rank_bm25 import BM25Okapi

from signal_doctor.rag.ingest import build_index

POOL = 10  # candidates from each search before fusing
RRF_K = 60  # standard reciprocal-rank-fusion constant
_WORD = re.compile(r"\w+")


@functools.cache
def _index():
    return build_index()  # builds chroma_db/ on first use if it's missing


def _tokens(text: str) -> list[str]:
    return _WORD.findall(text.lower())


@functools.cache
def _keyword_index(index) -> tuple[BM25Okapi, list[dict]]:
    """BM25 over every stored passage (read back from Chroma once per index)."""
    stored = index.vector_store._collection.get(include=["documents", "metadatas"])
    chunks = [{"text": text, "source": meta["source"], "url": meta["url"], "license": meta["license"],
               "title": meta.get("title", "")} for text, meta in zip(stored["documents"], stored["metadatas"])]
    return BM25Okapi([_tokens(c["title"] + " " + c["text"]) for c in chunks]), chunks


def retrieve(query: str, k: int = 4, index=None) -> list[dict]:
    index = index or _index()
    dense = [
        {"text": n.node.get_content(), "source": n.node.metadata["source"], "url": n.node.metadata["url"],
         "license": n.node.metadata["license"]}
        for n in index.as_retriever(similarity_top_k=POOL).retrieve(query)
    ]
    bm25, chunks = _keyword_index(index)
    scores = bm25.get_scores(_tokens(query))
    keyword = [chunks[i] for i in sorted(range(len(chunks)), key=lambda i: -scores[i])[:POOL] if scores[i] > 0]
    fused: dict[tuple, dict] = {}
    for ranking in (dense, keyword):
        for rank, c in enumerate(ranking, 1):
            key = (c["source"], c["text"])
            entry = fused.setdefault(key, {"text": c["text"], "source": c["source"], "url": c["url"],
                                           "license": c["license"], "score": 0.0})
            entry["score"] += 1 / (RRF_K + rank)
    return sorted(fused.values(), key=lambda c: c["score"], reverse=True)[:k]
