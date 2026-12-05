"""Tính SHA-256 theo luồng để không phải nạp toàn bộ tệp vào bộ nhớ."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import BinaryIO


def compute_stream_sha256(stream: BinaryIO, *, chunk_size: int = 1024 * 1024) -> str:
    """Đọc luồng nhị phân từ vị trí hiện tại, trả SHA-256 dạng hex."""
    hasher = hashlib.sha256()
    for chunk in iter(lambda: stream.read(chunk_size), b""):
        hasher.update(chunk)
    return hasher.hexdigest()


def compute_file_sha256(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    """Mở tệp chỉ đọc, trả SHA-256 của toàn bộ nội dung."""
    with path.open("rb") as stream:
        return compute_stream_sha256(stream, chunk_size=chunk_size)
