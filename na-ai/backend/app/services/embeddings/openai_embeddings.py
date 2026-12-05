from functools import lru_cache
from typing import List

from sentence_transformers import SentenceTransformer

from app.core.config import get_settings


class ConfigurationError(RuntimeError):
    """Raised when a local AI model or configuration is unavailable."""


@lru_cache(maxsize=1)
def _get_local_embedding_model() -> SentenceTransformer:
    settings = get_settings()
    return SentenceTransformer(settings.LOCAL_EMBEDDING_MODEL)


def generate_embeddings(texts: List[str], batch_size: int = 64) -> List[List[float]]:
    """Generate normalized local embeddings using SentenceTransformers (zero external API keys)."""
    if not texts:
        return []
    model = _get_local_embedding_model()
    cleaned = [t.replace("\n", " ").strip() or " " for t in texts]
    vectors = model.encode(
        cleaned,
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return [vec.tolist() for vec in vectors]
