"""
scripts/build_docs_manifest.py — Build-time Markdown Resolver & Manifest Generator.

1. Verifies each markdown file against docs/content_hashes.json.
2. Resolves all {{fact:...}} placeholders against docs/facts.json.
3. Extracts table of contents headings (H2, H3).
4. Generates frontend/src/lib/docsData.json.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT_DIR / "docs"
FRONTEND_LIB = ROOT_DIR / "frontend" / "src" / "lib"

def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    return text.strip("-")

def parse_frontmatter(content: str) -> tuple[dict, str]:
    if not content.startswith("---"):
        return {}, content
    parts = content.split("---", 2)
    if len(parts) < 3:
        return {}, content
    raw_fm = parts[1].strip()
    body = parts[2].strip()
    fm = {}
    for line in raw_fm.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if v.startswith("[") and v.endswith("]"):
                v = [item.strip().strip('"').strip("'") for item in v[1:-1].split(",") if item.strip()]
            elif v.isdigit():
                v = int(v)
            fm[k] = v
    return fm, body

def extract_headings(markdown_body: str) -> list[dict]:
    headings = []
    lines = markdown_body.splitlines()
    in_code_block = False
    for line in lines:
        if line.strip().startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        m = re.match(r"^(#{2,3})\s+(.+)$", line.strip())
        if m:
            level = len(m.group(1))
            raw_title = m.group(2).strip()
            # Remove markdown links or formatting from title for heading id
            clean_title = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", raw_title)
            clean_title = clean_title.replace("`", "").replace("*", "")
            h_id = slugify(clean_title)
            headings.append({
                "id": h_id,
                "text": clean_title,
                "level": level
            })
    return headings

def build_manifest():
    facts_path = DOCS_DIR / "facts.json"
    hashes_path = DOCS_DIR / "content_hashes.json"

    if not facts_path.exists() or not hashes_path.exists():
        print("Error: facts.json or content_hashes.json missing. Run pre-requisite scripts.")
        sys.exit(1)

    with open(facts_path, "r", encoding="utf-8") as f:
        facts = json.load(f)

    with open(hashes_path, "r", encoding="utf-8") as f:
        content_hashes = json.load(f)

    docs = []
    for file_path in sorted(DOCS_DIR.glob("*.md")):
        if file_path.name.startswith("_"):
            continue

        raw_bytes = file_path.read_bytes()
        actual_hash = hashlib.sha256(raw_bytes).hexdigest()
        expected_hash = content_hashes.get(file_path.name)

        if actual_hash != expected_hash:
            print(f"SECURITY ERROR: Hash mismatch for {file_path.name}!")
            print(f"  Expected: {expected_hash}")
            print(f"  Actual:   {actual_hash}")
            sys.exit(1)

        raw_content = raw_bytes.decode("utf-8")
        fm, body = parse_frontmatter(raw_content)

        # Check and resolve {{fact:...}} placeholders
        unresolved = re.findall(r"\{\{fact:([A-Za-z0-9_]+)\}\}", body)
        for u in unresolved:
            if u not in facts:
                print(f"BUILD ERROR: Unknown fact '{{{{fact:{u}}}}}' in {file_path.name}")
                sys.exit(1)

        resolved_body = re.sub(
            r"\{\{fact:([A-Za-z0-9_]+)\}\}",
            lambda m: facts.get(m.group(1), m.group(0)),
            body
        )

        headings = extract_headings(resolved_body)

        docs.append({
            "filename": file_path.name,
            "title": fm.get("title", file_path.stem),
            "slug": fm.get("slug", file_path.stem),
            "audience": fm.get("audience", "developer"),
            "status": fm.get("status", "built"),
            "tags": fm.get("tags", []),
            "order": fm.get("order", 99),
            "read_time": fm.get("read_time", "5 min"),
            "hash": actual_hash,
            "headings": headings,
            "content": resolved_body,
        })

    docs.sort(key=lambda d: d["order"])

    FRONTEND_LIB.mkdir(parents=True, exist_ok=True)
    out_path = FRONTEND_LIB / "docsData.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(docs, f, indent=2)

    print(f"Generated {out_path} with {len(docs)} verified and resolved documents.")

if __name__ == "__main__":
    build_manifest()
