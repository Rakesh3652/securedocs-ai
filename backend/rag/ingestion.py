# ingestion.py
# Job of this file: turn one PDF into stored chunks. Used by ingest.py AND the upload endpoint.

from rag.loader import load_pdf
from rag.chunker import chunk_pages
from rag.embedder import embed_texts
from rag.db import insert_chunks, delete_document


def ingest_pdf(conn, pdf_path: str) -> dict:
    """Load, chunk, embed, and store one PDF. Returns a small summary."""

    pages = load_pdf(pdf_path)
    chunks = chunk_pages(pages)

    if not chunks:
        # A scanned PDF is just pictures of text: pypdf finds no text, so we can't search it.
        # "raise ValueError" stops here; the API turns this into a clear error for the user.
        raise ValueError("No readable text found in this PDF. It may be a scanned image.")

    vectors = embed_texts([c["text"] for c in chunks])
    source = chunks[0]["source"]   # every chunk has the same source (this file's name)

    # A transaction = "do ALL of these steps, or NONE of them".
    # If inserting fails halfway, the delete is undone too, so we never lose the old version.
    with conn.transaction():
        delete_document(conn, source)          # remove the OLD version of this file (if any)
        insert_chunks(conn, chunks, vectors)   # insert the new version

    return {"source": source, "pages": len(pages), "chunks": len(chunks)}