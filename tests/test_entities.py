"""Тесты сущностей: модуль проекта, тестовый модуль, тест, граф."""

from __future__ import annotations

from pathlib import Path

from test_selector.dependency_graph import DependencyGraph
from test_selector.module import (
    ProjectModule,
    module_name_from_path,
)
from test_selector.test import Test
from test_selector.test_module import TestModule


def test_module_name_from_path(tmp_path: Path) -> None:
    assert module_name_from_path(tmp_path, "pkg/sub/mod.py") == "pkg.sub.mod"
    assert module_name_from_path(tmp_path, "pkg/__init__.py") == "pkg"
    assert module_name_from_path(tmp_path, "mod.py") == "mod"


def test_module_iter_imports(project: Path) -> None:
    module = ProjectModule(project, "pkg/util.py")
    module.parse()
    records = list(module.iter_imports())
    assert len(records) == 1
    assert records[0].module == ""
    assert records[0].level == 1
    assert records[0].names == ("core",)


def test_module_dynamic_imports(project: Path) -> None:
    (project / "pkg/dyn.py").write_text(
        "import importlib\n\nimportlib.import_module('pkg.core')\n",
        encoding="utf-8",
    )
    module = ProjectModule(project, "pkg/dyn.py")
    module.parse()
    found = module.find_dynamic_imports()
    assert len(found) == 1
    assert "import_module" in found[0]


def test_graph_bfs_transitive() -> None:
    graph = DependencyGraph()
    graph.add_dependency("a.py", "b.py")
    graph.add_dependency("b.py", "c.py")
    graph.add_dependency("d.py", "c.py")
    chains = graph.find_dependents({"c.py"})
    assert set(chains) == {"b.py", "a.py", "d.py"}
    assert chains["a.py"] == ["c.py", "b.py", "a.py"]


def test_graph_cycle_no_loop() -> None:
    graph = DependencyGraph()
    graph.add_dependency("a.py", "b.py")
    graph.add_dependency("b.py", "a.py")
    chains = graph.find_dependents({"a.py"})
    assert set(chains) == {"b.py"}


def test_collect_tests(project: Path) -> None:
    module = ProjectModule(project, "tests/test_core.py")
    module.parse()
    tests = TestModule.from_module(module).collect_tests()
    ids = sorted(test.id for test in tests)
    assert ids == [
        "tests/test_core.py::TestCoreGroup::test_core_group",
        "tests/test_core.py::test_core",
    ]


def test_test_id_and_rank() -> None:
    test = Test("tests/test_a.py", "test_x", "TestY")
    assert test.id == "tests/test_a.py::TestY::test_x"
    test.set_reason("изменённый тест")
    test.assign_rank(3)
    assert test.rank == 3
    whole = Test("tests/broken.py", "")
    assert whole.id == "tests/broken.py"
