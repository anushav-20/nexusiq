"""Deterministic feature-hashing embeddings (no model download, no network).
Swap `embed_text` for a hosted embedding model without touching the storage or search code:
only the dimension (`vectortype.DIM`) has to match."""
import hashlib
import math
import re

from .vectortype import DIM


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return words + [f"{a}_{b}" for a, b in zip(words, words[1:])]


def embed_text(text: str) -> list[float]:
    vec = [0.0] * DIM
    for tok in _tokens(text):
        h = hashlib.md5(tok.encode()).digest()
        idx = int.from_bytes(h[:4], "big") % DIM
        vec[idx] += 1.0 if h[4] % 2 == 0 else -1.0
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec] if norm else vec


def _bucket(n, edges, labels):
    for e, l in zip(edges, labels):
        if n < e:
            return l
    return labels[-1]


def company_text(c) -> str:
    parts = [c.name or "", c.industry or "", c.industry or "", c.country or "", c.summary or ""]
    if c.employee_count:
        parts.append("size_" + _bucket(c.employee_count, [50, 250, 1000], ["small", "mid", "large", "enterprise"]))
    if c.funding_total:
        parts.append("funding_" + _bucket(c.funding_total, [5e6, 25e6], ["seed", "growth", "late"]))
    if c.open_roles and c.open_roles >= 5:
        parts.append("hiring_fast")
    return " ".join(parts)


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0
