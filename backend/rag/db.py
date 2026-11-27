# db.py
# Job of this file: connect to Postgres, create the table, insert chunks, and search them.

import psycopg                                  # library to talk to PostgreSQL
from pgvector.psycopg import register_vector    # teaches psycopg to send/receive vectors
from rag.embedder import EMBEDDING_DIM          # 384, so the table column size always matches the model
from psycopg_pool import ConnectionPool   # keeps a set of open connections ready to reuse

# Connection string format: postgresql://USER:PASSWORD@HOST:PORT/DATABASE
# These values match docker-compose.yml. localhost = "this computer". 5433 = the door we opened.
import os
from dotenv import load_dotenv

load_dotenv()   # makes DATABASE_URL from .env available (Docker Compose sets it directly instead)

# Default = your local Docker database. In Docker Compose, DATABASE_URL points at the "db" container.
DB_URL = os.getenv("DATABASE_URL", "postgresql://securedocs:securedocs@localhost:5433/securedocs")


def get_connection():
    """Open a connection to the database and prepare it for vectors."""

    # autocommit=True: every command is saved immediately (no need to call conn.commit())
    conn = psycopg.connect(DB_URL, autocommit=True)

    # Turn on the pgvector extension inside this database.
    # IF NOT EXISTS = don't throw an error if it's already on.
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # Tell psycopg about the VECTOR type, so numpy arrays go in and come out correctly.
    # Must come AFTER the extension exists.
    register_vector(conn)

    return conn


def create_tables(conn):
    """Create the chunks table, its vector index, and its keyword index (safe to run many times)."""

    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS chunks (
            id          TEXT PRIMARY KEY,
            source      TEXT NOT NULL,
            page        INTEGER NOT NULL,
            chunk_index INTEGER NOT NULL,
            content     TEXT NOT NULL,
            embedding   VECTOR({EMBEDDING_DIM}) NOT NULL
        )
    """)

    # Vector index (from lesson 4), for meaning search.
    conn.execute("""
        CREATE INDEX IF NOT EXISTS chunks_embedding_idx
        ON chunks USING hnsw (embedding vector_cosine_ops)
    """)

    # NEW: a column holding each chunk's keywords, calculated automatically by Postgres.
    # Works on your existing table too: Postgres fills it in for the rows already there.
    conn.execute("""
        ALTER TABLE chunks
        ADD COLUMN IF NOT EXISTS content_tsv TSVECTOR
        GENERATED ALWAYS AS (to_tsvector('english', content)) STORED
    """)

    # NEW: a GIN index on that column, so keyword lookups are fast.
    conn.execute("""
        CREATE INDEX IF NOT EXISTS chunks_tsv_idx
        ON chunks USING gin (content_tsv)
    """)

def insert_chunks(conn, chunks: list[dict], vectors):
    """Save chunks and their vectors into the table."""

    # zip(chunks, vectors) pairs chunk 1 with vector 1, chunk 2 with vector 2, and so on.
    # Each pair becomes a tuple (a fixed list) in the same order as the INSERT columns below.
    rows = [
        (c["id"], c["source"], c["page"], c["chunk_index"], c["text"], v)
        for c, v in zip(chunks, vectors)
    ]

    # A cursor is the object that actually runs SQL and holds results.
    # "with ... as cur:" closes the cursor automatically when the block ends.
    with conn.cursor() as cur:
        # executemany = run this same INSERT once for EVERY tuple in rows.
        cur.executemany("""
            INSERT INTO chunks (id, source, page, chunk_index, content, embedding)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE
            SET content = EXCLUDED.content,
                embedding = EXCLUDED.embedding
        """, rows)


def search(conn, query_vector, k: int = 5) -> list[dict]:
    """Return the k chunks whose embeddings are closest to the question's embedding."""

    rows = conn.execute("""
        SELECT id, source, page, content,
               1 - (embedding <=> %s) AS score
        FROM chunks
        ORDER BY embedding <=> %s
        LIMIT %s
    """, (query_vector, query_vector, k)).fetchall()
    # The tuple fills the three %s in order. fetchall() returns every result row as a list of tuples.

    # Turn each row tuple into a dictionary with clear names (easier to use than r[0], r[1]...).
    return [
        {"id": r[0], "source": r[1], "page": r[2], "text": r[3], "score": float(r[4])}
        for r in rows
    ]

def keyword_search(conn, question: str, k: int = 20) -> list[dict]:
    """Full-text keyword search: chunks containing the question's words, best matches first."""

    rows = conn.execute("""
        WITH q AS (
            SELECT replace(websearch_to_tsquery('english', %s)::text, ' & ', ' | ')::tsquery AS query
        )
        SELECT c.id, c.source, c.page, c.content,
               ts_rank_cd(c.content_tsv, q.query) AS score
        FROM chunks AS c, q
        WHERE c.content_tsv @@ q.query
        ORDER BY score DESC
        LIMIT %s
    """, (question, k)).fetchall()

    return [
        {"id": r[0], "source": r[1], "page": r[2], "text": r[3], "score": float(r[4])}
        for r in rows
    ]


def count_chunks(conn) -> int:
    """How many chunks are stored? fetchone() gets one row; [0] takes its first column."""
    return conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]

# ---------------- Connection pool (used by the web API) ----------------

# "ConnectionPool | None" = this variable holds either a pool or nothing. Starts as nothing.
pool: ConnectionPool | None = None


def init_pool():
    """Run once when the server starts: prepare the database, then open the pool."""
    global pool

    # Use one normal connection to turn on pgvector and create tables/indexes.
    # "with ... as conn:" closes this connection automatically at the end of the block.
    with get_connection() as conn:
        create_tables(conn)

    pool = ConnectionPool(
        DB_URL,
        min_size=1,                     # always keep at least 1 connection open
        max_size=10,                    # never open more than 10 (protects the database)
        kwargs={"autocommit": True},    # settings passed to every connection the pool creates
        configure=register_vector,      # run register_vector on each new connection, so vectors work
        open=True,                      # open the pool right now
    )


def close_pool():
    """Run once when the server stops."""
    if pool is not None:
        pool.close()


# ---------------- Document management ----------------

def delete_document(conn, source: str) -> int:
    """Delete every chunk of one document. Returns how many chunks were removed."""
    cur = conn.execute("DELETE FROM chunks WHERE source = %s", (source,))
    return cur.rowcount   # rowcount = how many rows the last command affected


def list_documents(conn) -> list[dict]:
    """One row per document: its name, number of chunks, and highest page number."""
    rows = conn.execute("""
        SELECT source, COUNT(*) AS chunks, MAX(page) AS pages
        FROM chunks
        GROUP BY source
        ORDER BY source
    """).fetchall()
    return [{"source": r[0], "chunks": r[1], "pages": r[2]} for r in rows]

def get_chunks_by_ids(conn, ids: list[str]) -> list[dict]:
    """Fetch specific chunks by their ids. Ids that don't exist are simply not returned."""
    if not ids:
        return []
    rows = conn.execute(
        "SELECT id, source, page, content FROM chunks WHERE id = ANY(%s)",
        (ids,),
    ).fetchall()
    return [{"id": r[0], "source": r[1], "page": r[2], "text": r[3]} for r in rows]