"""Тесты загрузчика изменений, построителя графа и анализатора."""

from __future__ import annotations

from pathlib import Path

import pytest

from test_selector.change_analyzer import (
    REASON_CHANGED,
    REASON_DEPENDENT,
    ChangeAnalyzer,
)
from test_selector.changes_loader import (
    ChangesLoader,
    categorize,
    is_test_path,
)
from test_selector.changes_loader import ChangedFile
from test_selector.config import DEFAULT_EXCLUDED_DIRS
from test_selector.errors import InputDataError
from test_selector.graph_builder import GraphBuilder
from test_selector.vcs import VcsInterface

from .conftest import commit_all, head_of


def test_categorize() -> None:
    assert categorize("pkg/mod.py") == "code"
    assert categorize("tests/test_a.py") == "test"
    assert categorize("pkg/inner_test.py") == "test"
    assert categorize("tests/conftest.py") == "config"
    assert categorize("pytest.ini") == "config"
    assert categorize("requirements-dev.txt") == "config"
    assert categorize("pyproject.toml") == "config"
    assert categorize("README.md") == "other"


def test_is_test_path() -> None:
    assert is_test_path("tests/test_a.py")
    assert is_test_path("pkg/mod_test.py")
    assert not is_test_path("pkg/module.py")


def test_loader_loads_changes(project: Path) -> None:
    base = head_of(project)
    (project / "pkg/core.py").write_text("VALUE = 2\n", encoding="utf-8")
    (project / "docs.md").write_text("doc\n", encoding="utf-8")
    commit_all(project)
    loader = ChangesLoader(VcsInterface(project))
    changed, others, warnings = loader.load(base, "HEAD")
    by_path = {item.path: item for item in changed}
    assert by_path["pkg/core.py"].change_type == "modified"
    assert by_path["pkg/core.py"].category == "code"
    assert by_path["docs.md"].category == "other"
    assert others == 1
    assert warnings


def test_loader_deleted_file_keeps_old_path(project: Path) -> None:
    base = head_of(project)
    (project / "tests/test_service.py").unlink()
    commit_all(project)
    loader = ChangesLoader(VcsInterface(project))
    changed, _, _ = loader.load(base, "HEAD")
    deleted = [item for item in changed if item.change_type == "deleted"]
    assert len(deleted) == 1
    assert deleted[0].effective_path == "tests/test_service.py"


def test_loader_missing_revision(project: Path) -> None:
    loader = ChangesLoader(VcsInterface(project))
    with pytest.raises(InputDataError):
        loader.load("no-such-rev", "HEAD")


def test_builder_resolves_imports(project: Path) -> None:
    result = GraphBuilder(project, DEFAULT_EXCLUDED_DIRS).build()
    graph = result.graph
    assert "pkg/util.py" in graph
    # from . import core — зависимость и от пакета, и от подмодуля
    assert graph.imported_by("pkg/util.py") == {
        "pkg/__init__.py",
        "pkg/core.py",
    }
    assert graph.importers_of("pkg/core.py") == {
        "pkg/util.py",
        "tests/test_core.py",
    }


def test_builder_skips_broken_file(project: Path) -> None:
    (project / "pkg/broken.py").write_text("def broken(:\n", encoding="utf-8")
    result = GraphBuilder(project, ()).build()
    assert "pkg/broken.py" not in result.graph.modules
    assert "pkg/broken.py" in result.skipped_files
    assert any("broken.py" in w for w in result.warnings)


def test_builder_excludes_dirs(project: Path) -> None:
    (project / "venv").mkdir()
    (project / "venv/lib.py").write_text("X = 1\n", encoding="utf-8")
    result = GraphBuilder(project, DEFAULT_EXCLUDED_DIRS).build()
    assert not any("venv" in path for path in result.graph.modules)


def test_builder_no_py_files(tmp_path: Path) -> None:
    result = GraphBuilder(tmp_path, ()).build()
    assert len(result.graph) == 0
    assert result.warnings


def test_analyzer_affected_closure(project: Path) -> None:
    result = GraphBuilder(project, DEFAULT_EXCLUDED_DIRS).build()
    analyzer = ChangeAnalyzer(result.graph)
    changed = [
        ChangedFile("pkg/util.py", "modified", "code"),
    ]
    analysis = analyzer.analyze(changed)
    assert analysis.affected["pkg/util.py"] == REASON_CHANGED
    assert analysis.affected["pkg/service.py"] == REASON_DEPENDENT
    assert analysis.affected_modules == ["pkg/service.py", "pkg/util.py"]
    assert analysis.reasons["pkg/service.py"] == [
        "pkg/util.py",
        "pkg/service.py",
    ]


def test_analyzer_conftest_expands_scope(project: Path) -> None:
    result = GraphBuilder(project, DEFAULT_EXCLUDED_DIRS).build()
    analyzer = ChangeAnalyzer(result.graph)
    analysis = analyzer.analyze(
        [ChangedFile("tests/conftest.py", "modified", "config")]
    )
    assert "tests" in analysis.scope_dirs
    assert not analysis.scope_all


def test_analyzer_config_expands_to_project(project: Path) -> None:
    result = GraphBuilder(project, DEFAULT_EXCLUDED_DIRS).build()
    analyzer = ChangeAnalyzer(result.graph)
    analysis = analyzer.analyze(
        [ChangedFile("pytest.ini", "added", "config")]
    )
    assert analysis.scope_all


def test_analyzer_unknown_file_expands_dir(project: Path) -> None:
    result = GraphBuilder(project, DEFAULT_EXCLUDED_DIRS).build()
    analyzer = ChangeAnalyzer(result.graph)
    analysis = analyzer.analyze(
        [ChangedFile("scripts/new.py", "added", "code")]
    )
    assert "scripts" in analysis.scope_dirs
    assert analysis.warnings


def test_analyzer_empty_graph_expands_all(tmp_path: Path) -> None:
    result = GraphBuilder(tmp_path, ()).build()
    analyzer = ChangeAnalyzer(result.graph)
    analysis = analyzer.analyze([ChangedFile("a.py", "added", "code")])
    assert analysis.scope_all
    assert analysis.warnings


def test_module_name_ignores_src_directory() -> None:
    from test_selector.module import module_name_from_path

    assert module_name_from_path(Path("."), "src/pkg/mod.py") == "pkg.mod"
    assert module_name_from_path(Path("."), "src/pkg/__init__.py") == "pkg"
    assert module_name_from_path(Path("."), "pkg/mod.py") == "pkg.mod"


def test_graph_with_src_layout(tmp_path: Path) -> None:
    (tmp_path / "src/pkg").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "src/pkg/__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "src/pkg/core.py").write_text("VALUE = 1\n", encoding="utf-8")
    (tmp_path / "tests/test_core.py").write_text(
        "from pkg.core import VALUE\n\n\ndef test_value():\n"
        "    assert VALUE == 1\n",
        encoding="utf-8",
    )
    result = GraphBuilder(tmp_path, DEFAULT_EXCLUDED_DIRS).build()
    analysis = ChangeAnalyzer(result.graph).analyze(
        [ChangedFile("src/pkg/core.py", "modified", "code")]
    )
    assert "tests/test_core.py" in analysis.affected
