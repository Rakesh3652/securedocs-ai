# hybrid.py
# Job of this file: run vector search AND keyword search, then merge them with RRF.

from rag.db import search, keyword_search
from rag.embedder import embed_query

RRF_K = 60        # the standard RRF constant (from the original research paper on RRF)
CANDIDATES = 20   # how many results each search returns, and how many we keep after merging


def reciprocal_rank_fusion(result_lists: list[list[dict]], k: int = RRF_K) -> list[dict]:
    """Merge several ranked lists into one. Chunks found high up in MANY lists win."""

    fused = {}   # chunk id -> chunk info + its running RRF score

    for results in result_lists:                           # first the vector list, then the keyword list
        for rank, chunk in enumerate(results, start=1):    # rank 1 = top result
            cid = chunk["id"]

            if cid not in fused:   # first time we see this chunk: create its entry with score 0
                fused[cid] = {
                    "id": cid,
                    "source": chunk["source"],
                    "page": chunk["page"],
                    "text": chunk["text"],
                    "rrf_score": 0.0,
                }
                # We don't copy the old "score": vector and keyword scores mean different things.

            fused[cid]["rrf_score"] += 1 / (k + rank)      # add this list's vote

    # Sort all chunks by RRF score, highest first.
    return sorted(fused.values(), key=lambda c: c["rrf_score"], reverse=True)


def hybrid_search(conn, question: str, q_vector, k: int = CANDIDATES) -> list[dict]:
    """Vector search + keyword search, merged. Returns the top k candidates."""
    vector_results = search(conn, q_vector, k=k)           # by meaning
    keyword_results = keyword_search(conn, question, k=k)  # by exact words (needs the TEXT, not the vector)
    fused = reciprocal_rank_fusion([vector_results, keyword_results])
    return fused[:k]

def multi_query_search(conn, queries: list[str], k_per_query: int = CANDIDATES,
                       k_total: int = CANDIDATES) -> list[dict]:
    """
    Run vector + keyword search for EVERY query, then merge ALL the result lists with RRF.
    4 queries -> 8 ranked lists -> 1 merged list.
    """
    result_lists = []
    for q in queries:
        q_vector = embed_query(q)                                     # each query gets its own vector
        result_lists.append(search(conn, q_vector, k=k_per_query))    # meaning search
        result_lists.append(keyword_search(conn, q, k=k_per_query))   # keyword search

    fused = reciprocal_rank_fusion(result_lists)   # RRF already handles any number of lists
    return fused[:k_total]