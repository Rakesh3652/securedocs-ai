# lesson07_compare.py
# Compare: vector only vs keyword only vs hybrid + re-rank, for the same questions.

from rag.db import get_connection, create_tables, search, keyword_search
from rag.embedder import embed_query
from rag.hybrid import hybrid_search
from rag.reranker import rerank

QUESTIONS = [
    "what is owasp",
    "A3:2017",
    "How do I prevent injection attacks?",
    "What is the capital of France?",
]

conn = get_connection()
create_tables(conn)   # adds the new keyword column + index to your existing table (safe to re-run)


def show(title: str, chunks: list[dict], score_key: str):
    """Print the top 3 chunks of one method."""
    print(f"  {title}")
    if not chunks:
        print("    (no results)")
    for c in chunks[:3]:
        preview = c["text"][:80].replace("\n", " ")       # first 80 characters on one line
        print(f"    p{c['page']:<3} {c[score_key]:.3f}  {preview}...")
        # {c['page']:<3} = print the page number left-aligned in 3 spaces, so columns line up


for q in QUESTIONS:
    print("\n" + "=" * 80)
    print("Q:", q)
    print("=" * 80)

    q_vector = embed_query(q)
    show("VECTOR ONLY (cosine)", search(conn, q_vector, k=3), "score")
    show("KEYWORD ONLY (ts_rank)", keyword_search(conn, q, k=3), "score")

    candidates = hybrid_search(conn, q, q_vector, k=20)
    show("HYBRID + RERANK (0..1)", rerank(q, candidates, top_n=3), "rerank_score")

conn.close()