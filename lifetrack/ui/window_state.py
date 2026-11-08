"""窗口几何的存储编解码：base64 存进 settings 表，损坏时安全回退。"""
from __future__ import annotations

import base64
import binascii


def encode_geometry(data: bytes) -> str:
    return base64.b64encode(bytes(data)).decode("ascii")


def decode_geometry(value: str, expected_size: int | None = None) -> bytes | None:
    if not value:
        return None
    try:
        raw = base64.b64decode(value.encode("ascii"), validate=True)
    except (binascii.Error, UnicodeEncodeError, ValueError):
        return None
    if not raw:
        return None
    if expected_size is not None and len(raw) != expected_size:
        return None
    return raw
