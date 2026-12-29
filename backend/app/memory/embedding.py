"""Offline Sentence Transformers inference and a distinct lexical fallback."""

from __future__ import annotations

import hashlib
import logging
import math
import os
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
FILES = {
    "onnx/model.onnx": "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
}
DEFAULT_PATH = Path(__file__).resolve().parents[3] / ".data" / "memory-minilm"
DIMENSION = 384


def model_path() -> Path:
    return Path(os.getenv("NEDQ_MEMORY_MODEL_PATH") or DEFAULT_PATH)


def valid_file(path: Path, digest: str) -> bool:
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest() == digest


class MiniLM:
    """The pinned graph emits token states. Apply masked mean pooling and L2 normalization."""

    mode = "huggingface"
    model = MODEL
    model_version = REVISION
    version = f"minilm-mean-l2-256-v1:{REVISION}"

    def __init__(self, directory: Path):
        for name, digest in FILES.items():
            if not valid_file(directory / Path(name).name, digest):
                raise ValueError("Unexpected MiniLM file hash")
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.no_padding()
        self.tokenizer.enable_truncation(max_length=256)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(
            str(directory / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )

    def encode(self, text: str) -> bytes:
        import numpy as np

        tokens = self.tokenizer.encode(text)
        features = {
            "input_ids": np.asarray([tokens.ids], dtype=np.int64),
            "attention_mask": np.asarray([tokens.attention_mask], dtype=np.int64),
            "token_type_ids": np.asarray([tokens.type_ids], dtype=np.int64),
        }
        hidden = self.session.run(["last_hidden_state"], features)[0]
        mask = features["attention_mask"][..., None].astype(np.float32)
        pooled = (hidden * mask).sum(axis=1)[0] / mask.sum()
        norm = np.linalg.norm(pooled)
        if not np.isfinite(norm) or norm <= 0 or pooled.shape != (DIMENSION,):
            raise ValueError("Invalid MiniLM embedding")
        return (pooled / norm).astype("<f4").tobytes()

    @staticmethod
    def similarity(query: bytes, document: bytes) -> float:
        import numpy as np

        a, b = np.frombuffer(query, "<f4"), np.frombuffer(document, "<f4")
        score = float(a @ b)
        return min(score, 1.0) if math.isfinite(score) else 0.0


class Keyword:
    mode = "keyword"
    model = "Keyword cosine (local fallback)"
    model_version = "v1"
    version = "keyword-tf-v1"

    @staticmethod
    def encode(text: str) -> bytes:
        # Text is already sanitized. No dependency on the optional runtime.
        return " ".join(re.findall(r"[a-z0-9]{2,}", text.casefold())).encode()

    @staticmethod
    def similarity(query: bytes, document: bytes) -> float:
        a, b = Counter(query.split()), Counter(document.split())
        scale = math.hypot(*a.values()) * math.hypot(*b.values())
        return sum(count * b[key] for key, count in a.items()) / scale if scale else 0.0


def enabled() -> bool:
    return os.getenv("NEDQ_MEMORY_ENABLED", "1").lower() not in {"0", "no", "off", "false"}


@lru_cache(maxsize=2)
def _load(path: Path) -> MiniLM | Keyword:
    try:
        return MiniLM(path)
    except Exception as exc:  # noqa: BLE001 - native runtime errors vary by platform
        logging.getLogger(__name__).warning(
            "MiniLM unavailable (%s). Using local keyword retrieval.", type(exc).__name__
        )
        return Keyword()


def encoder() -> MiniLM | Keyword:
    return _load(model_path())
