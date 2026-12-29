import json
import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import httpx
import numpy as np

from app.core.config import get_settings
from app.rag.chunker import KBChunk, chunk_knowledge_base, compute_content_hash
from app.services.gemini_service import gemini_service


_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9\+\#\.\-]{1,}")
_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "what", "when", "where", "which", "who",
    "whom", "how", "why", "can", "will", "would", "could", "should", "about",
    "into", "your", "you", "our", "their", "they", "them", "been", "being",
    "does", "did", "doing", "also", "more", "than", "then", "there", "here",
    "very", "just", "over", "such", "only", "some", "any", "all", "its",
}


def _tokenize(text: str) -> List[str]:
    return [t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS and len(t) > 1]


def _l2_normalize(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    return matrix / norms


@dataclass
class RetrievedChunk:
    chunk: KBChunk
    score: float
    semantic_score: float
    keyword_score: float


class HybridRAGPipeline:
    """
    Lightweight Serverless-Ready Hybrid RAG Pipeline:
    - Primary semantic search: Google Gemini Embeddings (`gemini-embedding-001`) + L2-normalized numpy cosine similarity
    - Keyword search: BM25Okapi (via rank-bm25) with built-in Okapi BM25 fallback
    - Explicit degraded-mode reporting: never silently hides semantic embedding failures
    """

    def __init__(self) -> None:
        self.chunks: List[KBChunk] = []
        self.content_hash: Optional[str] = None
        self.last_indexed_at: Optional[str] = None
        self.vector_backend: str = "uninitialized"
        self.degraded: bool = False
        self.degraded_reason: Optional[str] = None
        self.last_query_embedding_tokens: int = 0
        self._chunk_matrix: Optional[np.ndarray] = None
        self._bm25 = None
        self._tokenized_corpus: List[List[str]] = []
        self._doc_freqs: Dict[str, int] = {}
        self._avg_doc_len: float = 0.0
        self._initialized = False

    def _kb_path(self) -> Path:
        settings = get_settings()
        p = Path(settings.alumnx_kb_local_path)
        if p.exists():
            return p
        fallback = Path(__file__).resolve().parent.parent / "data" / "knowledge_base.txt"
        return fallback if fallback.exists() else p

    def _index_dir(self) -> Path:
        settings = get_settings()
        if os.environ.get("VERCEL"):
            p = Path("/tmp/alumnx_rag_index")
        else:
            p = Path(settings.faiss_index_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _build_bm25(self) -> None:
        self._tokenized_corpus = [_tokenize(c.text) for c in self.chunks]
        n_docs = len(self._tokenized_corpus)
        self._avg_doc_len = (
            sum(len(d) for d in self._tokenized_corpus) / n_docs if n_docs else 0.0
        )
        df: Dict[str, int] = Counter()
        for doc in self._tokenized_corpus:
            for term in set(doc):
                df[term] += 1
        self._doc_freqs = dict(df)

        try:
            from rank_bm25 import BM25Okapi

            self._bm25 = BM25Okapi(self._tokenized_corpus) if n_docs else None
        except Exception:
            self._bm25 = None

    def _bm25_scores(self, query_tokens: List[str]) -> List[float]:
        if not self.chunks or not query_tokens:
            return [0.0] * len(self.chunks)
        if self._bm25 is not None:
            raw_scores = self._bm25.get_scores(query_tokens)
            return [max(0.0, float(s)) for s in raw_scores]

        n_docs = len(self._tokenized_corpus)
        k1, b = 1.5, 0.75
        scores: List[float] = []
        for doc in self._tokenized_corpus:
            doc_len = len(doc)
            tf = Counter(doc)
            s = 0.0
            for q in query_tokens:
                if q not in tf:
                    continue
                freq = tf[q]
                df = self._doc_freqs.get(q, 0)
                idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
                denom = freq + k1 * (1 - b + b * (doc_len / (self._avg_doc_len or 1.0)))
                s += idf * (freq * (k1 + 1)) / (denom or 1.0)
            scores.append(max(0.0, s))
        return scores

    def _save_metadata(self) -> None:
        try:
            idx_dir = self._index_dir()
            meta_path = idx_dir / "metadata.json"
            payload = {
                "content_hash": self.content_hash,
                "last_indexed_at": self.last_indexed_at,
                "vector_backend": self.vector_backend,
                "degraded": self.degraded,
                "degraded_reason": self.degraded_reason,
                "chunk_count": len(self.chunks),
                "chunks": [c.to_dict() for c in self.chunks],
            }
            meta_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            if self._chunk_matrix is not None:
                np.savez_compressed(idx_dir / "embeddings.npz", matrix=self._chunk_matrix)
        except OSError:
            pass

    def _try_load_cached_index(self, expected_hash: str) -> bool:
        try:
            idx_dir = self._index_dir()
            meta_path = idx_dir / "metadata.json"
            emb_path = idx_dir / "embeddings.npz"
            if not meta_path.exists():
                return False
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("content_hash") != expected_hash:
                return False
            self.chunks = [KBChunk(**c) for c in meta.get("chunks", [])]
            self.content_hash = meta.get("content_hash")
            self.last_indexed_at = meta.get("last_indexed_at")
            self._build_bm25()

            if emb_path.exists():
                with np.load(emb_path) as data:
                    mat = data["matrix"]
                if mat.shape[0] == len(self.chunks):
                    self._chunk_matrix = mat
                    self.vector_backend = "gemini-embeddings+bm25"
                    self.degraded = False
                    self.degraded_reason = None
                    return True
            # If cached index had no embeddings and Gemini is now configured, rebuild semantic vectors.
            if get_settings().is_gemini_configured:
                return False
            self._chunk_matrix = None
            self.vector_backend = meta.get("vector_backend", "bm25-degraded")
            self.degraded = bool(meta.get("degraded", True))
            self.degraded_reason = meta.get("degraded_reason")
            return True
        except Exception:
            return False

    def _embed_chunks_with_gemini(self) -> None:
        settings = get_settings()
        if not self.chunks:
            self._chunk_matrix = None
            return
        if not settings.is_gemini_configured:
            self._chunk_matrix = None
            self.vector_backend = "bm25-degraded"
            self.degraded = True
            self.degraded_reason = "GEMINI_API_KEY is not configured; semantic embeddings are disabled."
            return

        texts = [c.text for c in self.chunks]
        vectors, _tokens, err = gemini_service.embed_texts(texts, model=settings.embedding_model)
        if vectors is not None:
            arr = np.asarray(vectors, dtype="float32")
            self._chunk_matrix = _l2_normalize(arr)
            self.vector_backend = "gemini-embeddings+bm25"
            self.degraded = False
            self.degraded_reason = None
        else:
            self._chunk_matrix = None
            self.vector_backend = "bm25-degraded"
            self.degraded = True
            self.degraded_reason = err or "Gemini embedding generation failed."

    def build_index(self, *, force_rebuild: bool = False) -> dict:
        settings = get_settings()
        kb_path = self._kb_path()
        if not kb_path.exists():
            self.chunks = []
            self._chunk_matrix = None
            self.vector_backend = "missing-knowledge-base"
            self.degraded = True
            self.degraded_reason = "Knowledge base file not found."
            self._initialized = True
            return self.status()

        raw_text = kb_path.read_text(encoding="utf-8")
        content_hash = compute_content_hash(raw_text)

        if not force_rebuild and self._try_load_cached_index(content_hash):
            self._initialized = True
            return self.status()

        self.chunks = chunk_knowledge_base(
            raw_text,
            source_url=settings.alumnx_kb_doc_url,
            chunk_size=settings.rag_chunk_size,
            chunk_overlap=settings.rag_chunk_overlap,
        )
        self.content_hash = content_hash
        self.last_indexed_at = datetime.now(timezone.utc).isoformat()
        self._build_bm25()
        self._embed_chunks_with_gemini()
        self._save_metadata()
        self._initialized = True
        return self.status()

    def ensure_initialized(self) -> None:
        if not self._initialized:
            self.build_index(force_rebuild=False)

    async def sync_from_google_docs(self) -> dict:
        """Fetch latest text export from the configured Google Doc URL and re-index if changed."""
        settings = get_settings()
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            resp = await client.get(settings.alumnx_kb_export_url)
            resp.raise_for_status()
            content = resp.text.strip()
        if len(content) < 100:
            raise ValueError("Fetched Knowledge Base document appears unexpectedly empty.")
        kb_path = self._kb_path()
        kb_path.parent.mkdir(parents=True, exist_ok=True)
        kb_path.write_text(content, encoding="utf-8")
        return self.build_index(force_rebuild=True)

    def retrieve(self, query: str, *, top_k: Optional[int] = None) -> List[RetrievedChunk]:
        self.ensure_initialized()
        self.last_query_embedding_tokens = 0
        if not self.chunks or not query.strip():
            return []

        settings = get_settings()
        k = top_k or settings.rag_top_k
        alpha = settings.rag_hybrid_alpha

        # Keyword scores (BM25)
        q_tokens = _tokenize(query)
        kw_raw = self._bm25_scores(q_tokens)
        kw_max = max(kw_raw) if kw_raw else 0.0
        kw_norm = [s / kw_max if kw_max > 0 else 0.0 for s in kw_raw]

        # Semantic scores (Gemini Embeddings + cosine similarity)
        sem_norm = [0.0] * len(self.chunks)
        has_semantic = False

        if self._chunk_matrix is None and settings.is_gemini_configured:
            self._embed_chunks_with_gemini()

        if self._chunk_matrix is not None:
            q_vecs, q_tok, err = gemini_service.embed_texts([query], model=settings.embedding_model)
            self.last_query_embedding_tokens = q_tok
            if q_vecs is not None and len(q_vecs) == 1:
                q_arr = _l2_normalize(np.asarray(q_vecs, dtype="float32"))[0]
                sims = self._chunk_matrix @ q_arr
                sem_norm = [max(0.0, float(s)) for s in sims]
                has_semantic = True
                self.degraded = False
                self.degraded_reason = None
                self.vector_backend = "gemini-embeddings+bm25"
            else:
                # Never silently hide semantic embedding failures
                self.degraded = True
                self.degraded_reason = err or "Query embedding failed; degraded to BM25-only retrieval."
                self.vector_backend = "bm25-degraded"

        results: List[RetrievedChunk] = []
        q_lower = query.lower()
        for idx, chunk in enumerate(self.chunks):
            if has_semantic:
                combined = alpha * sem_norm[idx] + (1.0 - alpha) * kw_norm[idx]
            else:
                combined = kw_norm[idx]
            if chunk.section.lower() in q_lower and len(chunk.section) > 4:
                combined = min(1.0, combined + 0.12)
            results.append(
                RetrievedChunk(
                    chunk=chunk,
                    score=round(combined, 4),
                    semantic_score=round(sem_norm[idx], 4),
                    keyword_score=round(kw_norm[idx], 4),
                )
            )

        results.sort(key=lambda r: r.score, reverse=True)
        nonzero = [r for r in results if r.score > 0.0]
        return (nonzero if nonzero else results)[:k]

    def status(self) -> dict:
        settings = get_settings()
        return {
            "doc_url": settings.alumnx_kb_doc_url,
            "local_file_exists": self._kb_path().exists(),
            "indexed_chunks": len(self.chunks),
            "embedding_model": settings.embedding_model,
            "vector_backend": self.vector_backend,
            "degraded": self.degraded,
            "degraded_reason": self.degraded_reason,
            "last_indexed_at": self.last_indexed_at,
            "content_hash": self.content_hash,
        }


rag_pipeline = HybridRAGPipeline()
