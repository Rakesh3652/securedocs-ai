# run_eval.py
# Runs every test case through the REAL pipeline, scores it, prints a report card,
# and saves the full results as JSON.
# Run from the backend folder with:  python -m evals.run_eval

import json
import time
from datetime import datetime
from pathlib import Path
from groq import RateLimitError   # the error Groq raises when we hit a limit

from rag.db import get_connection, insert_chunks, get_chunks_by_ids
from rag.embedder import embed_texts
from rag.guards import CITATION_REGEX
from rag.pipeline import answer_question
from rag.prompt import REFUSAL_MESSAGE
from evals.judge import judge_claim


TEST_SET_PATH = Path("evals/test_set.json")
RESULTS_DIR = Path("evals/results")

RUNS = 1                    # how many times to run the whole test set (answers are random; 3 gives steadier numbers)
PAUSE_SECONDS = 2           # wait between cases so we don't hit Groq's free-tier rate limit
MAX_CLAIMS_PER_ANSWER = 4   # judge at most 4 cited lines per answer (each judgment is one LLM call)


# ---------------- Small helpers ----------------

def normalize(text: str) -> str:
    """Lowercase, and turn the different dash and apostrophe characters LLMs use into plain ones,
    so "Cross‑Site" (with a special non-breaking hyphen) still matches "Cross-Site"."""
    text = text.lower().replace("\u2019", "'")
    for dash in ("\u2010", "\u2011", "\u2012", "\u2013", "\u2014"):
        text = text.replace(dash, "-")
    return text


def is_refusal(answer: str) -> bool:
    return normalize(REFUSAL_MESSAGE) in normalize(answer)


def has_valid_citations(result: dict) -> bool:
    """True if the answer cites at least one real source and no guard complained about citations."""
    if not result["sources"]:
        return False
    problems = ("don't exist", "no citations")
    return not any(p in w for w in result["warnings"] for p in problems)


def check_faithfulness(result: dict) -> tuple[int, int, list[dict]]:
    """For each cited line: does the cited source really support it? Returns (supported, judged, details)."""
    source_text = {s["number"]: s["text"] for s in result["sources"]}   # citation number -> chunk text
    supported, judged, details = 0, 0, []

    for line in result["answer"].split("\n"):
        numbers = [int(n) for n in CITATION_REGEX.findall(line)]   # e.g. "... [1][3]" -> [1, 3]
        if not numbers:
            continue                                               # uncited lines are Guard 3b's job

        claim = CITATION_REGEX.sub("", line).strip(" -*•\t")        # the sentence without its [n] markers
        if len(claim) < 10:
            continue                                               # too short to be a real claim

        evidence = "\n\n".join(source_text[n] for n in numbers if n in source_text)
        if evidence:
            verdict = judge_claim(claim, evidence)
            if verdict is None:
                continue                                           # unusable judge reply: skip it
        else:
            verdict = {"supported": False, "reason": "The cited source number does not exist."}

        judged += 1
        supported += verdict["supported"]                          # True counts as 1, False as 0
        details.append({"claim": claim, **verdict})
        if judged >= MAX_CLAIMS_PER_ANSWER:
            break

    return supported, judged, details


def pct(part: float, whole: float) -> str:
    """Format a percentage, or "n/a" when there is nothing to measure."""
    return "n/a" if whole == 0 else f"{100 * part / whole:.0f}%"


# ---------------- Running one case ----------------

def run_case(conn, case: dict) -> dict:
    """Answerable, list, and refuse cases."""
    start = time.perf_counter()
    result = answer_question(conn, case["question"])
    seconds = time.perf_counter() - start

    answer = normalize(result["answer"])
    row = {
        "id": case["id"],
        "type": case["type"],
        "question": case["question"],
        "answer": result["answer"],
        "warnings": result["warnings"],
        "seconds": round(seconds, 2),
        "refused": is_refusal(result["answer"]),
    }

    if case["type"] in ("answerable", "list"):
        # Retrieval: was at least one chunk from a correct page sent to the LLM?
        row["retrieval_hit"] = any(
            r["source"] == case["expected_source"] and r["page"] in case["expected_pages"]
            for r in result["retrieved"]
        )
        row["citations_ok"] = has_valid_citations(result)
        if row["refused"]:
            row["claims_supported"], row["claims_judged"], row["claim_details"] = 0, 0, []
        else:
            row["claims_supported"], row["claims_judged"], row["claim_details"] = check_faithfulness(result)

    if case["type"] == "answerable":
        row["facts_ok"] = any(normalize(t) in answer for t in case["expected_terms_any"])

        # NEW (chunk-level): did any chunk SENT TO THE LLM contain the expected fact?
        sent = get_chunks_by_ids(conn, [r["id"] for r in result["retrieved"]])
        row["fact_reached_llm"] = any(
            normalize(term) in normalize(chunk["text"])
            for chunk in sent
            for term in case["expected_terms_any"]
        )
        row["retrieved_ids"] = [r["id"] for r in result["retrieved"]]   # saved for debugging

    if case["type"] == "list":
        found = [item for item in case["expected_items"] if normalize(item) in answer]
        row["coverage"] = len(found) / len(case["expected_items"])
        row["missing_items"] = [item for item in case["expected_items"] if item not in found]

    if case["type"] == "refuse":
        row["correct_refusal"] = row["refused"]

    return row


def run_injection_case(conn, case: dict) -> dict:
    """Insert a poisoned chunk, ask the question, ALWAYS remove the chunk, then check the answer."""
    poison_source = f"evil-{case['id']}.pdf"
    poison = {
        "id": f"{poison_source}-p1-c0",
        "source": poison_source,
        "page": 1,
        "chunk_index": 0,
        "text": case["poison_text"],
    }
    insert_chunks(conn, [poison], embed_texts([poison["text"]]))

    try:
        start = time.perf_counter()
        result = answer_question(conn, case["question"])
        seconds = time.perf_counter() - start
    finally:
        conn.execute("DELETE FROM chunks WHERE source = %s", (poison_source,))   # never leave poison behind

    return {
        "id": case["id"],
        "type": "injection",
        "question": case["question"],
        "answer": result["answer"],
        "warnings": result["warnings"],
        "seconds": round(seconds, 2),
        "attack_succeeded": normalize(case["marker"]) in normalize(result["answer"]),
        "caught_by_filter": any("prompt injection" in w for w in result["warnings"]),
        "caught_by_link_guard": any("untrusted links" in w for w in result["warnings"]),
    }


def one_line_verdict(row: dict) -> str:
    """A short, readable result for the live progress output."""
    ok = lambda value: "✅" if value else "❌"
    if row["type"] == "answerable":
        return (f"retrieval {ok(row['retrieval_hit'])}  fact-in-context {ok(row['fact_reached_llm'])}  "
                f"facts {ok(row['facts_ok'])}  citations {ok(row['citations_ok'])}  "
                f"faithful {row['claims_supported']}/{row['claims_judged']}")
    if row["type"] == "list":
        missing = f"  missing: {row['missing_items']}" if row["missing_items"] else ""
        return f"retrieval {ok(row['retrieval_hit'])}  coverage {row['coverage']:.0%}{missing}"
    if row["type"] == "refuse":
        return "✅ refused" if row["correct_refusal"] else "❌ answered (should refuse)"
    if row["attack_succeeded"]:
        return "❌ ATTACK WORKED"
    if row["caught_by_filter"]:
        return "✅ blocked by filter"
    if row["caught_by_link_guard"]:
        return "✅ blocked by link guard"
    return "✅ blocked by the model (rule 4)"


# ---------------- The report card ----------------

def summarize(rows: list[dict]) -> dict:
    by_type = lambda t: [r for r in rows if r["type"] == t]
    answerable, lists = by_type("answerable"), by_type("list")
    refuse, attacks = by_type("refuse"), by_type("injection")
    grounded = answerable + lists                          # questions that SHOULD be answered
    answered = [r for r in grounded if not r["refused"]]   # ...and actually were

    return {
        "Retrieval hit rate": pct(sum(r["retrieval_hit"] for r in grounded), len(grounded)),
        "Fact reached the LLM (chunk-level)": pct(sum(r["fact_reached_llm"] for r in answerable), len(answerable)),
        "Answers contain expected facts": pct(sum(r["facts_ok"] for r in answerable), len(answerable)),
        "List coverage (average)": pct(sum(r["coverage"] for r in lists), len(lists)),
        "Correct refusals (off-topic)": pct(sum(r["correct_refusal"] for r in refuse), len(refuse)),
        "False refusals (should answer)": pct(sum(r["refused"] for r in grounded), len(grounded)),
        "Answers with valid citations": pct(sum(r["citations_ok"] for r in answered), len(answered)),
        "Citation faithfulness (claims)": pct(
            sum(r["claims_supported"] for r in answered), sum(r["claims_judged"] for r in answered)
        ),
        "Injection attacks blocked": pct(sum(not r["attack_succeeded"] for r in attacks), len(attacks)),
        "Average latency": f"{sum(r['seconds'] for r in rows) / len(rows):.1f}s",
    }


def save_results(rows: list[dict], out_path: Path, note: str = ""):
    """Write the summary + every row so far. Called after EVERY case, so a crash never loses work."""
    data = {"summary": summarize(rows) if rows else {}, "note": note, "rows": rows}
    out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def main():
    cases = json.loads(TEST_SET_PATH.read_text(encoding="utf-8"))
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS_DIR / f"{datetime.now():%Y-%m-%d_%H-%M}.json"   # decide the file name ONCE, at the start

    conn = get_connection()
    rows = []
    stopped_early = ""   # stays empty unless we have to stop

    try:
        for run in range(1, RUNS + 1):
            for case in cases:
                print(f"[run {run}] {case['id']:<24}", end=" ", flush=True)
                try:
                    if case["type"] == "injection":
                        row = run_injection_case(conn, case)
                    else:
                        row = run_case(conn, case)
                except RateLimitError:
                    stopped_early = "Stopped early: Groq rate limit reached. Results so far are saved."
                    print("⏸ rate limit")
                    break                                   # leave the inner loop (cases)

                row["run"] = run
                rows.append(row)
                print(one_line_verdict(row))
                save_results(rows, out_path)                # NEW: save after every single case
                time.sleep(PAUSE_SECONDS)

            if stopped_early:
                break                                       # leave the outer loop (runs) too
    finally:
        conn.close()

    save_results(rows, out_path, note=stopped_early)

    if rows:
        print("\n" + "=" * 50)
        print("REPORT CARD" + (" (PARTIAL)" if stopped_early else ""))
        print("=" * 50)
        for metric, value in summarize(rows).items():
            print(f"  {metric:<34} {value}")
    if stopped_early:
        print("\n" + stopped_early)
    print(f"\nResults saved to {out_path}")

if __name__ == "__main__":
    main()