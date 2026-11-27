# lesson08c_a9_debug.py
# Where is A9 in the database, and was it sent to the LLM for the list question?

from rag.db import get_connection
from rag.pipeline import retrieve_context

conn = get_connection()

# ---------- 1. Every chunk in the database that mentions A9 ----------
rows = conn.execute(
    "SELECT id, page FROM chunks WHERE content ILIKE %s ORDER BY page",
    ("%A9%",),   # % = "any text", so this means "contains A9 anywhere"
).fetchall()

print("Chunks in the DATABASE that mention A9:")
for chunk_id, page in rows:               # each row is a tuple (id, page); we unpack it into two names
    print(f"  {chunk_id}  (page {page})")

# ---------- 2. The chunks actually sent to the LLM for the list question ----------
chunks, warnings = retrieve_context(conn, "what are owasp tp 10")

print(f"\nChunks SENT TO THE LLM ({len(chunks)}):")
for c in chunks:
    marker = "  <-- contains A9" if "A9" in c["text"] else ""
    print(f"  {c['id']:<28} score={c['rerank_score']:.3f}{marker}")

conn.close()