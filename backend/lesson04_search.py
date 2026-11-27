# lesson04_search.py
# Phase 2 of RAG (query): only the QUESTION is embedded. The documents are already in the database.

from rag.embedder import embed_query
from rag.db import get_connection, search

conn = get_connection()          # connect once, reuse for every question

while True:                      # keep asking questions until the user types "exit"
    question = input("\nAsk a question (or 'exit'): ").strip()   # input() waits for you to type
    if question.lower() == "exit":                               # .lower() so "EXIT" also works
        break                                                    # leave the loop

    q_vector = embed_query(question)           # embed only the question (fast, one sentence)
    results = search(conn, q_vector, k=3)      # top-3 closest chunks from Postgres

    for rank, r in enumerate(results, start=1):
        print(f"#{rank}  score={r['score']:.3f}  ({r['source']}, page {r['page']})")
        print("   ", r["text"][:200].replace("\n", " "), "...")

conn.close()