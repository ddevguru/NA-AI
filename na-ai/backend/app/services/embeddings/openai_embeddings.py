import hashlib
import math
import re
from functools import lru_cache
from typing import List

from app.core.config import get_settings


class ConfigurationError(RuntimeError):
    """Raised when a local AI model or configuration is unavailable."""


@lru_cache(maxsize=1)
def _get_local_embedding_model():
    from sentence_transformers import SentenceTransformer

    settings = get_settings()
    return SentenceTransformer(settings.LOCAL_EMBEDDING_MODEL)


def _lightweight_hash_embedding(text: str, dims: int = 384) -> List[float]:
    """
    Ultra-low-RAM (<2 MB) 384-dim feature-hashing embedding over word unigrams,
    bigrams, and character trigrams. Ideal for 512 MB RAM containers (Render Free Tier).
    """
    vec = [0.0] * dims
    words = re.findall(r"[a-z0-9]+", text.lower())
    features: List[str] = list(words)
    features.extend(f"{words[i]}_{words[i+1]}" for i in range(len(words) - 1))
    for w in words:
        if len(w) >= 4:
            features.extend(w[i : i + 3] for i in range(len(w) - 2))

    for feat in features:
        h = int(hashlib.blake2b(feat.encode("utf-8"), digest_size=8).hexdigest(), 16)
        idx = h % dims
        sign = 1.0 if ((h >> 1) & 1) == 0 else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


def generate_embeddings(texts: List[str], batch_size: int = 64) -> List[List[float]]:
    """Generate normalized local embeddings (SentenceTransformers or lightweight 512MB-safe mode)."""
    if not texts:
        return []
    settings = get_settings()
    if settings.EMBEDDING_BACKEND.lower() == "lightweight":
        return [
            _lightweight_hash_embedding(t, dims=settings.EMBEDDING_DIMENSIONS)
            for t in texts
        ]

    model = _get_local_embedding_model()
    cleaned = [t.replace("\n", " ").strip() or " " for t in texts]
    vectors = model.encode(
        cleaned,
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return [vec.tolist() for vec in vectors]
