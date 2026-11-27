# query_rewriter.py
# Job of this file: turn the user's raw question into better search queries.

import json            # to read the JSON the LLM sends back
from rag.llm import chat

REWRITE_PROMPT = """You turn a user's question into search queries for a search engine over security documents.

Return ONLY a JSON object, with no other text, in exactly this shape:
{"search_queries": ["...", "..."], "is_list_question": true}

Rules:
- Fix spelling mistakes and expand short forms (for example "tp" -> "top", "xss" -> "cross-site scripting (XSS)").
- The first query must be a clean, complete version of the question.
- Do NOT add years, versions, or dates that the user did not mention.
- If the question asks for a list, all items, a comparison, or a summary: set "is_list_question" to true and add up to 3 more queries. Each extra query must name DIFFERENT specific items you expect in the answer, so that together they cover the whole list.
- Otherwise: set "is_list_question" to false and return only 1 or 2 queries.
- Never answer the question yourself.

Example:
Question: list the types of malwear
Output: {"search_queries": ["What are the types of malware?", "virus worm trojan horse", "ransomware spyware adware", "rootkit keylogger botnet"], "is_list_question": true}"""

MAX_QUERIES = 4          # never run more than 4 searches per question
MAX_QUERY_CHARS = 200    # never accept a search query longer than this


def rewrite_query(question: str) -> dict:
    """
    Returns {"search_queries": [...], "is_list_question": True/False}.
    If ANYTHING goes wrong, returns a safe fallback that just uses the original question.
    """
    fallback = {"search_queries": [question], "is_list_question": False}

    try:
        # temperature=0.0 -> the most predictable output, which we want for structured JSON
        raw = chat(REWRITE_PROMPT, question, temperature=0.0)

        # LLMs sometimes add extra words around the JSON. Cut out just the { ... } part.
        start = raw.find("{")    # position of the FIRST "{" (or -1 if there is none)
        end = raw.rfind("}")     # position of the LAST "}" (rfind = search from the right)
        if start == -1 or end == -1:
            return fallback

        data = json.loads(raw[start:end + 1])   # +1 so the closing "}" is included

        # Never trust LLM output blindly: keep only real, non-empty text queries, each length-limited.
        queries = [
            q.strip()[:MAX_QUERY_CHARS]
            for q in data.get("search_queries", [])
            if isinstance(q, str) and q.strip()
        ]
        if not queries:
            return fallback

        return {
            "search_queries": queries[:MAX_QUERIES],
            "is_list_question": bool(data.get("is_list_question", False)),
        }

    except Exception:
        # Bad JSON, network error, anything at all: just search with the original question.
        return fallback