"""Селектор тестов (класс «Селектор тестов», стереотип «control»).

Идентифицирует тесты проекта по соглашению pytest, отбирает их
по графу зависимостей и карте покрытия, вычисляет значимость
по формуле score(t) = α·K(t) + β·F(t), ранжирует тесты и формирует
предупреждения отбора.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple

from .change_analyzer import AnalysisResult, REASON_CHANGED
from .changes_loader import CATEGORY_TEST, ChangedFile, is_test_path
from .config import SelectionCriteria
from .metadata import TestMetadata
from .module import ProjectModule
from .test import (
    REASON_CHANGED_TEST,
    REASON_COVERAGE,
    REASON_DEPENDENCY,
    Test,
)
from .test_module import TestModule


@dataclass
class SelectionResult:
    """Результат выбора релевантных тестов."""

    tests: List[Test] = field(default_factory=list)
    total_count: int = 0
    warnings: List[str] = field(default_factory=list)


class TestSelector:
    """Отбирает, ранжирует тесты и формирует предупреждения отбора."""

    def __init__(self, criteria: SelectionCriteria) -> None:
        self._criteria = criteria

    def identify_tests(
        self,
        modules: Dict[str, ProjectModule],
        skipped_files: List[str],
    ) -> Tuple[Dict[str, Test], List[Test], List[str]]:
        """Идентифицирует тесты проекта по соглашению pytest.

        Возвращает (тесты по идентификаторам, псевдотесты для файлов,
        включённых целиком из-за ошибки разбора, предупреждения).
        """
        tests: Dict[str, Test] = {}
        warnings: List[str] = []
        for rel_path, module in modules.items():
            if not is_test_path(rel_path):
                continue
            for test in TestModule.from_module(module).collect_tests():
                tests[test.id] = test
        whole_files: List[Test] = []
        for rel_path in sorted(skipped_files):
            if not is_test_path(rel_path):
                continue
            warnings.append(
                f"Идентификаторы тестов не определены из-за ошибки "
                f"разбора: {rel_path}; файл включён целиком."
            )
            whole_files.append(Test(rel_path, ""))
        return tests, whole_files, warnings

    def select(
        self,
        analysis: AnalysisResult,
        modules: Dict[str, ProjectModule],
        skipped_files: List[str],
        changed_files: List[ChangedFile],
        metadata: TestMetadata,
    ) -> SelectionResult:
        """Выполняет отбор и ранжирование релевантных тестов.

        Отбор: тесты затронутых модулей и изменённые тестовые файлы
        целиком, тесты расширенной области отбора, тесты, покрывающие
        затронутые модули по карте покрытия. Значимость:
        score(t) = α·K(t) + β·F(t), где K(t) — доля затронутых модулей,
        покрываемых тестом, F(t) — доля падений в истории. При равной
        значимости тесты упорядочиваются по идентификатору.
        """
        result = SelectionResult()
        tests, whole_files, warnings = self.identify_tests(
            modules, skipped_files
        )
        result.warnings.extend(warnings)
        result.total_count = len(tests) + len(whole_files)

        affected = set(analysis.affected)
        selected: Dict[str, Test] = {}
        changed_test_paths = {
            item.effective_path
            for item in changed_files
            if item.category == CATEGORY_TEST
        }

        self._select_by_graph(
            selected, tests, whole_files, analysis, affected, changed_test_paths
        )
        coverage_of_test, stale_refs = self._invert_coverage(
            metadata, set(tests)
        )
        result.warnings.extend(stale_refs)
        self._select_by_coverage(selected, tests, affected, metadata)

        result.warnings.extend(
            self._coverage_warnings(analysis, metadata, affected, selected)
        )
        self._score_and_rank(selected, coverage_of_test, affected, metadata)

        test_paths = {test.module_path for test in selected.values()}
        uncovered = sorted(
            module
            for module in affected
            if module not in test_paths
            and module not in analysis.tested_modules
            and not metadata.covering_tests(module)
        )
        if uncovered:
            result.warnings.append(
                "Модули без тестов: " + ", ".join(uncovered) + "."
            )

        result.tests = sorted(
            selected.values(), key=lambda t: (-t.score, t.id)
        )
        for rank, test in enumerate(result.tests, start=1):
            test.assign_rank(rank)
        return result

    @staticmethod
    def _take(selected: Dict[str, Test], test: Test, reason: str) -> None:
        """Включает тест в отбор, не понижая уже зафиксированную причину."""
        existing = selected.get(test.id)
        if existing is None:
            test.set_reason(reason)
            selected[test.id] = test
        elif _reason_priority(reason) < _reason_priority(existing.reason):
            existing.set_reason(reason)

    def _select_by_graph(
        self,
        selected: Dict[str, Test],
        tests: Dict[str, Test],
        whole_files: List[Test],
        analysis: AnalysisResult,
        affected: Set[str],
        changed_test_paths: Set[str],
    ) -> None:
        """Отбирает тесты затронутых модулей и расширенной области отбора."""
        for test in tests.values():
            if analysis.scope_all or _in_scope(test.module_path, analysis):
                self._take(selected, test, REASON_DEPENDENCY)
            elif test.module_path in affected:
                reason = (
                    REASON_CHANGED_TEST
                    if test.module_path in changed_test_paths
                    else REASON_DEPENDENCY
                )
                self._take(selected, test, reason)
        for test in whole_files:
            if (
                analysis.scope_all
                or _in_scope(test.module_path, analysis)
                or test.module_path in affected
                or test.module_path in changed_test_paths
            ):
                self._take(selected, test, REASON_CHANGED_TEST)

    def _select_by_coverage(
        self,
        selected: Dict[str, Test],
        tests: Dict[str, Test],
        affected: Set[str],
        metadata: TestMetadata,
    ) -> None:
        """Добавляет тесты, покрывающие затронутые модули по карте покрытия."""
        for module_path in sorted(affected):
            for test_id in sorted(metadata.covering_tests(module_path)):
                found = tests.get(test_id)
                if found is not None:
                    self._take(selected, found, REASON_COVERAGE)

    def _invert_coverage(
        self, metadata: TestMetadata, known_ids: Set[str]
    ) -> Tuple[Dict[str, Set[str]], List[str]]:
        """Строит отображение «тест → покрываемые модули».

        Записи о тестах, отсутствующих в проекте, игнорируются
        с предупреждением об устаревших метаданных.
        """
        inverted: Dict[str, Set[str]] = {}
        stale: List[str] = []
        for module_path, entry in metadata.coverage.items():
            for test_id in entry.tests:
                if test_id not in known_ids:
                    stale.append(test_id)
                    continue
                inverted.setdefault(test_id, set()).add(module_path)
        warnings: List[str] = []
        if stale:
            warnings.append(
                f"В метаданных указаны тесты, отсутствующие в проекте "
                f"({len(set(stale))} шт.); записи проигнорированы."
            )
        return inverted, warnings

    def _coverage_warnings(
        self,
        analysis: AnalysisResult,
        metadata: TestMetadata,
        affected: Set[str],
        selected: Dict[str, Test],
    ) -> List[str]:
        """Формирует предупреждения о покрытии затронутых модулей."""
        warnings: List[str] = []
        low: List[str] = []
        unknown: List[str] = []
        for module_path in sorted(affected):
            entry = metadata.coverage_of(module_path)
            if entry is None:
                if metadata.present:
                    unknown.append(module_path)
                continue
            if (
                analysis.affected.get(module_path) == REASON_CHANGED
                and entry.coverage_percent < self._criteria.coverage_threshold
            ):
                low.append(
                    f"{module_path} "
                    f"({entry.coverage_percent:.1f}% < "
                    f"{self._criteria.coverage_threshold:.0f}%)"
                )
        if low:
            warnings.append(
                "Покрытие изменённых модулей ниже порога: "
                + ", ".join(low)
                + "."
            )
        if unknown:
            warnings.append(
                "Покрытие затронутых модулей неизвестно (нет записи "
                "в карте покрытия): " + ", ".join(unknown) + "."
            )
        return warnings

    def _score_and_rank(
        self,
        selected: Dict[str, Test],
        coverage_of_test: Dict[str, Set[str]],
        affected: Set[str],
        metadata: TestMetadata,
    ) -> None:
        """Вычисляет значимость тестов по формуле score(t) = α·K(t) + β·F(t).

        K(t) — доля затронутых модулей, покрываемых тестом; F(t) — доля
        падений теста в истории (при отсутствии истории F(t) = 0).
        """
        total_affected = len(affected)
        for test_id, test in selected.items():
            covered = coverage_of_test.get(test_id, set()) & affected
            k_value = len(covered) / total_affected if total_affected else 0.0
            f_value = 0.0
            history = metadata.history_of(test_id)
            if history is not None and history.runs > 0:
                f_value = history.failures / history.runs
            test.score = (
                self._criteria.alpha * k_value + self._criteria.beta * f_value
            )


def _reason_priority(reason: str) -> int:
    """Приоритет причины выбора: не понижает уже зафиксированную причину."""
    order = {
        REASON_CHANGED_TEST: 0,
        REASON_DEPENDENCY: 1,
        REASON_COVERAGE: 2,
    }
    return order.get(reason, 3)


def _in_scope(module_path: str, analysis: AnalysisResult) -> bool:
    """Проверяет принадлежность модуля расширенной области отбора."""
    return any(
        module_path == directory or module_path.startswith(directory + "/")
        for directory in analysis.scope_dirs
    )
