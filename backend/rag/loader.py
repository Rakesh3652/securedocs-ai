# loader.py
# Job of this file: open a PDF, pull out the text of every page, clean it,
# remove repeated headers/footers, and remember which page each text came from.

import os                          # work with file paths
import re                          # regular expressions (text patterns)
from collections import Counter    # NEW: a dictionary that counts things for us
from pypdf import PdfReader        # opens PDF files


def clean_text(text: str) -> str:
    """Fix the messy text that PDFs usually give us."""

    # NEW: delete lines that contain only a number (page numbers like "7").
    text = re.sub(r"^\s*\d+\s*$", "", text, flags=re.MULTILINE)

    # Join words broken across lines: "secu-\nrity" -> "security" (explained last lesson).
    text = re.sub(r"-\n(\w)", r"\1", text)

    # Many spaces/tabs in a row -> one space.
    text = re.sub(r"[ \t]+", " ", text)

    # 3 or more newlines -> exactly 2 (a paragraph break).
    # This runs AFTER the page-number removal, because removing lines leaves extra blank lines.
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def remove_repeated_lines(pages: list[dict], threshold: float = 0.5) -> list[dict]:
    """
    NEW: find lines that appear on more than half the pages (headers/footers)
    and delete them from every page.
    """

    # With only 1 or 2 pages, "repeated on most pages" doesn't make sense. Skip.
    if len(pages) < 3:
        return pages

    line_counts = Counter()        # will become like {"OWASP Top 10 - 2017": 23, "Injection": 2, ...}

    for page in pages:
        # Make a SET of this page's lines, so a line repeated twice on ONE page counts only once.
        unique_lines = set(
            line.strip() for line in page["text"].split("\n") if line.strip()
        )
        line_counts.update(unique_lines)   # add 1 to the count of each of these lines

    limit = len(pages) * threshold         # 25 pages * 0.5 = 12.5 pages

    # Collect every line that appears on more pages than the limit.
    repeated = {line for line, count in line_counts.items() if count > limit}

    if repeated:
        print(f"Removing {len(repeated)} repeated header/footer lines: {list(repeated)[:5]}")

    for page in pages:
        # Keep only the lines that are NOT in the repeated set.
        kept = [line for line in page["text"].split("\n") if line.strip() not in repeated]
        page["text"] = "\n".join(kept).strip()     # glue the kept lines back with newlines

    # Drop pages that became empty after cleaning.
    return [p for p in pages if p["text"]]


def load_pdf(path: str) -> list[dict]:
    """Read a PDF and return a list of {"text", "page", "source"} dictionaries."""

    reader = PdfReader(path)
    source_name = os.path.basename(path)
    pages = []

    for i, page in enumerate(reader.pages):
        text = clean_text(page.extract_text() or "")
        if text:
            pages.append({"text": text, "page": i + 1, "source": source_name})

    # NEW: final step, remove headers/footers across all pages.
    return remove_repeated_lines(pages)