# lesson03_chunking.py
# Test script: load a real PDF -> chunk it -> embed the chunks -> search with a question.

import json                                            # to save chunks into a .json file (reused in lesson 4)
from sentence_transformers import SentenceTransformer  # the embedding model from lesson 2

# "from rag.loader import load_pdf" means: from the file rag/loader.py, bring in the function load_pdf
from rag.loader import load_pdf
from rag.chunker import chunk_pages

PDF_PATH = "data/security.pdf"   # the PDF you downloaded

# ---------- 1. LOAD ----------
pages = load_pdf(PDF_PATH)                      # list of {"text", "page", "source"}
print(f"Loaded {len(pages)} pages with text")

# ---------- 2. CHUNK ----------
chunks = chunk_pages(pages, chunk_size=800, overlap=150)
print(f"Created {len(chunks)} chunks")

# Average chunk length: add up every chunk's length, divide by how many chunks.
avg = sum(len(c["text"]) for c in chunks) / len(chunks)
print(f"Average chunk length: {avg:.0f} characters")   # :.0f = show with 0 decimal places

# Look at 2 chunks so you can see what they really contain.
for c in chunks[:2]:                                    # [:2] = first 2 items
    print("\n--- ", c["id"], "---")
    print(c["text"][:300], "...")                       # show only the first 300 characters

# Save chunks to a file so lesson 4 can put them in the database.
with open("data/chunks.json", "w", encoding="utf-8") as f:
    json.dump(chunks, f, indent=2, ensure_ascii=False)  # indent=2 makes the file easy to read
print("\nSaved chunks to data/chunks.json")

# ---------- 3. EMBED ----------
model = SentenceTransformer("all-MiniLM-L6-v2")         # same model as lesson 2

texts = [c["text"] for c in chunks]                     # pull out only the text from each chunk

# Turn every chunk into a 384-number vector.
# show_progress_bar=True shows a loading bar, since this can take a few seconds.
vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=True)

# ---------- 4. SEARCH ----------
question = "How can I prevent injection attacks?"     # change this to match your PDF's topic!
q_vector = model.encode(question, normalize_embeddings=True)

# Cosine similarity of the question with EVERY chunk at once (dot product, see glossary).
scores = vectors @ q_vector

# argsort() gives positions sorted from smallest score to biggest.
# [::-1] reverses it (biggest first), [:3] keeps the top 3. This is "top-k" with k = 3.
top_k = scores.argsort()[::-1][:3]

print(f"\nQuestion: {question}\n")
for rank, i in enumerate(top_k, start=1):
    c = chunks[i]
    print(f"#{rank}  score={scores[i]:.3f}  ({c['source']}, page {c['page']})")
    print("   ", c["text"][:200].replace("\n", " "), "...\n")