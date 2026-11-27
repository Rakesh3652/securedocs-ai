# lesson08b_rewrite_test.py
# Show the rewritten queries, the retrieved pages, and the final answer.

from rag.db import get_connection
from rag.query_rewriter import rewrite_query
from rag.pipeline import retrieve_context, answer_question

QUESTIONS = [
    "what are owasp tp 10",                  # list question + typo
    "how to stop xss",                       # normal question + short form
    "What is the capital of France?",        # must still be refused
]

conn = get_connection()

for q in QUESTIONS:
    print("\n" + "=" * 80)
    print("Q:", q)

    plan = rewrite_query(q)
    print("Is list question:", plan["is_list_question"])
    for i, sq in enumerate(plan["search_queries"], start=1):
        print(f"  Search query {i}: {sq}")

    chunks, warnings = retrieve_context(conn, q)
    # sorted(set(...)) = the unique page numbers, in order
    pages = sorted(set(c["page"] for c in chunks))
    print(f"Retrieved {len(chunks)} chunks from pages: {pages}")

    result = answer_question(conn, q)
    print("\nANSWER:\n" + result["answer"])
    for w in result["warnings"]:
        print(f"  ⚠ {w}")

conn.close()