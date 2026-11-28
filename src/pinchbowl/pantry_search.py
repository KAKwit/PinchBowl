from __future__ import annotations

import re

_WORD = re.compile(r"[^\W_]+", re.UNICODE)


def normalize_word(word: str) -> str:
    """Lightweight English singular stem for pantry matching."""
    w = (word or "").casefold().strip()
    if len(w) <= 3:
        return w
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("es") and len(w) > 4:
        return w[:-2]
    if w.endswith("s"):
        return w[:-1]
    return w


def expand_plural(word: str) -> str:
    """Simple plural form for FTS variant expansion."""
    w = (word or "").casefold().strip()
    if not w or w.endswith("s"):
        return w
    if w.endswith("y") and len(w) > 1 and w[-2] not in "aeiou":
        return w[:-1] + "ies"
    if w.endswith(("s", "x", "z", "ch", "sh", "o")):
        return w + "es"
    return w + "s"


def token_variants(token: str) -> set[str]:
    """Casefolded original, singular stem, and a simple plural expansion."""
    raw = (token or "").strip()
    if not raw:
        return set()
    folded = raw.casefold()
    stem = normalize_word(folded)
    variants = {folded, stem, expand_plural(stem)}
    return {v for v in variants if v}


def text_matches_token(haystack: str, token: str) -> bool:
    """True if token matches haystack with simple singular/plural tolerance."""
    needle = (token or "").strip()
    if not needle:
        return False
    folded = (haystack or "").casefold()
    needle_fold = needle.casefold()
    if needle_fold in folded:
        return True
    stem = normalize_word(needle_fold)
    if not stem:
        return False
    # Prefix / substring on the stem catches "tomato" inside "tomatoes".
    if stem in folded:
        return True
    for word in _WORD.findall(folded):
        if normalize_word(word) == stem:
            return True
    return False


def _field_matches(title: str, ingredients: str, tags: list[str], token: str) -> bool:
    if text_matches_token(title or "", token):
        return True
    if text_matches_token(ingredients or "", token):
        return True
    for tag in tags or []:
        if text_matches_token(tag, token):
            return True
    return False


def recipe_matches_all(
    title: str,
    ingredients: str,
    tags: list[str],
    tokens: list[str],
) -> bool:
    """Every non-empty token must match title, ingredients, or tags."""
    required = [t.strip() for t in tokens if t and t.strip()]
    if not required:
        return False
    return all(_field_matches(title, ingredients, tags, t) for t in required)


def matched_token_labels(
    title: str,
    ingredients: str,
    tags: list[str],
    tokens: list[str],
) -> list[str]:
    """Ordered tokens that match this recipe (preserves caller spelling)."""
    labels: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        label = (token or "").strip()
        if not label:
            continue
        key = label.casefold()
        if key in seen:
            continue
        if _field_matches(title, ingredients, tags, label):
            labels.append(label)
            seen.add(key)
    return labels


def commit_terms(text: str) -> list[str]:
    """Terms to turn into chips when the user presses Enter.

    A single term becomes one chip. Comma-separated text (e.g. a paste)
    commits every non-empty trimmed segment.
    """
    raw = text or ""
    if "," not in raw:
        label = raw.strip()
        return [label] if label else []
    return [p.strip() for p in raw.split(",") if p.strip()]


def merge_chips(existing: list[str], new: list[str]) -> list[str]:
    """Append new chips in order, case-insensitive dedupe (keep first spelling)."""
    result: list[str] = []
    seen: set[str] = set()
    for chip in list(existing) + list(new):
        label = (chip or "").strip()
        if not label:
            continue
        key = label.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(label)
    return result


def active_tokens(chips: list[str], live_text: str) -> list[str]:
    """Chips plus non-empty live search text as required tokens."""
    tokens = merge_chips([], chips)
    live = (live_text or "").strip()
    if live:
        tokens = merge_chips(tokens, [live])
    return tokens
