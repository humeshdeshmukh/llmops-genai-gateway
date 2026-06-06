"""
cache_handler.py — Qdrant Semantic Cache Handler

In production this connects to a real Qdrant vector DB instance.
For local simulation, this module provides the same interface
backed by an in-memory cosine similarity lookup.

Usage:
    from cache_handler import SemanticCache
    cache = SemanticCache(threshold=0.92)
    hit = cache.lookup("How do I reset my password?")
    if hit:
        return hit["answer"]
    else:
        response = call_llm(prompt)
        cache.store(prompt, response)
"""

import math
import hashlib
import random
from typing import Optional, Dict, List, Any
from datetime import datetime


class SemanticCache:
    """
    Simulates a Qdrant vector DB semantic cache.
    
    In production, replaces the in-memory store with:
        from qdrant_client import QdrantClient
        client = QdrantClient(host="qdrant-service", port=6333)
    """

    def __init__(self, threshold: float = 0.92, embedding_dim: int = 1536):
        self.threshold = threshold
        self.embedding_dim = embedding_dim
        self._store: List[Dict[str, Any]] = []

    def _embed(self, text: str) -> List[float]:
        """
        Deterministic pseudo-embedding for simulation.
        In production: call OpenAI text-embedding-ada-002 or a local embedding model.
        """
        seed = int(hashlib.md5(text.lower().strip().encode()).hexdigest(), 16) % (2**32)
        rng = random.Random(seed)
        vec = [rng.gauss(0, 1) for _ in range(8)]
        # L2 normalize
        mag = math.sqrt(sum(x**2 for x in vec))
        return [x / mag for x in vec] if mag > 0 else vec

    def _cosine_similarity(self, a: List[float], b: List[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        mag_a = math.sqrt(sum(x**2 for x in a))
        mag_b = math.sqrt(sum(x**2 for x in b))
        if mag_a == 0 or mag_b == 0:
            return 0.0
        return dot / (mag_a * mag_b)

    def lookup(self, prompt: str) -> Optional[Dict[str, Any]]:
        """
        Search the cache for a semantically similar prompt.
        Returns the cached entry + similarity score if above threshold, else None.
        """
        query_vec = self._embed(prompt)
        best_score = 0.0
        best_entry = None

        for entry in self._store:
            score = self._cosine_similarity(query_vec, entry["embedding"])
            if score > best_score:
                best_score = score
                best_entry = entry

        if best_score >= self.threshold and best_entry:
            best_entry["last_hit"] = datetime.utcnow().isoformat()
            best_entry["hit_count"] += 1
            return {
                "answer": best_entry["answer"],
                "similarity": round(best_score, 4),
                "cache_id": best_entry["id"],
                "original_question": best_entry["question"],
            }

        return None

    def store(self, prompt: str, answer: str, model_id: str = "unknown") -> str:
        """
        Vectorize and store a new Q&A pair in the cache.
        Returns the cache entry ID.
        """
        embedding = self._embed(prompt)
        entry_id = f"cache-{hashlib.md5(prompt.encode()).hexdigest()[:8]}"

        # Upsert: replace if ID already exists
        for i, e in enumerate(self._store):
            if e["id"] == entry_id:
                self._store[i]["answer"] = answer
                return entry_id

        self._store.append({
            "id": entry_id,
            "question": prompt,
            "answer": answer,
            "embedding": embedding,
            "model_id": model_id,
            "hit_count": 0,
            "created_at": datetime.utcnow().isoformat(),
            "last_hit": None,
        })

        # Evict oldest if over capacity
        if len(self._store) > 1000:
            self._store.pop(0)

        return entry_id

    def flush(self) -> int:
        count = len(self._store)
        self._store.clear()
        return count

    def list_entries(self) -> List[Dict]:
        return [
            {k: v for k, v in e.items() if k != "embedding"}
            for e in self._store
        ]

    def stats(self) -> Dict[str, Any]:
        total_hits = sum(e["hit_count"] for e in self._store)
        return {
            "total_entries": len(self._store),
            "total_cache_hits": total_hits,
            "threshold": self.threshold,
        }
