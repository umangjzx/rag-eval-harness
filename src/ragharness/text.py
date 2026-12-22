"""Tokenising and light normalisation shared by every retriever."""
from __future__ import annotations

import re

STOPWORDS = frozenset(["a", "an", "the", "and", "or", "but", "if", "of", "to", "in", "on", "at", "by", "for", "from", "with", "without", "as", "is", "are", "was", "were", "be", "been", "being", "it", "its", "this", "that", "these", "those", "which", "who", "whom", "what", "when", "where", "why", "how", "do", "does", "did", "done", "not", "no", "can", "could", "should", "would", "will", "may", "might", "must", "has", "have", "had", "having", "there", "their", "they", "them", "i", "you", "he", "she", "we", "our", "your", "his", "her", "than", "then", "so", "such", "into", "over", "under", "about", "also", "each", "per", "via", "use", "used", "using", "uses"])

_TOKEN = re.compile(r"[a-z0-9]+(?:[.,][0-9]+)*")


def stem(tok: str) -> str:
    """Very light plural stripping. Deliberately not a real stemmer: over-stemming merges unrelated words."""
    if len(tok) > 4 and tok.endswith("ies"):
        return tok[:-3] + "y"
    if len(tok) > 3 and tok.endswith("s") and not tok.endswith(("ss", "us", "is")):
        return tok[:-1]
    return tok


def tokenize(text: str, *, keep_stopwords: bool = False) -> list[str]:
    toks = [t.rstrip(".,") for t in _TOKEN.findall(text.lower())]
    if not keep_stopwords:
        toks = [t for t in toks if t and t not in STOPWORDS]
    return [stem(t) for t in toks if t]


def squash(text: str) -> str:
    """Collapse whitespace; used to compare quotes with chunk text."""
    return re.sub(r"\s+", " ", text).strip()
