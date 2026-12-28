"""The server started from only what the Dockerfile copies (`app/`,
`alembic.ini`, `migrations/`), in a separate process and without a database: the
entry point imports, `alembic.ini` is found next to `app/`, and the migrations
load through `migrations/env.py` (Alembic offline mode)."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SERVER_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def image(tmp_path):
    ignore = shutil.ignore_patterns("__pycache__")
    for folder in ("app", "migrations"):
        shutil.copytree(SERVER_ROOT / folder, tmp_path / folder, ignore=ignore)
    shutil.copy(SERVER_ROOT / "alembic.ini", tmp_path)
    return tmp_path


def _python(cwd: Path, *args: str) -> str:
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH" and not key.startswith("DB_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    done = subprocess.run([sys.executable, *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_entry_point_imports_and_finds_alembic_ini(image):
    out = _python(image, "-c", "import app.main; from app.core.db import ALEMBIC_INI; print(ALEMBIC_INI)")

    assert Path(out.strip()).resolve() == (image / "alembic.ini").resolve()


def test_migrations_load_from_the_image_layout(image):
    sql = _python(image, "-m", "alembic", "upgrade", "head", "--sql")

    assert "CREATE TABLE release_plans" in sql
