from __future__ import annotations

import hashlib


def compute_content_hash(content: str) -> str:
    """Compute a deterministic SHA-256 hash after normalizing line endings."""
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
