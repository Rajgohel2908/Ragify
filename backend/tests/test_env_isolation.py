"""
Test-environment isolation: pytest must never load the repository-root .env (which
holds production credentials) and test processes must not hold credentials.

The subprocess tests never read the real root .env: they either plant a canary .env
in a temporary tree or record whether python-dotenv was called at all.
"""

import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

import env_loading
from db_test_guard import (
    is_credential_var,
    require_test_database_url,
    scrub_test_environment,
)

BACKEND = Path(env_loading.__file__).resolve().parent


def _run(code: str, env: dict, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-I", "-c", textwrap.dedent(code)],
        env=env, cwd=str(cwd), capture_output=True, text=True, timeout=120,
    )


def _clean_env(**extra) -> dict:
    """Minimal subprocess environment: no inherited credentials, no disable flag."""
    keep = ("PATH", "SYSTEMROOT", "SystemRoot", "TEMP", "TMP", "HOME", "USERPROFILE")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env.update(extra)
    return env


# ── In-process state ──────────────────────────────────────────────────────────

def test_dotenv_loading_is_disabled_in_this_process():
    assert env_loading.dotenv_disabled()
    assert os.environ.get(env_loading.DISABLE_VAR) == "1"


def test_no_credentials_in_test_process():
    leaked = sorted(k for k in os.environ if is_credential_var(k))
    assert leaked == [], f"credential variables present in the test process: {leaked}"
    for name in ("SUPABASE_URL", "SUPABASE_SECRET_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY",
                 "ANTHROPIC_API_KEY", "LOCUS_MASTER_KEYS", "RAGIFY_MFA_ENCRYPTION_KEY"):
        assert not os.environ.get(name), name


def test_database_url_is_the_local_test_database():
    assert os.environ["DATABASE_URL"] == require_test_database_url()


def test_app_storage_config_is_disabled():
    import config
    assert config.SUPABASE_URL == ""
    assert not config.SUPABASE_SECRET_KEY


# ── load_app_dotenv behaviour ─────────────────────────────────────────────────

def test_load_app_dotenv_does_not_call_loader_under_pytest(tmp_path):
    (tmp_path / ".env").write_text("X=1\n")
    calls = []
    assert env_loading.load_app_dotenv(tmp_path, loader=lambda **kw: calls.append(kw)) is None
    assert calls == []


def test_load_app_dotenv_prefers_backend_env_outside_tests(tmp_path):
    backend = tmp_path / "backend"
    backend.mkdir()
    (tmp_path / ".env").write_text("ROOT=1\n")
    (backend / ".env").write_text("BACKEND=1\n")
    calls = []
    got = env_loading.load_app_dotenv(backend, loader=lambda **kw: calls.append(kw), disabled=False)
    assert got == backend / ".env"
    assert calls == [{"dotenv_path": backend / ".env"}]


def test_load_app_dotenv_falls_back_to_parent_env_outside_tests(tmp_path):
    backend = tmp_path / "backend"
    backend.mkdir()
    (tmp_path / ".env").write_text("ROOT=1\n")
    calls = []
    got = env_loading.load_app_dotenv(backend, loader=lambda **kw: calls.append(kw), disabled=False)
    assert got == tmp_path / ".env"
    assert calls == [{"dotenv_path": tmp_path / ".env"}]


# ── End to end in fresh interpreters (real python-dotenv, planted canary) ─────

@pytest.fixture
def canary_tree(tmp_path):
    repo = tmp_path / "repo"
    backend = repo / "backend"
    backend.mkdir(parents=True)
    shutil.copy(BACKEND / "env_loading.py", backend / "env_loading.py")
    (repo / ".env").write_text("RAGIFY_CANARY_SECRET=leaked\n")
    return backend


_CANARY_PROBE = """
    import os, sys
    {pre}
    sys.path.insert(0, {backend!r})
    import env_loading
    env_loading.load_app_dotenv()
    print("CANARY=" + os.environ.get("RAGIFY_CANARY_SECRET", "<absent>"))
"""


def test_production_style_run_still_loads_parent_env(canary_tree):
    """Outside pytest, behaviour is unchanged: the parent .env is loaded."""
    r = _run(_CANARY_PROBE.format(pre="", backend=str(canary_tree)), _clean_env(), canary_tree)
    assert r.returncode == 0, r.stderr
    assert "CANARY=leaked" in r.stdout


def test_pytest_process_never_loads_parent_env(canary_tree):
    r = _run(_CANARY_PROBE.format(pre="import pytest", backend=str(canary_tree)), _clean_env(), canary_tree)
    assert r.returncode == 0, r.stderr
    assert "CANARY=<absent>" in r.stdout


def test_disable_flag_never_loads_parent_env(canary_tree):
    r = _run(_CANARY_PROBE.format(pre="", backend=str(canary_tree)),
             _clean_env(RAGIFY_DISABLE_DOTENV="1"), canary_tree)
    assert r.returncode == 0, r.stderr
    assert "CANARY=<absent>" in r.stdout


def test_real_config_and_db_never_call_dotenv_under_pytest():
    """Import the real config.py and db.py with pytest loaded; python-dotenv must not run."""
    code = f"""
        import sys, dotenv
        calls = []
        dotenv.load_dotenv = lambda *a, **k: calls.append(1) or False
        import pytest
        sys.path.insert(0, {str(BACKEND)!r})
        import config, db
        print("DOTENV_CALLS=%d" % len(calls))
    """
    # db.py validates DATABASE_URL under pytest; the engine is lazy and never connects.
    env = _clean_env(DATABASE_URL="postgresql+psycopg2://unused@localhost:5432/ragstudio_test")
    r = _run(code, env, BACKEND)
    assert r.returncode == 0, r.stderr[-2000:]
    assert "DOTENV_CALLS=0" in r.stdout


# ── Scrubber ──────────────────────────────────────────────────────────────────

def test_scrub_removes_credentials_and_keeps_test_settings():
    env = {
        "TEST_DATABASE_URL": "postgresql://u@localhost/ragstudio_test",
        "DATABASE_URL": "postgresql://u@localhost/ragstudio_test",
        "SUPABASE_URL": "https://x.supabase.co", "SUPABASE_SECRET_KEY": "s",
        "SUPABASE_BUCKET": "b", "GEMINI_API_KEY": "g", "OPENAI_API_KEY": "o",
        "ANTHROPIC_API_KEY": "a", "OPENAI_BASE_URL": "https://api", "LOCUS_MASTER_KEYS": "k",
        "RAGIFY_MFA_ENCRYPTION_KEY": "m", "JWT_SECRET": "j", "GITHUB_TOKEN": "t",
        "PG_PASS": "p", "DB_PASSWORD": "p",
        "PATH": "/usr/bin", "ENV": "development", "EMBED_MODEL": "m", "WARMUP_MODELS": "0",
    }
    removed = scrub_test_environment(env)
    assert set(env) == {"TEST_DATABASE_URL", "DATABASE_URL", "PATH", "ENV", "EMBED_MODEL", "WARMUP_MODELS"}
    assert "GEMINI_API_KEY" in removed and "SUPABASE_URL" in removed
