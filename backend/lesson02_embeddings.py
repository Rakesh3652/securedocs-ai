from sentence_transformers import SentenceTransformer

# 1. Load a small, free embedding model (downloads ~90 MB the first time)
model = SentenceTransformer("all-MiniLM-L6-v2")

# 2. Our "documents"
sentences = [
    "Use parameterized queries to stop SQL injection.",
    "Never build SQL strings by joining user input.",
    "Enable two-factor authentication for all admin accounts.",
    "Passwords must be at least 12 characters long.",
    "The best biryani in Mumbai is found in Mohammed Ali Road.",
    "India won the cricket match by 5 wickets.",
]

# 3. Turn every sentence into a vector
vectors = model.encode(sentences, normalize_embeddings=True)
print("Shape:", vectors.shape)          # (6, 384) -> 6 sentences, 384 numbers each
print("First 5 numbers:", vectors[0][:5])

# 4. Turn the question into a vector with the SAME model
question = "How do I protect my app from SQL injection?"
q_vector = model.encode(question, normalize_embeddings=True)

# 5. Cosine similarity of the question with every sentence
scores = vectors @ q_vector

# 6. Print best matches first
print("\nQuestion:", question)
for score, text in sorted(zip(scores, sentences), reverse=True):
    print(f"{score:.3f}  {text}")