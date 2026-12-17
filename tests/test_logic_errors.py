"""Тесты на логические ошибки, обнаруженные при разработке."""

from __future__ import annotations

from pathlib import Path

from test_selector.change_analyzer import ChangeAnalyzer
from test_selector.changes_loader import ChangedFile
from test_selector.config import DEFAULT_EXCLUDED_DIRS, SelectionCriteria
from test_selector.graph_builder import GraphBuilder
from test_selector.selector import TestSelector


def _make(root: Path, files: dict) -> None:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def test_relative_imports_in_package_init(tmp_path: Path) -> None:
    """Ошибка 1: относительные импорты в __init__.py должны давать рёбра."""
    _make(
        tmp_path,
        {
            "pkg/__init__.py": "from .core import run\nfrom . import util\n",
            "pkg/core.py": "def run():\n    return 1\n",
            "pkg/util.py": "VALUE = 1\n",
            "tests/test_pkg.py": "import pkg\n\n\ndef test_pkg():\n    pass\n",
        },
    )
    built = GraphBuilder(tmp_path, DEFAULT_EXCLUDED_DIRS).build()
    assert built.graph.imported_by("pkg/__init__.py") == {
        "pkg/core.py",
        "pkg/util.py",
    }
    analysis = ChangeAnalyzer(built.graph).analyze(
        [ChangedFile("pkg/core.py", "modified", "code")]
    )
    assert "tests/test_pkg.py" in analysis.affected


def test_package_init_has_no_self_dependency(tmp_path: Path) -> None:
    """Ошибка 1 (следствие): from . import x не создаёт ребро на себя."""
    _make(
        tmp_path,
        {"pkg/__init__.py": "from . import util\n", "pkg/util.py": "X = 1\n"},
    )
    built = GraphBuilder(tmp_path, DEFAULT_EXCLUDED_DIRS).build()
    assert "pkg/__init__.py" not in built.graph.imported_by("pkg/__init__.py")


def _identify(tmp_path: Path):
    built = GraphBuilder(tmp_path, DEFAULT_EXCLUDED_DIRS).build()
    tests, _, _ = TestSelector(SelectionCriteria()).identify_tests(
        built.modules, built.skipped_files
    )
    return set(tests)


def test_unittest_class_tests_are_identified(tmp_path: Path) -> None:
    """Ошибка 2: методы наследников unittest.TestCase — тесты pytest."""
    _make(
        tmp_path,
        {
            "tests/test_u.py": (
                "import unittest\n\n\n"
                "class CoreCases(unittest.TestCase):\n"
                "    def test_one(self):\n        pass\n"
                "    def helper(self):\n        pass\n"
            )
        },
    )
    assert _identify(tmp_path) == {"tests/test_u.py::CoreCases::test_one"}


def test_async_tests_are_identified(tmp_path: Path) -> None:
    """Ошибка 3: асинхронные тестовые функции — тоже тесты."""
    _make(
        tmp_path,
        {"tests/test_a.py": "async def test_async():\n    pass\n"},
    )
    assert _identify(tmp_path) == {"tests/test_a.py::test_async"}


def test_module_reached_by_tests_has_no_warning(tmp_path: Path) -> None:
    """Ошибка 4: модуль, который тесты достигают по цепочке импортов,
    не попадает в предупреждение «Модули без тестов»."""
    _make(
        tmp_path,
        {
            "shop/__init__.py": "",
            "shop/prices.py": "RATE = 1\n",
            "shop/cart.py": "from .prices import RATE\n",
            "tests/test_cart.py": (
                "from shop.cart import RATE\n\n\ndef test_cart():\n    pass\n"
            ),
            "shop/lonely.py": "X = 1\n",
        },
    )
    built = GraphBuilder(tmp_path, DEFAULT_EXCLUDED_DIRS).build()
    changed = [
        ChangedFile("shop/prices.py", "modified", "code"),
        ChangedFile("shop/lonely.py", "modified", "code"),
    ]
    analysis = ChangeAnalyzer(built.graph).analyze(changed)
    from test_selector.metadata import TestMetadata

    result = TestSelector(SelectionCriteria()).select(
        analysis, built.modules, built.skipped_files, changed, TestMetadata()
    )
    warning = [w for w in result.warnings if "без тестов" in w]
    assert warning == ["Модули без тестов: shop/lonely.py."]
