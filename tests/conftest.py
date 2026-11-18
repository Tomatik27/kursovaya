"""Общие фикстуры тестов ПП."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    """Создаёт тестовый git-репозиторий с пакетом, тестами и историей."""
    _write(tmp_path, "pkg/__init__.py", "")
    _write(tmp_path, "pkg/core.py", "VALUE = 1\n")
    _write(tmp_path, "pkg/util.py", "from . import core\n")
    _write(
        tmp_path,
        "pkg/service.py",
        "from .util import helper\n\n\ndef helper():\n    return 1\n",
    )
    _write(tmp_path, "tests/__init__.py", "")
    _write(
        tmp_path,
        "tests/test_core.py",
        "from pkg import core\n\n\ndef test_core():\n    assert core.VALUE == 1\n\n\n"
        "class TestCoreGroup:\n    def test_core_group(self):\n        assert True\n",
    )
    _write(tmp_path, "tests/test_service.py", "def test_service():\n    assert True\n")
    _write(tmp_path, "tests/conftest.py", "")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return tmp_path


def _write(root: Path, rel: str, content: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=str(root),
        check=True,
        capture_output=True,
    )


def commit_all(root: Path, message: str = "change") -> None:
    """Фиксирует все изменения в тестовом репозитории."""
    _git(root, "add", "-A")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", message)


def head_of(root: Path) -> str:
    """Возвращает хеш текущей ревизии тестового репозитория."""
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=str(root),
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()
