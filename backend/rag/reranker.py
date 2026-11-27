# reranker.py
# Job of this file: re-score candidates with a cross-encoder and keep the best ones.

import numpy as np                              # math on whole lists of numbers at once
from sentence_transformers import CrossEncoder  # the cross-encoder model class

# A small re-ranker trained on MS MARCO, a huge dataset of real search questions and correct passages.
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

_reranker = None   # lazy loading, same trick as embedder.py


def get_reranker() -> CrossEncoder:
    global _reranker
    if _reranker is None:
        _reranker = CrossEncoder(RERANK_MODEL)
    return _reranker


def rerank(queries, chunks: list[dict], top_n: int = 5) -> list[dict]:
    """
    Score every chunk against EVERY query and keep each chunk's BEST score.
    'queries' can be one question (text) or a list of queries.
    """
    if not chunks:
        return []

    if isinstance(queries, str):   # old code passes a single question: wrap it in a list
        queries = [queries]

    # Every (query, chunk) combination: 2 queries x 20 chunks = 40 pairs.
    pairs = [(q, c["text"]) for q in queries for c in chunks]

    raw = np.asarray(get_reranker().predict(pairs), dtype=float)
    scores = 1 / (1 + np.exp(-raw)) if (raw.min() < 0 or raw.max() > 1) else raw

    # Turn the flat list of scores into a grid: one row per query, one column per chunk.
    # Then take the highest score in each column = each chunk's best match with ANY query.
    best = scores.reshape(len(queries), len(chunks)).max(axis=0)

    for c, s in zip(chunks, best):
        c["rerank_score"] = float(s)

    return sorted(chunks, key=lambda c: c["rerank_score"], reverse=True)[:top_n]