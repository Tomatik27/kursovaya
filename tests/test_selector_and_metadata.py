"""Тесты селектора тестов и метаданных."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from test_selector.change_analyzer import ChangeAnalyzer
from test_selector.changes_loader import ChangedFile
from test_selector.config import DEFAULT_EXCLUDED_DIRS, SelectionCriteria
from test_selector.graph_builder import GraphBuilder
from test_selector.metadata import (
    ModuleCoverage,
    TestHistory,
    TestMetadata,
    load_metadata,
)
from test_selector.selector import TestSelector
from test_selector.test import (
    REASON_CHANGED_TEST,
    REASON_COVERAGE,
    REASON_DEPENDENCY,
)


def _setup(project: Path):
    built = GraphBuilder(project, DEFAULT_EXCLUDED_DIRS).build()
    analyzer = ChangeAnalyzer(built.graph)
    return built, analyzer


def _metadata(project: Path, fresh: bool = True) -> TestMetadata:
    generated = datetime.now() if fresh else datetime.now() - timedelta(hours=48)
    return TestMetadata(
        coverage={
            "pkg/util.py": ModuleCoverage(
                90.0, ("tests/test_core.py::test_core",)
            ),
            "pkg/core.py": ModuleCoverage(
                50.0, ("tests/test_service.py::test_service",)
            ),
        },
        failures={
            "tests/test_core.py::test_core": TestHistory(10, 5),
        },
        generated_at=generated,
        present=True,
    )


def test_identify_tests(project: Path) -> None:
    built, _ = _setup(project)
    selector = TestSelector(SelectionCriteria())
    tests, whole, warnings = selector.identify_tests(built.modules, [])
    assert len(tests) == 3
    assert not whole
    assert not warnings


def test_identify_broken_test_file(project: Path) -> None:
    broken = project / "tests/test_broken.py"
    broken.write_text("def broken(:\n", encoding="utf-8")
    built, _ = _setup(project)
    selector = TestSelector(SelectionCriteria())
    tests, whole, warnings = selector.identify_tests(
        built.modules, built.skipped_files
    )
    assert [test.id for test in whole] == ["tests/test_broken.py"]
    assert warnings


def test_select_by_changed_test(project: Path) -> None:
    built, analyzer = _setup(project)
    changed = [ChangedFile("tests/test_core.py", "modified", "test")]
    analysis = analyzer.analyze(changed)
    selector = TestSelector(SelectionCriteria())
    result = selector.select(
        analysis, built.modules, built.skipped_files, changed, TestMetadata()
    )
    assert [t.id for t in result.tests] == [
        "tests/test_core.py::TestCoreGroup::test_core_group",
        "tests/test_core.py::test_core",
    ]
    assert all(t.reason == REASON_CHANGED_TEST for t in result.tests)
    assert result.total_count == 3


def test_select_by_dependency_and_coverage(project: Path) -> None:
    built, analyzer = _setup(project)
    changed = [ChangedFile("pkg/util.py", "modified", "code")]
    analysis = analyzer.analyze(changed)
    selector = TestSelector(SelectionCriteria())
    result = selector.select(
        analysis,
        built.modules,
        built.skipped_files,
        changed,
        _metadata(project),
    )
    by_id = {t.id: t for t in result.tests}
    # tests/test_core.py не затронут напрямую (тестирует pkg.core);
    # отобран по карте покрытия: K = 1/2, F = 5/10 → 0,5.
    test_core = by_id["tests/test_core.py::test_core"]
    assert test_core.reason == REASON_COVERAGE
    assert test_core.score == 0.6 * 0.5 + 0.4 * 0.5


def test_select_scope_all_selects_everything(project: Path) -> None:
    built, analyzer = _setup(project)
    changed = [ChangedFile("requirements.txt", "modified", "config")]
    analysis = analyzer.analyze(changed)
    selector = TestSelector(SelectionCriteria())
    result = selector.select(
        analysis, built.modules, built.skipped_files, changed, TestMetadata()
    )
    assert len(result.tests) == 3


def test_ranking_orders_by_score_then_id(project: Path) -> None:
    built, analyzer = _setup(project)
    changed = [ChangedFile("pkg/util.py", "modified", "code")]
    analysis = analyzer.analyze(changed)
    selector = TestSelector(SelectionCriteria())
    result = selector.select(
        analysis,
        built.modules,
        built.skipped_files,
        changed,
        _metadata(project),
    )
    for prev, nxt in zip(result.tests, result.tests[1:]):
        assert (prev.score, nxt.id) >= (nxt.score, prev.id) or prev.score > nxt.score
    assert [t.rank for t in result.tests] == list(
        range(1, len(result.tests) + 1)
    )


def test_low_coverage_warning(project: Path) -> None:
    built, analyzer = _setup(project)
    changed = [ChangedFile("pkg/core.py", "modified", "code")]
    analysis = analyzer.analyze(changed)
    selector = TestSelector(SelectionCriteria())
    result = selector.select(
        analysis,
        built.modules,
        built.skipped_files,
        changed,
        _metadata(project),
    )
    assert any("ниже порога" in w for w in result.warnings)


def test_modules_without_tests_warning(project: Path) -> None:
    built, analyzer = _setup(project)
    changed = [ChangedFile("pkg/service.py", "modified", "code")]
    analysis = analyzer.analyze(changed)
    selector = TestSelector(SelectionCriteria())
    result = selector.select(
        analysis, built.modules, built.skipped_files, changed, TestMetadata()
    )
    assert any("Модули без тестов" in w for w in result.warnings)


def test_stale_metadata_reference_warning(project: Path) -> None:
    built, analyzer = _setup(project)
    changed = [ChangedFile("pkg/util.py", "modified", "code")]
    analysis = analyzer.analyze(changed)
    metadata = TestMetadata(
        coverage={
            "pkg/util.py": ModuleCoverage(
                90.0, ("tests/test_core.py::test_core", "tests/no.py::gone")
            )
        },
        present=True,
    )
    selector = TestSelector(SelectionCriteria())
    result = selector.select(
        analysis, built.modules, built.skipped_files, changed, metadata
    )
    assert any("отсутствующие в проекте" in w for w in result.warnings)


def test_load_metadata_missing_dir(project: Path) -> None:
    metadata, warnings = load_metadata(None, 24)
    assert not metadata.present
    assert warnings


def test_load_metadata_corrupt(project: Path) -> None:
    meta_dir = project / "meta"
    meta_dir.mkdir()
    (meta_dir / "coverage.json").write_text("{oops", encoding="utf-8")
    metadata, warnings = load_metadata(meta_dir, 24)
    assert not metadata.present
    assert warnings


def test_load_metadata_fresh_and_stale(project: Path) -> None:
    meta_dir = project / "meta"
    meta_dir.mkdir()
    fresh = datetime.now().isoformat()
    stale = (datetime.now() - timedelta(hours=48)).isoformat()
    coverage = {
        "generated_at": fresh,
        "coverage": {
            "pkg/util.py": {"coverage_percent": 90.0, "tests": ["a::b"]}
        },
    }
    failures = {
        "generated_at": fresh,
        "failures": {"a::b": {"runs": 4, "failures": 1}},
    }
    (meta_dir / "coverage.json").write_text(
        json.dumps(coverage), encoding="utf-8"
    )
    (meta_dir / "failures.json").write_text(
        json.dumps(failures), encoding="utf-8"
    )
    metadata, warnings = load_metadata(meta_dir, 24)
    assert metadata.present
    assert not warnings
    assert metadata.coverage_of("pkg/util.py").coverage_percent == 90.0
    assert metadata.history_of("a::b").failures == 1

    coverage["generated_at"] = stale
    (meta_dir / "coverage.json").write_text(
        json.dumps(coverage), encoding="utf-8"
    )
    _, warnings = load_metadata(meta_dir, 24)
    assert any("устарели" in w for w in warnings)
