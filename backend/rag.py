"""Retrieval over the SOP documents (the "R" in RAG) using TF-IDF.

Why it exists: answers about procedures must come from company documents, with the source shown.
TF-IDF needs no downloads or GPU and is easy to explain: words that are frequent in one chunk
but rare overall get a high weight; cosine similarity then ranks chunks against the question.
"""
from functools import lru_cache

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from backend.data_loader import ROOT

SOP_DIR = ROOT / "docs" / "sops"
# Below this similarity we say "I don't know" instead of showing an unrelated SOP.
MIN_SCORE = 0.08
# Words that appear in almost every question and say nothing about the topic.
STOP_WORDS = list(ENGLISH_STOP_WORDS) + ["procedure", "sop", "steps", "step", "handle", "process"]


def chunk_document(text, source):
    """Split one markdown file at its '## ' headings: one chunk per section."""
    parts = text.split("\n## ")
    title = parts[0].lstrip("# ").strip()
    chunks = []
    for part in parts[1:]:
        heading, _, body = part.partition("\n")
        chunks.append({"source": source, "title": title, "section": heading.strip(), "text": body.strip()})
    return chunks


def load_chunks(folder=SOP_DIR):
    """Chunk every SOP file in the folder."""
    chunks = []
    for path in sorted(folder.glob("*.md")):
        chunks += chunk_document(path.read_text(encoding="utf-8"), path.name)
    return chunks


@lru_cache(maxsize=1)
def build_index():
    """Fit TF-IDF once and reuse it."""
    chunks = load_chunks()
    # Title and heading are added to each chunk so a section still "knows" which SOP it belongs to.
    texts = [f"{c['title']} {c['title']} {c['section']} {c['text']}" for c in chunks]
    # ngram (1,2) lets phrases like "stock count" match; sublinear_tf stops repeats dominating.
    vectorizer = TfidfVectorizer(stop_words=STOP_WORDS, ngram_range=(1, 2), sublinear_tf=True)
    return vectorizer, vectorizer.fit_transform(texts), chunks


def retrieve(query, k=3):
    """Return the top-k chunks, each with its similarity score. Empty list if nothing matches."""
    vectorizer, matrix, chunks = build_index()
    # TF-IDF rows are normalised, so this dot product IS cosine similarity.
    scores = linear_kernel(vectorizer.transform([query]), matrix).ravel()
    best = scores.argsort()[::-1][:k]
    return [dict(chunks[i], score=round(float(scores[i]), 3)) for i in best if scores[i] >= MIN_SCORE]
