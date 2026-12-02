"""Lightweight Retrieval-Augmented Generation (RAG) retriever over knowledge_base.json."""

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from app.config import BASE_DIR

KB_PATH: Path = BASE_DIR / "data" / "knowledge_base.json"
TOKEN_PATTERN = re.compile(r"[a-z0-9]+")

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "for",
    "from", "how", "i", "in", "is", "it", "me", "my", "of", "on", "or",
    "tell", "that", "the", "this", "to", "what", "when", "where", "which",
    "who", "will", "with", "you", "your",
}


def tokenize(text: str) -> list[str]:
    """Lowercase and split text into meaningful alphanumeric tokens."""
    return [t for t in TOKEN_PATTERN.findall(text.lower()) if t not in STOP_WORDS]


def load_knowledge_base() -> list[dict[str, Any]]:
    """Load structured business & course FAQ documents from disk."""
    with open(KB_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def retrieve_context(query: str, top_k: int = 3) -> list[dict[str, Any]]:
    """Retrieve the top-K most relevant knowledge chunks using TF-IDF cosine similarity."""
    docs = load_knowledge_base()
    query_tokens = tokenize(query)
    if not query_tokens:
        return docs[:top_k]

    doc_tokens_list: list[list[str]] = []
    doc_freq: Counter[str] = Counter()

    for doc in docs:
        combined = f"{doc['topic']} {doc['content']} " + " ".join(doc.get("keywords", [])) * 2
        tokens = tokenize(combined)
        doc_tokens_list.append(tokens)
        for unique_tok in set(tokens):
            doc_freq[unique_tok] += 1

    total_docs = len(docs)
    query_tf = Counter(query_tokens)

    def tfidf_vector(tf_counts: Counter[str]) -> dict[str, float]:
        vec: dict[str, float] = {}
        for term, count in tf_counts.items():
            idf = math.log((total_docs + 1) / (doc_freq.get(term, 0) + 1)) + 1.0
            vec[term] = count * idf
        return vec

    def cosine_sim(v1: dict[str, float], v2: dict[str, float]) -> float:
        dot = sum(v1[t] * v2[t] for t in v1 if t in v2)
        mag1 = math.sqrt(sum(val * val for val in v1.values()))
        mag2 = math.sqrt(sum(val * val for val in v2.values()))
        if mag1 == 0 or mag2 == 0:
            return 0.0
        return dot / (mag1 * mag2)

    q_vec = tfidf_vector(query_tf)
    scored: list[tuple[float, dict[str, Any]]] = []

    for doc, d_tokens in zip(docs, doc_tokens_list):
        d_vec = tfidf_vector(Counter(d_tokens))
        score = cosine_sim(q_vec, d_vec)
        if score > 0:
            scored.append((score, doc))

    scored.sort(key=lambda item: item[0], reverse=True)
    if not scored:
        return docs[:2]
    return [doc for _, doc in scored[:top_k]]
