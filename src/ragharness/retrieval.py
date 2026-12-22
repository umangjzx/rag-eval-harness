"""Three retrievers with no model download: BM25, TF-IDF cosine, and reciprocal-rank fusion of both."""
from __future__ import annotations

import math
from collections import Counter

from .chunker import Chunk
from .text import tokenize


class Index:
    """Shared statistics: tokenised chunks, document frequencies, IDF."""

    def __init__(self, chunks: list[Chunk]):
        if not chunks:
            raise ValueError("cannot index an empty corpus")
        self.chunks = chunks
        self.pos = {c.id: i for i, c in enumerate(chunks)}
        self.tokens = [tokenize(c.context) for c in chunks]
        self.tf = [Counter(t) for t in self.tokens]
        self.n = len(chunks)
        df: Counter = Counter()
        for tf in self.tf:
            df.update(tf.keys())
        self.df = df
        self.avg_len = sum(len(t) for t in self.tokens) / self.n or 1.0
        self.postings: dict[str, list[int]] = {}
        for i, tf in enumerate(self.tf):
            for term in tf:
                self.postings.setdefault(term, []).append(i)

    def idf(self, term: str) -> float:
        """Smoothed IDF; a term never seen in the corpus gets the maximum."""
        return math.log(1 + (self.n - self.df.get(term, 0) + 0.5) / (self.df.get(term, 0) + 0.5))


class BM25:
    name = "bm25"

    def __init__(self, index: Index, k1: float = 1.5, b: float = 0.75):
        self.ix, self.k1, self.b = index, k1, b

    def search(self, query: str, k: int = 5) -> list[tuple[int, float]]:
        ix = self.ix
        scores: dict[int, float] = {}
        for term in set(tokenize(query)):
            idf = ix.idf(term)
            for i in ix.postings.get(term, ()):
                f = ix.tf[i][term]
                norm = 1 - self.b + self.b * len(ix.tokens[i]) / ix.avg_len
                scores[i] = scores.get(i, 0.0) + idf * f * (self.k1 + 1) / (f + self.k1 * norm)
        return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:k]


class TfIdf:
    name = "tfidf"

    def __init__(self, index: Index):
        self.ix = index
        self.vecs: list[dict[str, float]] = []
        self.norms: list[float] = []
        for tf in index.tf:
            v = {t: (1 + math.log(c)) * index.idf(t) for t, c in tf.items()}
            self.vecs.append(v)
            self.norms.append(math.sqrt(sum(x * x for x in v.values())) or 1.0)

    def search(self, query: str, k: int = 5) -> list[tuple[int, float]]:
        ix = self.ix
        q = {t: (1 + math.log(c)) * ix.idf(t) for t, c in Counter(tokenize(query)).items()}
        qn = math.sqrt(sum(x * x for x in q.values())) or 1.0
        scores: dict[int, float] = {}
        for t, w in q.items():
            for i in ix.postings.get(t, ()):
                scores[i] = scores.get(i, 0.0) + w * self.vecs[i][t]
        ranked = [(i, s / (qn * self.norms[i])) for i, s in scores.items()]
        return sorted(ranked, key=lambda kv: (-kv[1], kv[0]))[:k]


class Hybrid:
    """Reciprocal rank fusion (k=60) of BM25 and TF-IDF."""

    name = "hybrid"

    def __init__(self, index: Index, depth: int = 30, rrf_k: int = 60):
        self.parts = [BM25(index), TfIdf(index)]
        self.depth, self.rrf_k = depth, rrf_k

    def search(self, query: str, k: int = 5) -> list[tuple[int, float]]:
        fused: dict[int, float] = {}
        for r in self.parts:
            for rank, (i, _) in enumerate(r.search(query, self.depth)):
                fused[i] = fused.get(i, 0.0) + 1.0 / (self.rrf_k + rank + 1)
        return sorted(fused.items(), key=lambda kv: (-kv[1], kv[0]))[:k]


def doc_aliases(chunks: list[Chunk]) -> dict[str, set[str]]:
    """Words that name exactly one document (from its file name and its title). A question that uses one is asking about that document."""
    names: dict[str, set[str]] = {}
    for c in chunks:
        toks = set(tokenize(c.doc.removesuffix(".md").replace("-", " ").replace("_", " ")))
        names.setdefault(c.doc, set()).update(toks)
        if c.id.endswith("#0"):  # the first chunk usually opens with the project's title
            names[c.doc].update(tokenize(c.text.split("\n", 1)[0]))
    count: dict[str, int] = {}
    for toks in names.values():
        for t in toks:
            count[t] = count.get(t, 0) + 1
    return {doc: {t for t in toks if count[t] == 1} for doc, toks in names.items()}


class DocAware:
    """Wraps a retriever: if the question names a document, that document's chunks are ranked first (stable otherwise)."""

    def __init__(self, base, index: Index):
        self.base, self.ix = base, index
        self.name = base.name + "+doc"
        self.aliases = doc_aliases(index.chunks)

    def search(self, query: str, k: int = 5) -> list[tuple[int, float]]:
        q = set(tokenize(query))
        named = {d for d, a in self.aliases.items() if a & q}
        ranked = self.base.search(query, max(k, 40))
        if named:
            ranked = [r for r in ranked if self.ix.chunks[r[0]].doc in named] + [r for r in ranked if self.ix.chunks[r[0]].doc not in named]
        return ranked[:k]


def coverage(index: Index, query: str, chunk_i: int) -> float:
    """Share of the question's information (IDF-weighted) that one chunk contains. 0 to 1.

    A question about something the corpus has never seen scores low because its rare terms are missing from
    every chunk. This is the confidence signal behind refusal.
    """
    terms = set(tokenize(query))
    if not terms:
        return 0.0
    total = sum(index.idf(t) for t in terms)
    have = sum(index.idf(t) for t in terms if t in index.tf[chunk_i])
    return have / total if total else 0.0


def build(chunks: list[Chunk]):
    ix = Index(chunks)
    base = {"bm25": BM25(ix), "tfidf": TfIdf(ix), "hybrid": Hybrid(ix)}
    return ix, {**base, **{f"{n}+doc": DocAware(r, ix) for n, r in base.items()}}
