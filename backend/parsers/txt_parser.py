"""
parsers/txt_parser.py — Decode plain-text uploads safely.

Encoding detection (by byte-order mark):
  - EF BB BF        -> UTF-8 with BOM
  - FF FE           -> UTF-16 LE
  - FE FF           -> UTF-16 BE
  - no BOM          -> UTF-8 (undecodable bytes become U+FFFD)

NUL characters (U+0000) are removed after decoding: PostgreSQL rejects them in
TEXT columns and as \\u0000 in JSONB, which previously turned UTF-16 uploads
into HTTP 500s. All other Unicode characters are preserved.
"""

from __future__ import annotations

from typing import Any

_BOMS = (
    (b"\xef\xbb\xbf", "utf-8-sig"),
    (b"\xff\xfe", "utf-16-le"),
    (b"\xfe\xff", "utf-16-be"),
)


def strip_nul(text: str) -> str:
    """Remove NUL characters; leave every other character untouched."""
    return text.replace("\x00", "") if text and "\x00" in text else text


def strip_nul_deep(obj: Any) -> Any:
    """Recursively strip NUL from strings (values and keys) in dicts/lists/tuples."""
    if isinstance(obj, str):
        return strip_nul(obj)
    if isinstance(obj, dict):
        return {strip_nul_deep(k): strip_nul_deep(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return type(obj)(strip_nul_deep(v) for v in obj)
    return obj


def detect_encoding(data: bytes) -> str:
    """Return the codec name for `data` based on its BOM; default UTF-8."""
    for bom, codec in _BOMS:
        if data.startswith(bom):
            return codec
    return "utf-8"


def decode_text_bytes(data: bytes) -> tuple[str, str]:
    """Decode raw bytes and strip NULs. Returns (text, detected_encoding)."""
    encoding = detect_encoding(data)
    if encoding in ("utf-16-le", "utf-16-be"):
        text = data[2:].decode(encoding, errors="replace")
    else:
        # "utf-8-sig" strips the BOM; plain "utf-8" for BOM-less files.
        text = data.decode(encoding, errors="replace")
    return strip_nul(text), encoding


def parse_txt(filepath: str) -> dict:
    """Read a .txt file from disk and return the parsed structure used by the profiler."""
    with open(filepath, "rb") as f:
        data = f.read()
    text, encoding = decode_text_bytes(data)
    paragraphs = [p for p in text.split("\n") if p.strip()]
    return {
        "paragraph_count": len(paragraphs),
        "full_text": text,
        "encoding": encoding,
    }
