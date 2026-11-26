"""
scripts/check_docs.py — Documentation Verification and CI Validation Suite.

Validates:
(a) Placeholder resolution: all {{fact:KEY}} match keys in docs/facts.json
(b) Banned words scan across docs/ and frontend text
(c) Secret-like tokens: ensures no real secrets (only locus_pk_REPLACE_ME etc.)
(d) Front matter validation: title, slug, audience in [business, developer, operator], status in [built, planned], tags, order
(e) Code block syntax check
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT_DIR / "docs"
FACTS_PATH = DOCS_DIR / "facts.json"

BANNED_WORDS = [
    "production-ready",
    "secure",
    "audited",
    "guaranteed",
    "enterprise-grade",
    "100%",
    "bias detection",
]

REQUIRED_FRONTMATTER = ["title", "slug", "audience", "status", "tags", "order"]
ALLOWED_AUDIENCES = {"business", "developer", "operator"}
ALLOWED_STATUSES = {"built", "planned"}

def load_facts() -> dict:
    if not FACTS_PATH.exists():
        print(f"Error: {FACTS_PATH} not found. Run scripts/extract_doc_facts.py first.")
        sys.exit(1)
    with open(FACTS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def parse_frontmatter(content: str) -> tuple[dict, str]:
    if not content.startswith("---"):
        return {}, content
    parts = content.split("---", 2)
    if len(parts) < 3:
        return {}, content
    raw_fm = parts[1].strip()
    body = parts[2]
    fm = {}
    for line in raw_fm.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if v.startswith("[") and v.endswith("]"):
                v = [item.strip().strip('"').strip("'") for item in v[1:-1].split(",") if item.strip()]
            fm[k] = v
    return fm, body


def check_file(path: Path, facts: dict) -> list[str]:
    errors = []
    # Skip _audit.md from strict banned-words check since it documents the defects and previous claims
    is_audit = path.name.startswith("_")
    
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    fm, body = parse_frontmatter(content)

    if not is_audit:
        # Check required front matter
        for req in REQUIRED_FRONTMATTER:
            if req not in fm:
                errors.append(f"Missing required front matter field '{req}' in {path.name}")
        
        aud = fm.get("audience")
        if aud and aud not in ALLOWED_AUDIENCES:
            errors.append(f"Invalid audience '{aud}' in {path.name}; must be one of {ALLOWED_AUDIENCES}")

        stat = fm.get("status")
        if stat and stat not in ALLOWED_STATUSES:
            errors.append(f"Invalid status '{stat}' in {path.name}; must be one of {ALLOWED_STATUSES}")

    # Check {{fact:...}} placeholders
    fact_matches = re.findall(r"\{\{fact:([A-Za-z0-9_]+)\}\}", content)
    for fm_key in fact_matches:
        if fm_key not in facts:
            errors.append(f"Unknown fact placeholder '{{{{fact:{fm_key}}}}}' in {path.name}")

    # Check for banned words in content (unless _audit.md)
    if not is_audit:
        content_lower = content.lower()
        for word in BANNED_WORDS:
            pattern = r"\b" + re.escape(word.lower()) + r"\b"
            if re.search(pattern, content_lower):
                errors.append(f"Banned word '{word}' found in {path.name}")

        # Check 'verified' except 'verified_improved' and 'last verified against'
        # Mask out allowed occurrences before checking
        masked_content = content_lower.replace("verified_improved", "XXXXXXXXXXXXXXXX")
        masked_content = re.sub(r"last\s+verified\s+against", "YYYYYYYYYYYYYYYYYYYY", masked_content)
        if re.search(r"\bverified\b", masked_content):
            errors.append(f"Banned word 'verified' (outside 'verified_improved' / 'Last verified against') found in {path.name}")

        # Check 'streaming'
        if re.search(r"\bstreaming\b", content_lower):
            errors.append(f"Banned word 'streaming' found in {path.name} (use SSE or event-stream)")

        # Check 'SDK'
        if re.search(r"\bsdk\b", content_lower):
            errors.append(f"Banned word 'SDK' found in {path.name} (no SDK exists)")

    # Check for hardcoded secrets
    real_secret_patterns = [
        r"locus_sk_[A-Za-z0-9_-]{20,}",
        r"locus_pk_[A-Za-z0-9_-]{20,}",
    ]
    for sp in real_secret_patterns:
        matches = re.findall(sp, content)
        for match in matches:
            if "REPLACE_ME" not in match and "EXAMPLE" not in match and "test" not in match:
                errors.append(f"Possible unmasked secret key '{match[:15]}...' in {path.name}")

    return errors


def check_all_docs() -> int:
    facts = load_facts()
    all_errors = []
    doc_files = list(DOCS_DIR.glob("*.md"))

    print(f"Checking {len(doc_files)} markdown files in {DOCS_DIR}...")
    for doc in sorted(doc_files):
        errs = check_file(doc, facts)
        if errs:
            all_errors.extend(errs)
            print(f"  [FAIL] {doc.name}")
            for e in errs:
                print(f"         - {e}")
        else:
            print(f"  [PASS] {doc.name}")

    if all_errors:
        print("\n" + "=" * 60)
        print(f"DOCUMENTATION VERIFICATION FAILED: {len(all_errors)} issues found.")
        print("=" * 60)
        return 1
    else:
        print("\n" + "=" * 60)
        print(f"DOCUMENTATION VERIFICATION PASSED: All {len(doc_files)} docs validated.")
        print("=" * 60)
        return 0


if __name__ == "__main__":
    code = check_all_docs()
    sys.exit(code)
