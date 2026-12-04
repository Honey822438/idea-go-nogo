"""Local embedding + rerank models (CPU, ONNX via fastembed). No external API calls."""
import threading
from functools import lru_cache

_lock = threading.Lock()

EMBED_MODEL = "BAAI/bge-small-en-v1.5"          # 384-d
RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"  # cross-encoder


@lru_cache
def embedder():
    from fastembed import TextEmbedding
    with _lock:
        return TextEmbedding(EMBED_MODEL)


@lru_cache
def reranker():
    from fastembed.rerank.cross_encoder import TextCrossEncoder
    with _lock:
        return TextCrossEncoder(RERANK_MODEL)


def embed(texts: list[str]) -> list[list[float]]:
    return [v.tolist() for v in embedder().embed(texts, batch_size=64)]


def embed_query(q: str) -> list[float]:
    return next(iter(embedder().query_embed([q]))).tolist()


def rerank(query: str, docs: list[str]) -> list[float]:
    return list(reranker().rerank(query, docs))


def warm_up() -> None:
    """Load both models once at startup so concurrent first requests do not race."""
    embed_query("warm up")
    rerank("warm up", ["warm up"])
