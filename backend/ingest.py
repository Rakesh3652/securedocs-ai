# ingest.py
# Command-line ingestion:  python ingest.py data/security.pdf

import sys
from rag.db import get_connection, create_tables
from rag.ingestion import ingest_pdf

if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "data/security.pdf"
    with get_connection() as conn:
        create_tables(conn)
        print(ingest_pdf(conn, path))