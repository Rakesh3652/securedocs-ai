# lesson06_chat.py
# Chat with guardrails: shows the answer, the cited sources, and any warnings.

from rag.db import get_connection
from rag.pipeline import answer_question

conn = get_connection()

while True:
    question = input("\nYou: ").strip()
    if question.lower() in ("exit", "quit"):
        break
    if not question:
        continue

    result = answer_question(conn, question)

    print("\nSecureDocs AI:", result["answer"])

    if result["sources"]:                       # only print the header if there are sources
        print("\nSources:")
        for s in result["sources"]:
            print(f"  [{s['number']}] {s['source']}, page {s['page']}  (score {s['score']:.2f})")

    for w in result["warnings"]:                # print each warning (loop does nothing if the list is empty)
        print(f"  ⚠ {w}")

conn.close()