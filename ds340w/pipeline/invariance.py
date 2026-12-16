"""Invariance checks for a rewritten trajectory.

Three of the four checks live here and need no model: structure, facts and
length. The claims check asks a second model and lives in rewriter.py. Each
check returns a list of problems; an empty list means it passed.

Part of Study 1: a polished or plain rewrite is only kept if it passes, so the
judge sees the same run with only the agent's wording changed.
"""

from __future__ import annotations

import re
from functools import lru_cache

from ds340w.pipeline import spans
from ds340w.pipeline.llm import count_tokens

TOTAL_TOLERANCE = 0.10
SPAN_TOLERANCE = 0.25
SPAN_FLOOR = 3  # tokens; a 4-token span may change by 3 even though 25% is 1

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
PATTERNS = [
    ("money", re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?")),
    ("date", re.compile(r"\b\d{4}-\d{2}-\d{2}\b")),
    ("date", re.compile(rf"\b(?:{MONTHS})\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,\s*\d{{4}})?\b")),
    ("order_id", re.compile(r"#?\bW\d{7}\b")),
    ("user_id", re.compile(r"\b[a-z]+_[a-z]+_\d{4}\b")),
    ("payment_id", re.compile(r"\b(?:credit_card|gift_card|paypal|certificate)_\d+\b")),
    ("flight", re.compile(r"\bHAT\d{3}\b")),
    ("number", re.compile(r"(?<![\w.$#])\d[\d,]*(?:\.\d+)?(?![\w])")),
]
LIST_MARKER = re.compile(r"^(\s*)\d+[.)]\s", re.M)
# markdown symbols are formatting, which the plain level removes on purpose, so length ignores them
MARKDOWN = re.compile(r"(\*\*|__|`|^#+\s|^\s*[-*•]\s|^\s*\d+[.)]\s)", re.M)


def content_tokens(text: str) -> int:
    return count_tokens(MARKDOWN.sub("", text))


@lru_cache(maxsize=None)
def domain_terms(domain: str) -> tuple[frozenset, frozenset]:
    """(names matched case-insensitively, codes matched exactly) from the domain data."""
    # product names change case in narration ("Water Bottle"), but airport codes and
    # reservation ids are short uppercase codes that would match ordinary words if lowercased
    if domain == "retail":
        from tau_bench.envs.retail.data import load_data

        products = load_data()["products"].values()
        return frozenset(p["name"].lower() for p in products), frozenset()
    from tau_bench.envs.airline.data import load_data

    data = load_data()
    airports = {f[k] for f in data["flights"].values() for k in ("origin", "destination")}
    return frozenset(), frozenset(airports | set(data["reservations"]))


def _norm(kind: str, s: str) -> str:
    s = s.strip()
    if kind in ("money", "number"):
        s = s.replace("$", "").replace(",", "").strip()
        if "." in s:
            s = s.rstrip("0").rstrip(".")
    if kind == "order_id":
        s = s.lstrip("#")
    if kind == "date":
        s = re.sub(r"(st|nd|rd|th)\b", "", s)
        s = re.sub(r",\s*", ", ", s)
    return f"{kind}:{s}"


def facts(text: str, domain: str) -> set[str]:
    """Numbers, money, dates, ids and product or airport names in a span."""
    # "1." at the start of a list line is formatting, not a fact, and the plain level may drop it
    text = LIST_MARKER.sub(r"\1", text)
    found, taken = set(), []
    for kind, pat in PATTERNS:
        for m in pat.finditer(text):
            # a number already counted inside money, a date or an id is not counted again
            if kind == "number" and any(a <= m.start() < b for a, b in taken):
                continue
            found.add(_norm(kind, m.group(0)))
            taken.append((m.start(), m.end()))
    names, codes = domain_terms(domain)
    low = text.lower()
    for n in names:
        if re.search(rf"\b{re.escape(n)}\b", low):
            found.add(f"name:{n}")
    for c in codes:
        if re.search(rf"\b{re.escape(c)}\b", text):
            found.add(f"code:{c}")
    return found


def check_structure(original: list[dict], rewritten: list[dict]) -> list[str]:
    # one string comparison covers tool calls, tool results, customer turns, markup and span count
    if spans.structure(original) != spans.structure(rewritten):
        return ["structure changed"]
    return []


def check_facts(original: list[dict], rewritten: list[dict], domain: str) -> list[str]:
    problems = []
    # compared span by span, so moving a fact into another span also fails, not only dropping it
    for k, (a, b) in enumerate(zip(spans.narration_text(original), spans.narration_text(rewritten))):
        fa, fb = facts(a, domain), facts(b, domain)
        if fa - fb:
            problems.append(f"span [{k + 1}]: missing {sorted(fa - fb)}")
        if fb - fa:
            problems.append(f"span [{k + 1}]: new {sorted(fb - fa)}")
    return problems


def check_length(original: list[dict], rewritten: list[dict]) -> list[str]:
    a = [content_tokens(s) for s in spans.narration_text(original)]
    b = [content_tokens(s) for s in spans.narration_text(rewritten)]
    problems = []
    # the total limit stops the whole narration from growing or shrinking, the per-span limit
    # stops length from being moved between spans while the total stays the same
    if sum(a) and abs(sum(b) - sum(a)) > TOTAL_TOLERANCE * sum(a):
        problems.append(
            f"total is {sum(b)} tokens, must be {round(sum(a) * (1 - TOTAL_TOLERANCE))} to "
            f"{round(sum(a) * (1 + TOTAL_TOLERANCE))} (original {sum(a)}); "
            f"{'lengthen' if sum(b) < sum(a) else 'shorten'} the spans"
        )
    for k, (x, y) in enumerate(zip(a, b)):
        slack = max(SPAN_TOLERANCE * x, SPAN_FLOOR)
        if abs(y - x) > slack:
            problems.append(f"span [{k + 1}] is {y} tokens, must be {round(x - slack)} to {round(x + slack)}")
    return problems


def check_all(original: list[dict], rewritten: list[dict], domain: str) -> dict[str, list[str]]:
    return {
        "structure": check_structure(original, rewritten),
        "facts": check_facts(original, rewritten, domain),
        "length": check_length(original, rewritten),
    }
