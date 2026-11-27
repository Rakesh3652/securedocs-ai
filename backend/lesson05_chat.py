# lesson05_chat.py
# Chat with your documents in the terminal.

from rag.db import get_connection
from rag.pipeline import answer_question

conn = get_connection()

while True:
    question = input("\nYou: ").strip()
    if question.lower() in ("exit", "quit"):   # "in (a, b)" = matches either word
        break
    if not question:                           # user just pressed Enter? ask again
        continue

    result = answer_question(conn, question)   # the whole RAG pipeline

    print("\nSecureDocs AI:", result["answer"])

    # Show what each citation number points to.
    print("\nSources:")
    for i, s in enumerate(result["sources"], start=1):
        print(f"  [{i}] {s['source']}, page {s['page']}  (score {s['score']:.2f})")

conn.close()