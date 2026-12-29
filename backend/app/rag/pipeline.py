import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import httpx

from app.core.config import get_settings
from app.rag.chunker import KBChunk, chunk_knowledge_base, compute_content_hash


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


@dataclass
class RetrievedChunk:
    chunk: KBChunk
    score: float
    semantic_score: float
    keyword_score: float


class HybridRAGPipeline:
    """
    Hybrid Retrieval-Augmented Generation pipeline:
    - Primary vector search: SentenceTransformers embeddings + FAISS IndexFlatIP (cosine sim)
    - Keyword search: BM25Okapi (via rank-bm25) with lightweight built-in BM25 fallback
    - Automatic change detection & re-indexing from local file or Google Docs export URL
    """

    def __init__(self) -> None:
        self.chunks: List[KBChunk] = []
        self.content_hash: Optional[str] = None
        self.last_indexed_at: Optional[str] = None
        self.vector_backend: str = "uninitialized"
        self._embedder = None
        self._faiss_index = None
        self._bm25 = None
        self._tokenized_corpus: List[List[str]] = []
        self._doc_freqs: Dict[str, int] = {}
        self._avg_doc_len: float = 0.0
        self._initialized = False

    def _kb_path(self) -> Path:
        settings = get_settings()
        return Path(settings.alumnx_kb_local_path)

    def _index_dir(self) -> Path:
        settings = get_settings()
        p = Path(settings.faiss_index_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _load_embedder(self):
        if self._embedder is not None:
            return self._embedder
        settings = get_settings()
        try:
            from sentence_transformers import SentenceTransformer

            self._embedder = SentenceTransformer(settings.embedding_model)
            return self._embedder
        except Exception:
            return None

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

        # Built-in Okapi BM25 fallback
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
        meta_path = self._index_dir() / "metadata.json"
        payload = {
            "content_hash": self.content_hash,
            "last_indexed_at": self.last_indexed_at,
            "vector_backend": self.vector_backend,
            "chunk_count": len(self.chunks),
            "chunks": [c.to_dict() for c in self.chunks],
        }
        meta_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _try_load_cached_index(self, expected_hash: str) -> bool:
        meta_path = self._index_dir() / "metadata.json"
        faiss_path = self._index_dir() / "index.faiss"
        if not meta_path.exists():
            return False
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("content_hash") != expected_hash:
                return False
            self.chunks = [KBChunk(**c) for c in meta.get("chunks", [])]
            self.content_hash = meta.get("content_hash")
            self.last_indexed_at = meta.get("last_indexed_at")
            self._build_bm25()

            if faiss_path.exists():
                import faiss

                self._faiss_index = faiss.read_index(str(faiss_path))
                self.vector_backend = "faiss+sentence-transformers"
            else:
                self._faiss_index = None
                self.vector_backend = meta.get("vector_backend", "bm25-fallback")
            return True
        except Exception:
            return False

    def build_index(self, *, force_rebuild: bool = False) -> dict:
        settings = get_settings()
        kb_path = self._kb_path()
        if not kb_path.exists():
            self.chunks = []
            self.vector_backend = "missing-knowledge-base"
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

        # Attempt FAISS + SentenceTransformers vector index
        self._faiss_index = None
        embedder = self._load_embedder()
        if embedder is not None and self.chunks:
            try:
                import faiss
                import numpy as np

                texts = [c.text for c in self.chunks]
                embeddings = embedder.encode(texts, normalize_embeddings=True, show_progress_bar=False)
                arr = np.asarray(embeddings, dtype="float32")
                index = faiss.IndexFlatIP(arr.shape[1])
                index.add(arr)
                self._faiss_index = index
                faiss.write_index(index, str(self._index_dir() / "index.faiss"))
                self.vector_backend = "faiss+sentence-transformers"
            except Exception:
                self._faiss_index = None
                self.vector_backend = "bm25-hybrid-fallback"
        else:
            self.vector_backend = "bm25-hybrid-fallback"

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

        # Semantic scores (FAISS + SentenceTransformers)
        sem_norm = [0.0] * len(self.chunks)
        has_semantic = False
        if self._faiss_index is not None:
            embedder = self._load_embedder()
            if embedder is not None:
                try:
                    import numpy as np

                    q_emb = embedder.encode([query], normalize_embeddings=True, show_progress_bar=False)
                    q_arr = np.asarray(q_emb, dtype="float32")
                    scores, indices = self._faiss_index.search(q_arr, len(self.chunks))
                    for score, idx in zip(scores[0], indices[0]):
                        if 0 <= idx < len(self.chunks):
                            # Cosine sim [-1, 1] -> [0, 1]
                            sem_norm[idx] = max(0.0, float(score))
                    has_semantic = True
                except Exception:
                    has_semantic = False

        results: List[RetrievedChunk] = []
        for idx, chunk in enumerate(self.chunks):
            if has_semantic:
                combined = alpha * sem_norm[idx] + (1.0 - alpha) * kw_norm[idx]
            else:
                combined = kw_norm[idx]
            # Boost exact phrase matches from section headers
            q_lower = query.lower()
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
        # Filter out pure zero matches only if we have non-zero results
        nonzero = [r for r in results if r.score > 0.0]
        selected = (nonzero if nonzero else results)[:k]
        return selected

    def status(self) -> dict:
        settings = get_settings()
        return {
            "doc_url": settings.alumnx_kb_doc_url,
            "local_file_exists": self._kb_path().exists(),
            "indexed_chunks": len(self.chunks),
            "embedding_model": settings.embedding_model,
            "vector_backend": self.vector_backend,
            "last_indexed_at": self.last_indexed_at,
            "content_hash": self.content_hash,
        }


rag_pipeline = HybridRAGPipeline()
