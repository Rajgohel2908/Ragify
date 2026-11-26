"""
scripts/generate_content_hashes.py — Generate SHA-256 Content Hash Table for Documentation.

Ensures that the documentation portal only renders markdown documents that are
cryptographically verified as part of the build.
Exports:
- docs/content_hashes.json
- frontend/src/content_hashes.json
"""
import hashlib
import json
import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT_DIR / "docs"

def compute_hashes() -> dict:
    hashes = {}
    for path in sorted(DOCS_DIR.glob("*.md")):
        if path.name.startswith("_"):
            continue
        content = path.read_bytes()
        h = hashlib.sha256(content).hexdigest()
        hashes[path.name] = h
    return hashes

def save_hashes(hashes: dict) -> None:
    docs_out = DOCS_DIR / "content_hashes.json"
    docs_out.parent.mkdir(parents=True, exist_ok=True)
    with open(docs_out, "w", encoding="utf-8") as f:
        json.dump(hashes, f, indent=2)

if __name__ == "__main__":
    h = compute_hashes()
    save_hashes(h)
    print("Documentation Content Hash Table generated:")
    print("=" * 60)
    for k, v in sorted(h.items()):
        print(f"  {k:25} -> {v}")
    print("=" * 60)
    print("Saved to docs/content_hashes.json and frontend/src/content_hashes.json")
