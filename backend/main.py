# main.py
# The web API for SecureDocs AI.
# Run with:  uvicorn main:app --reload
import json
import logging
import os                                   # NEW: read environment variables
import re
import secrets                              # NEW: safe secret comparison
import threading                            # NEW: a lock for the rate limiter
import time                                 # NEW: timestamps for the rate limiter
from collections import defaultdict, deque  # NEW: data structures for the rate limiter
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv              # NEW
from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from rag import db
from rag.embedder import get_model
from rag.reranker import get_reranker
from rag.ingestion import ingest_pdf
from rag.pipeline import answer_question, retrieve_context, stream_answer

load_dotenv()                               # read backend/.env (in Docker, Compose provides these instead)

logger = logging.getLogger("securedocs")

UPLOAD_DIR = Path("data/uploads")
MAX_UPLOAD_BYTES = 20 * 1024 * 1024

# Comma-separated list from .env, e.g. "http://localhost:5173,https://myapp.com"
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")]

ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")  # empty = nobody can upload (safe default)

ASK_LIMIT = 10              # at most 10 questions...
ASK_WINDOW_SECONDS = 60     # ...per 60 seconds, per visitor


# ---------------- Startup and shutdown ----------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Everything BEFORE "yield" runs once, when the server starts.
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)   # create data/uploads if missing
    db.init_pool()                                  # prepare the DB and open the connection pool
    get_model()                                     # load the embedding model now...
    get_reranker()                                  # ...and the re-ranker, so the FIRST user isn't slow
    yield
    # Everything AFTER "yield" runs once, when the server stops.
    db.close_pool()


app = FastAPI(title="SecureDocs AI", lifespan=lifespan)

# Allow ONLY our React app to call this API from a browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],   # any HTTP method (GET, POST, DELETE...)
    allow_headers=["*"],   # any request headers
)


# ---------------- Request shape (validated by Pydantic) ----------------

class AskRequest(BaseModel):
    # The question must be text between 1 and 1000 characters. Anything else -> automatic 422 error.
    question: str = Field(min_length=1, max_length=1000)


# ---------------- Helpers ----------------

def safe_filename(name: str | None) -> str:
    """Clean an uploaded file's name so it can't be used to attack the server."""
    name = Path(name or "").name                        # keep ONLY the last part: "../../x.pdf" -> "x.pdf"
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)        # replace any unusual character with "_"
    if not name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only .pdf files are allowed.")
    return name

def require_admin(x_admin_token: str | None = Header(default=None)):
    """Dependency: only requests carrying the correct admin key may continue."""
    if not ADMIN_TOKEN:
        # Fail CLOSED: if the server has no key configured, nobody may upload.
        raise HTTPException(status_code=503, detail="Uploads are disabled: no admin key is set on the server.")
    if not x_admin_token or not secrets.compare_digest(x_admin_token, ADMIN_TOKEN):
        raise HTTPException(status_code=401, detail="A valid admin key is required to change documents.")


# Rate limiter memory: visitor's IP address -> times of their recent questions.
_ask_history: dict[str, deque] = defaultdict(deque)
_ask_lock = threading.Lock()


def rate_limit_ask(request: Request):
    """Dependency: allow at most ASK_LIMIT questions per ASK_WINDOW_SECONDS for each visitor."""
    visitor = request.client.host if request.client else "unknown"   # the visitor's IP address
    now = time.monotonic()

    with _ask_lock:   # several requests run at the same time; only one may update the history at once
        history = _ask_history[visitor]
        while history and now - history[0] > ASK_WINDOW_SECONDS:
            history.popleft()          # forget questions older than the window
        if len(history) >= ASK_LIMIT:
            raise HTTPException(status_code=429, detail="Too many questions. Wait a minute and try again.")
        history.append(now)            # remember this question

def sse(event: str, data: dict) -> str:
    """Format one Server-Sent Event: an event line, a data line, then a blank line."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


# ---------------- Endpoints ----------------

@app.get("/health")
def health():
    """Quick check that the server is alive."""
    return {"status": "ok"}


@app.get("/documents")
def documents():
    """List every ingested document."""
    with db.pool.connection() as conn:   # borrow a connection; it goes back to the pool after the block
        return db.list_documents(conn)


@app.post("/documents", dependencies=[Depends(require_admin)])
def upload_document(file: UploadFile = File(...)):
    """Upload a PDF, then ingest it."""
    filename = safe_filename(file.filename)

    # Read at most 1 byte MORE than the limit. If we got that extra byte, the file is too big.
    # This way a 5 GB upload can never fill the server's memory.
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File too large (max 20 MB).")

    # Magic bytes: every real PDF starts with "%PDF-". A renamed .exe won't.
    if not data.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="This file is not a valid PDF.")

    path = UPLOAD_DIR / filename         # "/" joins paths: data/uploads/security.pdf
    path.write_bytes(data)               # save the file to disk

    try:
        with db.pool.connection() as conn:
            return ingest_pdf(conn, str(path))
    except ValueError as e:              # e.g. a scanned PDF with no text
        path.unlink(missing_ok=True)     # delete the useless file
        raise HTTPException(status_code=422, detail=str(e))


@app.delete("/documents/{source}", dependencies=[Depends(require_admin)])
def delete_document(source: str):
    """Remove a document and all its chunks."""
    with db.pool.connection() as conn:
        removed = db.delete_document(conn, source)
    if removed == 0:
        raise HTTPException(status_code=404, detail="Document not found.")
    (UPLOAD_DIR / Path(source).name).unlink(missing_ok=True)   # also delete the saved file, safely
    return {"deleted": source, "chunks_removed": removed}


@app.post("/ask", dependencies=[Depends(rate_limit_ask)])
def ask(req: AskRequest):
    """Normal answer: wait for the full answer, return it as JSON."""
    with db.pool.connection() as conn:
        return answer_question(conn, req.question)


@app.post("/ask/stream", dependencies=[Depends(rate_limit_ask)])
def ask_stream(req: AskRequest):
    """Streaming answer: send text pieces as they're generated (Server-Sent Events)."""

    # Do retrieval FIRST and give the connection back right away.
    # The LLM can take several seconds; holding a DB connection that whole time would waste the pool.
    with db.pool.connection() as conn:
        chunks, warnings = retrieve_context(conn, req.question)

    def event_generator():
        try:
            for event, data in stream_answer(req.question, chunks, warnings):
                yield sse(event, data)
        except Exception:
            # Log full details for US (in the server console)...
            logger.exception("Streaming failed")
            # ...but show the user only a simple message. Never leak internal errors to clients.
            yield sse("error", {"message": "Something went wrong while generating the answer."})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",            # tells the browser: this is SSE
        headers={"Cache-Control": "no-cache"},     # don't let anything cache a live stream
    )