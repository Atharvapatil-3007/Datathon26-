"""Regression tests for the Low (config / docs / hygiene) items of the December 2026 audit."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from app.config.settings import Settings

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent


def _env_names() -> set[str]:
    return {name.upper() for name in Settings.model_fields}


def test_every_setting_is_documented_in_the_readme():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    missing = sorted(n for n in _env_names() if f"`{n}`" not in readme)
    assert not missing, f"README section 6 is missing: {missing}"


def test_every_setting_has_an_example_in_env_example():
    example = (BACKEND / ".env.example").read_text(encoding="utf-8")
    present = set(re.findall(r"^#?\s*([A-Z][A-Z0-9_]+)=", example, flags=re.M))
    missing = sorted(_env_names() - present)
    assert not missing, f".env.example is missing: {missing}"


def test_readme_has_no_stale_providers_or_bare_uvicorn():
    for doc in (ROOT / "README.md", BACKEND / "README.md", ROOT / "frontend" / "README.md"):
        text = doc.read_text(encoding="utf-8")
        assert "OPENAI_API_KEY" not in text and "GEMINI_API_KEY" not in text, doc
        bare = [l for l in text.splitlines() if re.match(r"\s*uvicorn app\.main", l)]
        assert not bare, f"{doc}: use `python -m uvicorn`: {bare}"


def test_cors_default_is_only_the_vite_dev_server():
    assert Settings(_env_file=None).cors_origins_list == ["http://localhost:5173", "http://127.0.0.1:5173"]


def _imported_top_level_modules() -> set[str]:
    mods: set[str] = set()
    for py in (BACKEND / "app").rglob("*.py"):
        for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                mods.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                mods.add(node.module.split(".")[0])
    return mods


def test_runtime_imports_are_declared_as_runtime_requirements():
    req = (BACKEND / "requirements.txt").read_text(encoding="utf-8")
    runtime_part = req.split("# --- Testing ---")[0].lower()
    # import name -> requirement name, for third-party packages the app imports.
    third_party = {
        "fastapi": "fastapi", "uvicorn": "uvicorn", "pydantic": "pydantic",
        "pydantic_settings": "pydantic-settings", "pandas": "pandas", "numpy": "numpy",
        "pyarrow": "pyarrow", "sqlalchemy": "sqlalchemy", "httpx": "httpx", "jwt": "pyjwt",
    }
    used = _imported_top_level_modules()
    missing = [req_name for mod, req_name in third_party.items() if mod in used and f"\n{req_name}" not in "\n" + runtime_part]
    assert not missing, f"used at runtime but not a runtime requirement: {missing}"


def test_ci_python_matches_requirements_header():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert 'python-version: "3.13"' in ci
    assert "npm run lint" in ci


def test_no_stray_lockfiles_or_build_info():
    for stray in ("frontend/pnpm-lock.yaml", "frontend/pnpm-workspace.yaml", "backend/package-lock.json",
                  "frontend/tsconfig.tsbuildinfo", "frontend/tsconfig.node.tsbuildinfo"):
        assert not (ROOT / stray).exists(), stray
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in ("*.tsbuildinfo", "pnpm-lock.yaml", "backend/package-lock.json"):
        assert pattern in gitignore


def test_new_format_supabase_keys_are_accepted_by_the_client():
    """supabase-py 2.9 rejected sb_secret_ keys locally; the gateway accepts them."""
    import pytest

    from app.database.supabase import _SupabaseBackend
    from app.ingestion.exceptions import DatabaseConnectionError

    url = "https://abcdefghijklmnopqrst.supabase.co"
    backend = _SupabaseBackend(
        Settings(_env_file=None, supabase_url=url, supabase_service_role_key="sb_secret_dummy0000000000000000000")
    )
    headers = backend.client.options.headers
    # The gateway only accepts a non-JWT Authorization value that equals apikey.
    assert headers["apiKey"] == "sb_secret_dummy0000000000000000000"
    assert headers["Authorization"] == "Bearer sb_secret_dummy0000000000000000000"

    # Anything else that isn't a JWT is still refused, without echoing the key.
    with pytest.raises(DatabaseConnectionError) as err:
        _SupabaseBackend(Settings(_env_file=None, supabase_url=url, supabase_service_role_key="not-a-real-key-123"))
    assert "not-a-real-key-123" not in str(err.value)
