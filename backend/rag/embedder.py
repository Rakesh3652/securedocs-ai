# embedder.py
# Job of this file: turn text into vectors. Every other file asks this one for embeddings,
# so if we ever change the model, we change it in ONE place only.

from sentence_transformers import SentenceTransformer   # the embedding library from lesson 2

MODEL_NAME = "all-MiniLM-L6-v2"   # which model to use (CAPITAL names = constants, values we never change)
EMBEDDING_DIM = 384               # how many numbers this model outputs per text; the DB column must match

_model = None                     # starts empty; the model is loaded the first time someone needs it


def get_model() -> SentenceTransformer:
    """Return the model, loading it only the first time (this trick is called 'lazy loading')."""
    global _model                 # "global" = we want to change the _model variable defined OUTSIDE this function
    if _model is None:            # not loaded yet?
        _model = SentenceTransformer(MODEL_NAME)   # load it now (slow, takes a few seconds)
    return _model                 # every later call skips loading and returns the same model instantly


def embed_texts(texts: list[str]):
    """Embed many texts at once (used when storing documents)."""
    # normalize_embeddings=True makes every vector length 1, needed for correct cosine scores
    return get_model().encode(texts, normalize_embeddings=True, show_progress_bar=True)


def embed_query(question: str):
    """Embed one question (used when searching). Must use the SAME model as embed_texts."""
    return get_model().encode(question, normalize_embeddings=True)