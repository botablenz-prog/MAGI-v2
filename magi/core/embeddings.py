"""
magi/core/embeddings.py

Module-level cache for the sentence-transformers model.
Both DisagreementScorer and MinorityReportBuilder import get_model()
so the model is loaded once per process, not once per call.
"""

from __future__ import annotations

_model = None


def get_model():
    """Return the cached SentenceTransformer instance, loading it on first call."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model
