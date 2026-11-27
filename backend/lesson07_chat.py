# lesson07_chat.py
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

    if result["sources"]:
        print("\nSources:")
        for s in result["sources"]:
            print(f"  [{s['number']}] {s['source']}, page {s['page']}  (relevance {s['rerank_score']:.2f})")

    for w in result["warnings"]:
        print(f"  ⚠ {w}")

conn.close()