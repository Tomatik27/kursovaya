"""Метаданные тестов (класс «Метаданные тестов», стереотип «entity»).

Карта покрытия «тест — код» и история падений тестов в двух файлах JSON.
Метаданные загружаются из файлов, проверяются на структуру и возраст
и выдают покрытие модуля. Повреждённые или отсутствующие метаданные
не прерывают работу: отбор выполняется по графу зависимостей
с предупреждением.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

#: Имя файла карты покрытия в каталоге метаданных.
COVERAGE_FILENAME = "coverage.json"
#: Имя файла истории падений в каталоге метаданных.
FAILURES_FILENAME = "failures.json"


@dataclass(frozen=True)
class ModuleCoverage:
    """Покрытие модуля проекта тестами."""

    coverage_percent: float
    tests: Tuple[str, ...]


@dataclass(frozen=True)
class TestHistory:
    """Статистика выполнения теста."""

    runs: int
    failures: int
    last_failure: Optional[str] = None


@dataclass
class TestMetadata:
    """Метаданные тестов: карта покрытия, история падений, дата формирования."""

    coverage: Dict[str, ModuleCoverage] = field(default_factory=dict)
    failures: Dict[str, TestHistory] = field(default_factory=dict)
    generated_at: Optional[datetime] = None
    present: bool = False

    def coverage_of(self, module_path: str) -> Optional[ModuleCoverage]:
        """Возвращает покрытие модуля; None, если записи нет."""
        return self.coverage.get(module_path)

    def history_of(self, test_id: str) -> Optional[TestHistory]:
        """Возвращает историю падений теста; None, если записи нет."""
        return self.failures.get(test_id)

    def covering_tests(self, module_path: str) -> Set[str]:
        """Возвращает идентификаторы тестов, покрывающих модуль."""
        entry = self.coverage.get(module_path)
        if entry is None:
            return set()
        return set(entry.tests)

    def is_stale(self, max_age_hours: int) -> bool:
        """Проверяет, не превышает ли возраст метаданных предельный."""
        if self.generated_at is None:
            return True
        return datetime.now() - self.generated_at > timedelta(
            hours=max_age_hours
        )


def _parse_timestamp(value: object) -> Optional[datetime]:
    """Разбирает дату ISO 8601; при ошибке возвращает None."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _load_json(path: Path) -> Optional[dict]:
    """Читает JSON-объект из файла; при ошибке возвращает None."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _parse_coverage(data: dict) -> Dict[str, ModuleCoverage]:
    """Разбирает карту покрытия: «путь модуля → покрытие и тесты»."""
    coverage: Dict[str, ModuleCoverage] = {}
    raw = data.get("coverage")
    if not isinstance(raw, dict):
        return coverage
    for module_path, entry in raw.items():
        if not isinstance(entry, dict):
            continue
        percent_value = entry.get("coverage_percent")
        if not isinstance(percent_value, (int, float)):
            continue
        percent = float(percent_value)
        tests = entry.get("tests")
        if not isinstance(tests, list):
            continue
        coverage[str(module_path)] = ModuleCoverage(
            coverage_percent=percent,
            tests=tuple(str(item) for item in tests),
        )
    return coverage


def _parse_failures(data: dict) -> Dict[str, TestHistory]:
    """Разбирает историю падений: «идентификатор теста → статистика»."""
    failures: Dict[str, TestHistory] = {}
    raw = data.get("failures")
    if not isinstance(raw, dict):
        return failures
    for test_id, entry in raw.items():
        if not isinstance(entry, dict):
            continue
        runs_value = entry.get("runs")
        failures_value = entry.get("failures")
        if not isinstance(runs_value, int) or not isinstance(failures_value, int):
            continue
        runs = runs_value
        count = failures_value
        if runs < 0 or count < 0 or count > runs:
            continue
        last = entry.get("last_failure")
        failures[str(test_id)] = TestHistory(
            runs=runs,
            failures=count,
            last_failure=str(last) if last else None,
        )
    return failures


def load_metadata(
    metadata_dir: Optional[Path], max_age_hours: int
) -> Tuple[TestMetadata, List[str]]:
    """Загружает метаданные тестов из каталога.

    Возвращает (метаданные, предупреждения). Отсутствующий или
    повреждённый файл считается отсутствующими метаданными
    с предупреждением; при возрасте старше предельного выдаётся
    предупреждение об устаревании.
    """
    warnings: List[str] = []
    metadata = TestMetadata()
    if metadata_dir is None:
        warnings.append(
            "Метаданные тестов не заданы: отбор выполняется только "
            "по графу зависимостей."
        )
        return metadata, warnings

    coverage_data = _load_json(metadata_dir / COVERAGE_FILENAME)
    failures_data = _load_json(metadata_dir / FAILURES_FILENAME)
    if coverage_data is None or failures_data is None:
        warnings.append(
            "Метаданные тестов отсутствуют или повреждены: отбор "
            "выполняется только по графу зависимостей."
        )
        return metadata, warnings

    generated = _parse_timestamp(coverage_data.get("generated_at"))
    if generated is None:
        generated = _parse_timestamp(failures_data.get("generated_at"))

    metadata.coverage = _parse_coverage(coverage_data)
    metadata.failures = _parse_failures(failures_data)
    metadata.generated_at = generated
    metadata.present = True

    if generated is None or metadata.is_stale(max_age_hours):
        warnings.append(
            "Метаданные тестов устарели: ранжирование может быть "
            "неточным."
        )
    return metadata, warnings
