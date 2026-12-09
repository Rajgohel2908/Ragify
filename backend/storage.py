"""
storage.py — Document storage helper for Supabase Storage (with local disk fallback).

Uses Supabase Storage REST API via httpx when SUPABASE_URL, SUPABASE_SECRET_KEY,
and SUPABASE_BUCKET are configured. Otherwise, uploads remain on local UPLOAD_DIR.
"""

import logging
from pathlib import Path
from typing import Iterator, Optional

import httpx

import config

logger = logging.getLogger(__name__)

_UPLOAD_TIMEOUT_SECS = 30.0


def is_supabase_storage_configured() -> bool:
    """Return True when Supabase Storage URL, secret key, and bucket are all set."""
    return bool(config.SUPABASE_URL and config.SUPABASE_SECRET_KEY and config.SUPABASE_BUCKET)


def build_object_key(tenant_id: int, disk_filename: str) -> str:
    """Build a tenant-scoped object key using the server-generated UUID filename."""
    clean_name = disk_filename.lstrip("/")
    return f"tenants/{tenant_id}/{clean_name}"


def _auth_headers(content_type: Optional[str] = None) -> dict:
    headers = {
        "Authorization": f"Bearer {config.SUPABASE_SECRET_KEY}",
        "apikey": config.SUPABASE_SECRET_KEY,
    }
    if content_type:
        headers["Content-Type"] = content_type
    return headers


def upload_to_supabase(
    object_key: str,
    content: bytes,
    content_type: str = "application/octet-stream",
) -> str:
    """
    Upload raw bytes to Supabase Storage and return the stored object key.
    Raises RuntimeError on HTTP or network failure.
    """
    url = f"{config.SUPABASE_URL}/storage/v1/object/{config.SUPABASE_BUCKET}/{object_key}"
    headers = _auth_headers(content_type)
    headers["x-upsert"] = "true"

    try:
        resp = httpx.post(url, content=content, headers=headers, timeout=_UPLOAD_TIMEOUT_SECS)
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Supabase Storage upload request failed: {exc}") from exc

    if resp.status_code not in (200, 201):
        raise RuntimeError(
            f"Supabase Storage upload failed ({resp.status_code}): {resp.text[:300]}"
        )

    return object_key


def _iter_file_chunks(file_path: Path, chunk_size: int = 256 * 1024) -> Iterator[bytes]:
    """Yield chunks from a file on disk without loading it into memory."""
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            yield chunk


def upload_file_to_supabase(
    object_key: str,
    file_path: Path,
    content_type: str = "application/octet-stream",
    chunk_size: int = 256 * 1024,
) -> str:
    """
    Stream a file from disk to Supabase Storage in chunks and return the object key.
    Raises RuntimeError on HTTP or network failure.
    """
    url = f"{config.SUPABASE_URL}/storage/v1/object/{config.SUPABASE_BUCKET}/{object_key}"
    headers = _auth_headers(content_type)
    headers["x-upsert"] = "true"
    headers["Content-Length"] = str(file_path.stat().st_size)

    try:
        resp = httpx.post(
            url,
            content=_iter_file_chunks(file_path, chunk_size=chunk_size),
            headers=headers,
            timeout=120.0,
        )
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Supabase Storage upload request failed: {exc}") from exc

    if resp.status_code not in (200, 201):
        raise RuntimeError(
            f"Supabase Storage upload failed ({resp.status_code}): {resp.text[:300]}"
        )

    return object_key


def download_file_from_supabase(object_key: str, dest_path: Path) -> Path:
    """
    Stream an object from Supabase Storage to a local file path without loading
    the entire file into memory. Raises RuntimeError on HTTP or network failure.
    """
    url = f"{config.SUPABASE_URL}/storage/v1/object/{config.SUPABASE_BUCKET}/{object_key}"
    try:
        with httpx.stream("GET", url, headers=_auth_headers(), timeout=120.0) as resp:
            if resp.status_code != 200:
                raise RuntimeError(f"Supabase Storage download failed ({resp.status_code}).")
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            with open(dest_path, "wb") as out:
                for chunk in resp.iter_bytes(chunk_size=256 * 1024):
                    if chunk:
                        out.write(chunk)
        return dest_path
    except httpx.HTTPError as exc:
        dest_path.unlink(missing_ok=True)
        raise RuntimeError(f"Supabase Storage download failed: {type(exc).__name__}") from exc


def delete_from_supabase(object_key: str) -> None:
    """Best-effort delete of an object from Supabase Storage."""
    if not is_supabase_storage_configured():
        return

    url = f"{config.SUPABASE_URL}/storage/v1/object/{config.SUPABASE_BUCKET}/{object_key}"
    try:
        resp = httpx.delete(url, headers=_auth_headers(), timeout=_UPLOAD_TIMEOUT_SECS)
        if resp.status_code not in (200, 204, 404):
            logger.warning(
                "Supabase Storage delete returned %s for %s: %s",
                resp.status_code,
                object_key,
                resp.text[:200],
            )
    except httpx.HTTPError as exc:
        logger.warning("Supabase Storage delete failed for %s: %s", object_key, exc)
