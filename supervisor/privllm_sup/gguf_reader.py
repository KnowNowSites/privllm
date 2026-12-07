"""Minimal GGUF metadata parser.

Reads the header and metadata KV section only. Skips tensor data and
large tokenizer arrays (tokens, merges, scores) for speed. This is NOT
a complete GGUF implementation — it is enough for audit purposes.
"""
from __future__ import annotations

import struct
from pathlib import Path
from typing import Any, BinaryIO


GGUF_MAGIC = b"GGUF"
SUPPORTED_VERSIONS = (2, 3)

# GGUF value type codes (v2/v3)
_VT_UINT8 = 0
_VT_INT8 = 1
_VT_UINT16 = 2
_VT_INT16 = 3
_VT_UINT32 = 4
_VT_INT32 = 5
_VT_FLOAT32 = 6
_VT_BOOL = 7
_VT_STRING = 8
_VT_ARRAY = 9
_VT_UINT64 = 10
_VT_INT64 = 11
_VT_FLOAT64 = 12

_FIXED_SIZES = {
    _VT_UINT8: 1, _VT_INT8: 1,
    _VT_UINT16: 2, _VT_INT16: 2,
    _VT_UINT32: 4, _VT_INT32: 4, _VT_FLOAT32: 4,
    _VT_BOOL: 1,
    _VT_UINT64: 8, _VT_INT64: 8, _VT_FLOAT64: 8,
}

# Arrays larger than this are returned as {"__skipped__": True, "count": N}
# to avoid parsing multi-second tokenizer data. Audit only needs counts.
_SKIP_ARRAY_THRESHOLD = 10_000


class GGUFParseError(Exception):
    pass


class GGUFMetadata:
    """Result of parsing a GGUF file's header and metadata KV section."""

    def __init__(self, path: Path, version: int, tensor_count: int, kv: dict[str, Any]):
        self.path = path
        self.version = version
        self.tensor_count = tensor_count
        self.metadata = kv

    def get(self, key: str, default: Any = None) -> Any:
        return self.metadata.get(key, default)

    def array_count(self, key: str) -> int | None:
        """Return element count for a skipped array, or None if not skipped."""
        v = self.metadata.get(key)
        if isinstance(v, dict) and v.get("__skipped__"):
            return v.get("count")
        if isinstance(v, list):
            return len(v)
        return None


def read_gguf_metadata(path: Path) -> GGUFMetadata:
    path = Path(path)
    if not path.exists():
        raise GGUFParseError(f"File not found: {path}")

    with open(path, "rb") as f:
        magic = f.read(4)
        if magic != GGUF_MAGIC:
            raise GGUFParseError(f"Not a GGUF file (magic={magic!r})")

        version = struct.unpack("<I", _read_exact(f, 4))[0]
        if version not in SUPPORTED_VERSIONS:
            raise GGUFParseError(f"Unsupported GGUF version: {version}")

        tensor_count = struct.unpack("<Q", _read_exact(f, 8))[0]
        kv_count = struct.unpack("<Q", _read_exact(f, 8))[0]

        if kv_count > 100_000:
            raise GGUFParseError(f"Unreasonable KV count: {kv_count}")

        metadata: dict[str, Any] = {}
        for _ in range(kv_count):
            key = _read_string(f)
            vtype = struct.unpack("<I", _read_exact(f, 4))[0]
            metadata[key] = _read_value(f, vtype)

    return GGUFMetadata(path=path, version=version, tensor_count=tensor_count, kv=metadata)


def _read_exact(f: BinaryIO, n: int) -> bytes:
    buf = f.read(n)
    if len(buf) != n:
        raise GGUFParseError(f"Unexpected EOF: wanted {n} bytes, got {len(buf)}")
    return buf


def _read_string(f: BinaryIO) -> str:
    length = struct.unpack("<Q", _read_exact(f, 8))[0]
    if length > 10_000_000:
        raise GGUFParseError(f"Unreasonable string length: {length}")
    raw = _read_exact(f, length)
    return raw.decode("utf-8", errors="replace")


def _read_value(f: BinaryIO, vtype: int) -> Any:
    if vtype == _VT_UINT8:
        return struct.unpack("<B", _read_exact(f, 1))[0]
    if vtype == _VT_INT8:
        return struct.unpack("<b", _read_exact(f, 1))[0]
    if vtype == _VT_UINT16:
        return struct.unpack("<H", _read_exact(f, 2))[0]
    if vtype == _VT_INT16:
        return struct.unpack("<h", _read_exact(f, 2))[0]
    if vtype == _VT_UINT32:
        return struct.unpack("<I", _read_exact(f, 4))[0]
    if vtype == _VT_INT32:
        return struct.unpack("<i", _read_exact(f, 4))[0]
    if vtype == _VT_FLOAT32:
        return struct.unpack("<f", _read_exact(f, 4))[0]
    if vtype == _VT_BOOL:
        return bool(struct.unpack("<?", _read_exact(f, 1))[0])
    if vtype == _VT_STRING:
        return _read_string(f)
    if vtype == _VT_UINT64:
        return struct.unpack("<Q", _read_exact(f, 8))[0]
    if vtype == _VT_INT64:
        return struct.unpack("<q", _read_exact(f, 8))[0]
    if vtype == _VT_FLOAT64:
        return struct.unpack("<d", _read_exact(f, 8))[0]
    if vtype == _VT_ARRAY:
        elem_type = struct.unpack("<I", _read_exact(f, 4))[0]
        count = struct.unpack("<Q", _read_exact(f, 8))[0]
        if count > 100_000_000:
            raise GGUFParseError(f"Unreasonable array count: {count}")

        # Fast path: skip large arrays we don't need to audit element-by-element
        if count > _SKIP_ARRAY_THRESHOLD:
            if elem_type in _FIXED_SIZES:
                _skip_bytes(f, count * _FIXED_SIZES[elem_type])
                return {"__skipped__": True, "count": count, "elem_type": elem_type}
            if elem_type == _VT_STRING:
                for _ in range(count):
                    slen = struct.unpack("<Q", _read_exact(f, 8))[0]
                    _skip_bytes(f, slen)
                return {"__skipped__": True, "count": count, "elem_type": elem_type}

        return [_read_value(f, elem_type) for _ in range(count)]

    raise GGUFParseError(f"Unknown GGUF value type: {vtype}")


def _skip_bytes(f: BinaryIO, n: int) -> None:
    pos = f.seek(0, 1)
    f.seek(pos + n, 0)
    if f.tell() != pos + n:
        raise GGUFParseError(f"Seek failed: wanted to advance {n} bytes")