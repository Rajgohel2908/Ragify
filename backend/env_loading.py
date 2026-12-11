"""
env_loading.py — the one place application modules load .env files.

Production / local runs (unchanged behaviour): load backend/.env when it exists,
otherwise the first .env found searching upward from backend/ (in a local checkout,
the repository-root .env). Variables already set in the process environment always
win (load_dotenv never overrides). On Render there is no .env file and nothing loads.

Tests: nothing is loaded. The repository-root .env holds production credentials,
so loading is disabled whenever pytest is imported (even with --noconftest) or when
RAGIFY_DISABLE_DOTENV=1. Test settings come only from the explicit environment and
from backend/.env, which the test conftest loads itself and then scrubs of credentials.
"""

import os
import sys
from pathlib import Path
from typing import Callable, Optional

DISABLE_VAR = "RAGIFY_DISABLE_DOTENV"
BACKEND_DIR = Path(__file__).resolve().parent


def dotenv_disabled() -> bool:
    if os.getenv(DISABLE_VAR, "").strip().lower() in ("1", "true", "yes", "on"):
        return True
    return "pytest" in sys.modules or "_pytest" in sys.modules


def find_app_dotenv(backend_dir: Path = BACKEND_DIR) -> Optional[Path]:
    """
    If RAGIFY_ENV_FILE is set (e.g. '.env.local'), resolve it relative to backend_dir
    (or as an absolute path). Otherwise return backend/.env if present, else the first
    .env in a parent directory.
    """
    backend_dir = Path(backend_dir)
    override = os.getenv("RAGIFY_ENV_FILE", "").strip()
    if override:
        candidate = Path(override)
        if not candidate.is_absolute():
            candidate = backend_dir / candidate
        return candidate if candidate.is_file() else None

    for directory in (backend_dir, *backend_dir.parents):
        candidate = directory / ".env"
        if candidate.is_file():
            return candidate
    return None


def load_app_dotenv(
    backend_dir: Path = BACKEND_DIR,
    loader: Optional[Callable[..., bool]] = None,
    disabled: Optional[bool] = None,
) -> Optional[Path]:
    """
    Load the application's .env (see module docstring). Returns the file loaded, or
    None when nothing was loaded. `loader` and `disabled` exist for tests.
    """
    if dotenv_disabled() if disabled is None else disabled:
        return None
    path = find_app_dotenv(backend_dir)
    if path is None:
        return None
    if loader is None:
        from dotenv import load_dotenv as loader
    loader(dotenv_path=path)
    return path
