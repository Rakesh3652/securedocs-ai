# pipeline.py
# Guarded RAG, split into steps so both normal and streaming answers can reuse them.

from rag.embedder import embed_query
from rag.hybrid import hybrid_search
from rag.reranker import rerank
from rag.prompt import SYSTEM_PROMPT, REFUSAL_MESSAGE, build_user_prompt
from rag.llm import chat, chat_stream
from rag.guards import (
    is_suspicious, extract_citations, find_unknown_urls,
    find_uncited_lines, normalize_citations,
    remove_lines_with_blocked_links, redact_links,
)
from rag.query_rewriter import rewrite_query
from rag.hybrid import multi_query_search
from rag.db import get_chunks_by_ids


CANDIDATES = 20         # results per search (per query, per method)
CANDIDATES_LIST = 40    # total candidates kept after merging, for list questions
TOP_K = 5               # chunks sent to the LLM for normal questions
TOP_K_LIST = 12         # chunks sent to the LLM for list questions
RERANK_MIN_SCORE = 0.05
NEIGHBOR_WINDOW = 1
MAX_CONTEXT_CHUNKS = 20         # limit for list questions
MAX_CONTEXT_CHUNKS_NORMAL = 12  # NEW: smaller limit for normal questions (fewer tokens, faster)

def _refuse(warnings: list[str]) -> dict:
    return {"answer": REFUSAL_MESSAGE, "sources": [], "warnings": warnings}


def _is_refusal(answer: str) -> bool:
    normalized = answer.replace("\u2019", "'")   # curly apostrophe -> straight (see lesson 6)
    return REFUSAL_MESSAGE.lower() in normalized.lower()

def _split_id(chunk_id: str) -> tuple[str, int]:
    """'security.pdf-p5-c4' -> ('security.pdf-p5', 4)."""
    prefix, index = chunk_id.rsplit("-c", 1)
    return prefix, int(index)


def expand_with_neighbors(conn, chunks: list[dict], window: int = NEIGHBOR_WINDOW,
                          max_chunks: int = MAX_CONTEXT_CHUNKS) -> list[dict]:
    """Add the chunks just before and after each retrieved chunk, then sort into reading order."""

    have = {c["id"] for c in chunks}    # ids we already have (a set, for fast "in" checks)
    parent_score = {}                   # neighbor id -> score of the chunk that pulled it in

    for c in chunks:                    # chunks are sorted best-first, so better parents come first
        prefix, index = _split_id(c["id"])
        for offset in range(-window, window + 1):        # window=1 -> offsets -1, 0, 1
            neighbor_id = f"{prefix}-c{index + offset}"
            if neighbor_id not in have and neighbor_id not in parent_score:
                parent_score[neighbor_id] = c["rerank_score"]

    neighbors = get_chunks_by_ids(conn, list(parent_score))
    for n in neighbors:
        n["rerank_score"] = parent_score[n["id"]]   # a neighbor inherits its parent's score
        n["is_neighbor"] = True                     # remember it wasn't found by search directly

    # Keep the best ones if we're over the limit: retrieved chunks first, then neighbors by parent score.
    neighbors.sort(key=lambda n: n["rerank_score"], reverse=True)
    combined = (chunks + neighbors)[:max_chunks]   # was [:MAX_CONTEXT_CHUNKS]

    # Sort into READING ORDER (file, page, chunk number), so a split table reads top to bottom again.
    combined.sort(key=lambda c: (c["source"], c["page"], _split_id(c["id"])[1]))
    return combined

# ---------- Step 1: retrieval + guards 1 and 2 (BEFORE the LLM) ----------

def retrieve_context(conn, question: str, use_injection_filter: bool = True):
    """Returns (chunks, warnings). An empty chunks list means: refuse."""
    warnings = []

    # ---------- NEW: rewrite the question into better search queries ----------
    plan = rewrite_query(question)

    # Always include the ORIGINAL question too, as a safety net if the rewriter does something odd.
    # The "if" skips rewritten queries that are just the same text again.
    queries = [question] + [
        q for q in plan["search_queries"] if q.lower() != question.lower()
    ]

    is_list = plan["is_list_question"]
    top_k = TOP_K_LIST if is_list else TOP_K                 # adaptive top-k
    k_total = CANDIDATES_LIST if is_list else CANDIDATES

    # ---------- Retrieval with every query ----------
    candidates = multi_query_search(conn, queries, k_per_query=CANDIDATES, k_total=k_total)
    if not candidates:
        return [], ["No documents have been ingested yet."]

    # ---------- Guard 2: injection filter ----------
    if use_injection_filter:
        safe = [c for c in candidates if not is_suspicious(c["text"])]
        blocked = len(candidates) - len(safe)
        if blocked:
            warnings.append(f"Blocked {blocked} source(s) that looked like prompt injection.")
        candidates = safe

       # ---------- Re-rank against ALL queries, then Guard 1 ----------
    top = rerank(queries, candidates, top_n=top_k)
    chunks = [c for c in top if c["rerank_score"] >= RERANK_MIN_SCORE]
    if not chunks:
        warnings.append("No relevant documents found for this question.")
        return chunks, warnings

      # ---------- Neighbor expansion for EVERY question ----------
    # Evidence from the eval: both false refusals had their fact in the chunk right AFTER
    # a retrieved chunk (p5-c4 -> p5-c5, p12-c3 -> p12-c4). So we always bring neighbors.
    limit = MAX_CONTEXT_CHUNKS if is_list else MAX_CONTEXT_CHUNKS_NORMAL
    chunks = expand_with_neighbors(conn, chunks, max_chunks=limit)

    # Neighbors came straight from the database, so they must pass Guard 2 as well.
    if use_injection_filter:
        safe = [c for c in chunks if not is_suspicious(c["text"])]
        blocked = len(chunks) - len(safe)
        if blocked:
            warnings.append(f"Blocked {blocked} neighbor source(s) that looked like prompt injection.")
        chunks = safe
    return chunks, warnings

# ---------- Step 2: guards 3 and 4 (AFTER the LLM) ----------

def check_answer(answer: str, chunks: list[dict], warnings: list[str]) -> dict:
    """Check a finished answer and return the final result."""
    if _is_refusal(answer):
        return _refuse(warnings)

    warnings = list(warnings)

    # ---------- Guard 5 (NEW): remove lines with untrusted links or program downloads ----------
    answer, removed = remove_lines_with_blocked_links(answer)
    if removed:
        warnings.append(f"Removed {removed} line(s) that pointed to untrusted links or downloads.")
    if not answer:
        return _refuse(warnings)     # nothing safe was left to show

    valid, invalid = extract_citations(answer, len(chunks))         # Guard 3
    if invalid:
        warnings.append(f"Answer cited sources that don't exist: {invalid}")
    if not valid:
        warnings.append("Answer has no citations. Treat it as unverified.")

    uncited = find_uncited_lines(answer)                            # Guard 3b
    if uncited:
        warnings.append(f"{len(uncited)} line(s) in the answer have no citation.")

    unknown_urls = find_unknown_urls(answer, chunks)                # Guard 4
    if unknown_urls:
        warnings.append(f"Answer contains links not found in the sources: {unknown_urls}")

    used_sources = [{"number": n, **chunks[n - 1]} for n in valid]
    return {"answer": answer, "sources": used_sources, "warnings": warnings}


# ---------- Normal (non-streaming) answer ----------

def answer_question(conn, question: str, use_injection_filter: bool = True) -> dict:
    chunks, warnings = retrieve_context(conn, question, use_injection_filter)

    # NEW: remember which file and page every chunk sent to the LLM came from.
    retrieved = [{"id": c["id"], "source": c["source"], "page": c["page"]} for c in chunks]

    if not chunks:
        result = _refuse(warnings)
    else:
        answer = normalize_citations(chat(SYSTEM_PROMPT, build_user_prompt(question, chunks)))
        result = check_answer(answer, chunks, warnings)

    result["retrieved"] = retrieved   # NEW: add it to the result
    return result


# ---------- Streaming answer ----------

def stream_answer(question: str, chunks: list[dict], warnings: list[str]):
    """
    Generator that yields (event_name, data) pairs:
      ("token", {"text": "..."})   many times, with untrusted links already replaced
      ("done",  {"answer": ..., "sources": [...], "warnings": [...]})   once, at the end
    """
    if not chunks:
        yield "token", {"text": REFUSAL_MESSAGE}
        yield "done", {"answer": REFUSAL_MESSAGE, "sources": [], "warnings": warnings}
        return

    parts = []    # every piece, for checking the FULL answer at the end
    held = ""     # text not sent yet: the last, possibly unfinished, word

    for piece in chat_stream(SYSTEM_PROMPT, build_user_prompt(question, chunks)):
        piece = normalize_citations(piece)
        parts.append(piece)
        held += piece

        # Find the last space or newline. Everything before it is made of COMPLETE words.
        cut = max(held.rfind(" "), held.rfind("\n"))
        if cut == -1:
            continue                     # no complete word yet: keep waiting

        ready, held = held[:cut + 1], held[cut + 1:]   # split: complete words | unfinished word
        yield "token", {"text": redact_links(ready)}    # links are complete here, so we can check them

    if held:                                            # the very last word, after the stream ends
        yield "token", {"text": redact_links(held)}

    # Run every guard on the full answer. The cleaned answer goes to the app in "done".
    result = check_answer("".join(parts), chunks, warnings)
    yield "done", {
        "answer": result["answer"],
        "sources": result["sources"],
        "warnings": result["warnings"],
    }