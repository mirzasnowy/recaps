"""Embedding 384 dimensi (Bagian 9.4).

OnnxEmbedder: multilingual-e5-small ONNX, awalan query:/passage:,
normalisasi, batch 16. Dipakai bila EMBED_MODEL_DIR berisi model.onnx.
HashingEmbedder: fallback deterministik (token hashing + bigram) bila model
belum ada, supaya sistem tetap bekerja penuh. Nama embedder aktif tercatat
di config/readyz; mengganti model berarti membuat ulang semua vektor.
"""

import hashlib
import math
import os
import re
from pathlib import Path
from threading import Lock

from app.config import get_settings
from app.observability import get_logger

log = get_logger("recaps.embed")
DIM = 384
_TOKEN_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


class HashingEmbedder:
    name = "hashing-384-fallback"

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * DIM
        tokens = _tokens(text)
        features: list[tuple[str, float]] = [(t, 1.0) for t in tokens]
        features += [
            (f"{a} {b}", 0.5) for a, b in zip(tokens, tokens[1:], strict=False)
        ]
        for feature, weight in features:
            digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
            value = int.from_bytes(digest, "little")
            index = value % DIM
            sign = 1.0 if (value >> 63) & 1 else -1.0
            vec[index] += sign * weight
        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0:
            return vec
        return [v / norm for v in vec]

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)


class OnnxEmbedder:
    def __init__(self, model_dir: str):
        import numpy as np  # noqa: F401  (extra [ml])
        import onnxruntime as ort
        from transformers import AutoTokenizer

        self.name = get_settings().embed_model_name
        self.tok = AutoTokenizer.from_pretrained(model_dir)
        self.sess = ort.InferenceSession(
            os.path.join(model_dir, "model.onnx"), providers=["CPUExecutionProvider"]
        )
        self.input_names = {i.name for i in self.sess.get_inputs()}

    def _encode_batch(self, batch: list[str]):
        # XLM-R tokenizers omit segment IDs by default, but some E5 exports require them.
        enc = self.tok(
            batch, padding=True, truncation=True, max_length=512, return_tensors="np",
            return_token_type_ids="token_type_ids" in self.input_names,
        )
        feed = {name: enc[name] for name in self.input_names}
        return self.sess.run(None, feed)[0], enc["attention_mask"]

    def _embed(self, texts: list[str]) -> list[list[float]]:
        import numpy as np

        out: list[list[float]] = []
        for i in range(0, len(texts), 16):  # batch 16
            batch = texts[i : i + 16]
            hidden, attention = self._encode_batch(batch)
            mask = attention[..., None].astype(np.float32)
            pooled = (hidden * mask).sum(axis=1) / np.clip(mask.sum(axis=1), 1e-9, None)
            pooled = pooled / np.linalg.norm(pooled, axis=1, keepdims=True)
            out.extend(pooled.astype(float).tolist())
        return out

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return self._embed(["passage: " + t for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._embed(["query: " + text])[0]


_embedder = None
_verified_embedder = None
_probe_lock = Lock()


def get_embedder():
    global _embedder
    if _embedder is None:
        model_dir = get_settings().embed_model_dir
        if model_dir and (Path(model_dir) / "model.onnx").is_file():
            try:
                _embedder = OnnxEmbedder(model_dir)
            except Exception:
                if not get_settings().is_dev:
                    raise RuntimeError("Embedding model unavailable") from None
                log.exception("onnx_embedder_load_failed_fallback_hashing")
                _embedder = HashingEmbedder()
        elif get_settings().is_dev:
            _embedder = HashingEmbedder()
        else:
            raise RuntimeError("Embedding model unavailable")
        log.info("embedder_ready", embedder=_embedder.name)
    return _embedder


def embedding_ready() -> bool:
    """Verify the first real inference once per model in each API process."""
    global _verified_embedder
    with _probe_lock:
        model = get_embedder()
        if model is not _verified_embedder:
            vector = model.embed_query("readiness")
            if len(vector) != DIM or not math.isclose(math.hypot(*vector), 1.0, abs_tol=1e-4):
                return False
            _verified_embedder = model
        return True


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)
