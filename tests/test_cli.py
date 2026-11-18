"""Сквозные тесты CLI и перечня тестов."""

from __future__ import annotations

import json
from pathlib import Path

from test_selector.cli import main
from test_selector.selector import SelectionResult
from test_selector.test import Test
from test_selector.test_list import SCHEMA_VERSION, TestList

from .conftest import commit_all, head_of


def test_list_deterministic_json(project: Path) -> None:
    test_list = TestList("base1", "head1")
    test_a = Test("tests/test_a.py", "test_x")
    test_a.set_reason("изменённый тест")
    test_a.score = 0.5
    test_a.assign_rank(1)
    test_b = Test("tests/test_b.py", "test_y")
    test_b.set_reason("карта покрытия")
    test_b.score = 0.9
    test_b.assign_rank(2)
    selection = SelectionResult(tests=[test_a, test_b], total_count=5)
    test_list.collect(
        ["b.py", "a.py"], ["m2.py", "m1.py"], selection
    )
    test_list.add_warnings("w2")
    test_list.add_warnings("w1")
    doc = test_list.to_dict()
    assert doc["schema_version"] == SCHEMA_VERSION
    assert doc["changed_files"] == ["a.py", "b.py"]
    assert doc["affected_modules"] == ["m1.py", "m2.py"]
    assert [t["rank"] for t in doc["tests"]] == [1, 2]
    assert doc["stats"] == {
        "total_tests": 5,
        "selected_tests": 2,
        "excluded_tests": 3,
        "reduction_percent": 60.0,
    }
    first = test_list.to_json()
    assert test_list.to_json() == first


def test_list_atomic_write(project: Path) -> None:
    test_list = TestList("b", "h")
    test_list.collect([], [], SelectionResult())
    out = project / "out" / "list.json"
    test_list.write(out)
    assert json.loads(out.read_text(encoding="utf-8"))["schema_version"]
    # повторная запись заменяет файл
    test_list.write(out)
    assert out.exists()
    assert not (project / "out" / "list.json.tmp").exists()


def test_cli_end_to_end(project: Path, capsys) -> None:
    base = head_of(project)
    # изменение pkg/core.py затрагивает тесты, импортирующие pkg.core
    (project / "pkg/core.py").write_text("VALUE = 5\n", encoding="utf-8")
    commit_all(project)
    code = main(["--repo", str(project), "--base", base])
    assert code == 0
    out = capsys.readouterr().out
    doc = json.loads(out)
    assert doc["schema_version"] == "1.0"
    assert doc["changed_files"] == ["pkg/core.py"]
    assert "pkg/core.py" in doc["affected_modules"]
    ids = [t["id"] for t in doc["tests"]]
    assert "tests/test_core.py::test_core" in ids
    assert all(
        t["reason"] == "транзитивная зависимость" for t in doc["tests"]
    )
    assert any("Метаданные" in w for w in doc["warnings"])


def test_cli_no_changes(project: Path, capsys) -> None:
    code = main(["--repo", str(project), "--base", "HEAD"])
    assert code == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["tests"] == []
    assert doc["stats"]["reduction_percent"] == 0.0
    assert any("нет изменений" in w for w in doc["warnings"])


def test_cli_missing_base(project: Path, capsys) -> None:
    code = main(["--repo", str(project)])
    assert code == 1
    assert "base" in capsys.readouterr().err


def test_cli_not_a_repo(tmp_path: Path, capsys) -> None:
    code = main(["--repo", str(tmp_path), "--base", "HEAD"])
    assert code == 2
    assert "репозитори" in capsys.readouterr().err


def test_cli_bad_revision(project: Path, capsys) -> None:
    code = main(["--repo", str(project), "--base", "no-such-rev"])
    assert code == 1
    assert "Ревизия" in capsys.readouterr().err


def test_cli_output_file(project: Path) -> None:
    base = head_of(project)
    (project / "pkg/core.py").write_text("VALUE = 5\n", encoding="utf-8")
    commit_all(project)
    out = project / "list.json"
    code = main(
        ["--repo", str(project), "--base", base, "--output", str(out)]
    )
    assert code == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["changed_files"] == ["pkg/core.py"]
    assert "tests/test_core.py::test_core" in [
        t["id"] for t in doc["tests"]
    ]


def test_cli_with_metadata(project: Path) -> None:
    base = head_of(project)
    meta_dir = project / "meta"
    meta_dir.mkdir()
    coverage = {
        "generated_at": "2026-01-01T00:00:00",
        "coverage": {
            "pkg/core.py": {
                "coverage_percent": 95.0,
                "tests": ["tests/test_core.py::test_core"],
            }
        },
    }
    failures = {
        "generated_at": "2026-01-01T00:00:00",
        "failures": {"tests/test_core.py::test_core": {"runs": 2, "failures": 1}},
    }
    (meta_dir / "coverage.json").write_text(
        json.dumps(coverage), encoding="utf-8"
    )
    (meta_dir / "failures.json").write_text(
        json.dumps(failures), encoding="utf-8"
    )
    (project / "pkg/core.py").write_text("VALUE = 7\n", encoding="utf-8")
    commit_all(project)
    code = main(
        [
            "--repo",
            str(project),
            "--base",
            base,
            "--metadata",
            str(meta_dir),
        ]
    )
    assert code == 0
