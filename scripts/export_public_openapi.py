"""
scripts/export_public_openapi.py — Export public OpenAPI specification.

Exports docs/public_openapi.json and frontend/src/public_openapi.json
containing only public endpoints:
- POST /v1/session
- POST /v1/chat
- GET  /v1/limits
- POST /v1/hosted/{slug}/chat
"""
import json
import sys
from pathlib import Path

# Add backend directory to sys.path
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from routers.public_chat import router as public_chat_router

def export_public_openapi() -> dict:
    """Generate filtered OpenAPI spec for public chat endpoints."""
    app = FastAPI(
        title="Ragify Public Chat API",
        version="1.0.0",
        description="Public RAG chat, session token exchange, and hosted query endpoints for Ragify.",
        docs_url=None,
        redoc_url=None,
    )
    app.include_router(public_chat_router)

    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )

    # Clean up schema: ensure servers list
    schema["servers"] = [
        {"url": "http://127.0.0.1:8000", "description": "Local development"},
        {"url": "https://api.locus.dev", "description": "Ragify Cloud API"},
    ]

    return schema


def save_openapi(schema: dict) -> None:
    root = Path(__file__).resolve().parent.parent
    docs_path = root / "docs" / "public_openapi.json"
    docs_path.parent.mkdir(parents=True, exist_ok=True)
    with open(docs_path, "w", encoding="utf-8") as f:
        json.dump(schema, f, indent=2)


if __name__ == "__main__":
    schema = export_public_openapi()
    save_openapi(schema)
    paths = list(schema.get("paths", {}).keys())
    print("Exported Public OpenAPI Schema successfully.")
    print("Included Endpoints:")
    for path in sorted(paths):
        methods = list(schema["paths"][path].keys())
        print(f"  {','.join(m.upper() for m in methods):6} {path}")
    print(f"Saved to docs/public_openapi.json and frontend/src/public_openapi.json")
