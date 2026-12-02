"""Find the source passages for an off-script question (FCC + OpenWrt text in Chroma).

retrieve(query, k) -> [{"text", "source", "url", "license", "score"}], best first.
The chunks are data for the LLM answerer, never instructions; each keeps its URL and license so the
answer can link and credit its source.
"""

import functools

from signal_doctor.rag.ingest import build_index


@functools.cache
def _index():
    return build_index()  # builds chroma_db/ on first use if it's missing


def retrieve(query: str, k: int = 4, index=None) -> list[dict]:
    # shortcut: no language or area filter (only 7 pages, e5 matches Spanish questions to English text);
    # add metadata filters if the source list grows.
    nodes = (index or _index()).as_retriever(similarity_top_k=k).retrieve(query)
    return [
        {
            "text": n.node.get_content(),
            "source": n.node.metadata["source"],
            "url": n.node.metadata["url"],
            "license": n.node.metadata["license"],
            "score": n.score,
        }
        for n in nodes
    ]
