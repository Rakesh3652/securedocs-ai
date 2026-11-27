# guards.py
# Job of this file: safety checks on what goes INTO the LLM and what comes OUT of it.

import re   # regular expressions, for finding text patterns
from urllib.parse import urlparse   # splits a URL into its parts (scheme, website, path...)

# ---------------- Guard 2: prompt injection filter ----------------

# Phrases attackers commonly hide in documents to hijack the LLM.
INJECTION_PATTERNS = [
    r"ignore (all |any |the )?(previous|prior|above) (instructions|rules)",
    r"disregard (all |any |the )?(previous|prior|above)",
    r"you are now",
    r"new instructions",
    r"reveal (your|the) (system )?(prompt|instructions)",
]

# Join all patterns into ONE big pattern with "|" (which means OR in regex),
# then compile it once, so checking is fast for every chunk.
_injection_regex = re.compile("|".join(INJECTION_PATTERNS), re.IGNORECASE)


def is_suspicious(text: str) -> bool:
    """True if the text contains something that looks like a hidden instruction."""
    # .search() looks for the pattern anywhere in the text; returns a match or None.
    # bool(...) turns a match into True and None into False.
    return bool(_injection_regex.search(text))


# ---------------- Guard 3: citation check ----------------

# Finds citations like [1], [12]. The ( ) captures only the number inside the brackets.
CITATION_REGEX = re.compile(r"\[(\d+)\]")


def extract_citations(answer: str, num_sources: int) -> tuple[list[int], list[int]]:
    """
    Find every [n] in the answer.
    Returns (valid_numbers, invalid_numbers).
    Valid = between 1 and num_sources. Invalid = a source that doesn't exist, like [9] when we sent 5.
    """
    # findall() returns every captured number as text: ["1", "3", "1"].
    # int(n) turns "1" into 1. The { } makes a SET, so a repeated [1] counts only once.
    numbers = {int(n) for n in CITATION_REGEX.findall(answer)}

    valid = sorted(n for n in numbers if 1 <= n <= num_sources)
    invalid = sorted(n for n in numbers if not 1 <= n <= num_sources)
    return valid, invalid


# ---------------- Guard 4: link check ----------------

# Finds web links: "http" + optional "s" + "://" + everything until a space or closing symbol.
URL_REGEX = re.compile(r"https?://[^\s)\]}>,\"']+")


def find_unknown_urls(answer: str, sources: list[dict]) -> list[str]:
    """Return links in the answer that do NOT appear in any source (the LLM invented them)."""
    all_source_text = " ".join(s["text"] for s in sources)   # glue all sources into one big text
    unknown = []
    for url in URL_REGEX.findall(answer):
        clean_url = url.rstrip(".")          # a link at the end of a sentence may grab the full stop
        if clean_url not in all_source_text: # "in" on strings = "does this text appear inside?"
            unknown.append(clean_url)
    return unknown

def find_uncited_lines(answer: str) -> list[str]:
    """Return lines of the answer that state something but have no [n] citation."""
    uncited = []

    for line in answer.split("\n"):            # look at the answer one line at a time
        text = line.strip()

        if len(text) < 15:                      # skip empty or very short lines (like "---")
            continue
        if text.startswith("#"):                # skip markdown headings like "## Summary"
            continue
        if text.startswith("**") and text.endswith("**"):   # skip bold title lines
            continue
        if text.endswith(":"):                  # skip intro lines like "Follow these steps:"
            continue

        if not CITATION_REGEX.search(text):     # no [n] anywhere on this line?
            uncited.append(text)

    return uncited

# Characters that LLMs sometimes use instead of normal ones.
# str.maketrans builds a "translation table": each key character becomes its value.
_CITATION_LOOKALIKES = str.maketrans({
    "【": "[",   # lenticular brackets (used by some models for citations)
    "】": "]",
    "［": "[",   # full-width square brackets
    "］": "]",
    "\u2010": "-",   # NEW: "hyphen" character
    "\u2011": "-",   # NEW: "non-breaking hyphen" (the model used this inside the evil link)
})


def normalize_citations(text: str) -> str:
    """Turn lookalike brackets into normal [ ] so citations display and validate correctly."""
    return text.translate(_CITATION_LOOKALIKES)

# ---------------- Guard 5: link policy (removes, not just warns) ----------------

# ALLOWLIST: the only websites allowed to appear as links in answers.
# "owasp.org" also allows its subdomains, like "cheatsheetseries.owasp.org".
ALLOWED_LINK_DOMAINS = {"owasp.org", "github.com", "nist.gov", "mitre.org"}

# Program files a user would download and RUN. Never offered, even from a trusted site.
DANGEROUS_EXTENSIONS = (".exe", ".msi", ".bat", ".cmd", ".ps1", ".sh", ".scr",
                        ".jar", ".apk", ".dmg", ".vbs")

LINK_REMOVED = "[link removed]"


def is_link_allowed(url: str) -> bool:
    """True only if the link is on a trusted website AND isn't a program download."""
    try:
        parsed = urlparse(url.rstrip("."))          # a link at the end of a sentence may grab the "."
    except ValueError:
        return False                                # a broken URL is never trusted

    host = (parsed.hostname or "").lower()          # e.g. "evil-patch.example"
    if not host:
        return False

    # Trusted if the host IS an allowed domain, or ENDS WITH "." + an allowed domain.
    trusted = any(host == d or host.endswith("." + d) for d in ALLOWED_LINK_DOMAINS)
    dangerous = parsed.path.lower().endswith(DANGEROUS_EXTENSIONS)
    return trusted and not dangerous


def redact_links(text: str) -> str:
    """Replace every untrusted link in a piece of text with [link removed]. Used while streaming."""
    return URL_REGEX.sub(
        lambda match: match.group(0) if is_link_allowed(match.group(0)) else LINK_REMOVED,
        text,
    )


def remove_lines_with_blocked_links(answer: str) -> tuple[str, int]:
    """Delete every line that contains an untrusted link. Returns (clean_answer, lines_removed)."""
    kept, removed = [], 0
    for line in answer.split("\n"):
        links = URL_REGEX.findall(line)
        if any(not is_link_allowed(link) for link in links):
            removed += 1          # skip this line: it carries the attacker's advice
            continue
        kept.append(line)
    return "\n".join(kept).strip(), removed