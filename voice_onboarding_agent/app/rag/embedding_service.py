import hashlib
import math
import os
import re
import time


def unit(vector):
    norm = math.hypot(*vector)
    if not norm or not math.isfinite(norm):
        raise ValueError("Invalid embedding")
    return [v / norm for v in vector]


class EmbeddingService:
    def __init__(self, provider=None, model=None, dimensions=None, client=None):
        self.provider = provider or os.getenv("AGENT2_PROVIDER", "mock")
        if self.provider not in ("openai", "mock"):
            raise ValueError("Unsupported embedding provider")
        self.model = model or os.getenv("AGENT2_MODEL", "text-embedding-3-small")
        self.size = int(dimensions or os.getenv("AGENT2_DIMENSIONS", "512"))
        if not 8 <= self.size <= 4096:
            raise ValueError("Invalid dimensions")
        self.version = f"{self.provider}:{self.model}:{self.size}:1"
        self.client = client

    def _mock(self, text):
        vector = [0] * self.size
        for word in re.findall(r"\w+", text.lower()):
            vector[int(hashlib.sha256(word.encode()).hexdigest(), 16) % self.size] += 1
        return vector

    def batch(self, texts):
        unique = list(dict.fromkeys(texts))
        if not unique:
            return {}
        if self.provider == "mock":
            vectors = [self._mock(t) for t in unique]
        else:
            if self.client is None:
                from openai import OpenAI
                self.client = OpenAI(timeout=12, max_retries=0)
            for attempt in range(3):
                try:
                    result = self.client.embeddings.create(
                        model=self.model, dimensions=self.size, input=unique)
                    vectors = [r.embedding for r in sorted(result.data, key=lambda r: r.index)]
                    break
                except Exception as exc:
                    if attempt == 2 or getattr(exc, "status_code", None) in (400, 401, 403):
                        raise RuntimeError("Embedding request failed") from None
                    time.sleep(0.25 * 2**attempt)
        if len(vectors) != len(unique) or any(len(v) != self.size for v in vectors):
            raise ValueError("Embedding shape mismatch")
        return dict(zip(unique, map(unit, vectors)))
