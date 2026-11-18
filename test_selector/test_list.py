"""Перечень тестов (класс «Перечень тестов», стереотип «entity»).

Итоговый документ JSON для CI-сервера. Принимает предупреждения,
собирает данные, упорядочивает элементы детерминированно (тесты —
по рангу и идентификатору, файлы и модули — по алфавиту) и преобразуется
в документ версионированной структуры. Запись выполняется атомарно
через временный файл.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import List, Optional, Sequence

from .selector import SelectionResult
from .test import Test

#: Версия формата перечня.
SCHEMA_VERSION = "1.0"


class TestList:
    """Итоговый перечень релевантных тестов."""

    def __init__(self, base: str, head: str) -> None:
        self.schema_version = SCHEMA_VERSION
        self.base = base
        self.head = head
        self.changed_files: List[str] = []
        self.affected_modules: List[str] = []
        self.tests: List[Test] = []
        self.warnings: List[str] = []
        self.stats: dict = {}

    def add_warning(self, warning: str) -> None:
        """Принимает предупреждение для включения в перечень."""
        if warning not in self.warnings:
            self.warnings.append(warning)

    def add_warnings(self, warnings: Sequence[str]) -> None:
        """Принимает несколько предупреждений, сохраняя порядок и уникальность."""
        for warning in warnings:
            self.add_warning(warning)

    def collect(
        self,
        changed_files: Sequence[str],
        affected_modules: Sequence[str],
        selection: SelectionResult,
    ) -> None:
        """Собирает данные перечня и вычисляет статистику отбора."""
        self.changed_files = sorted(changed_files)
        self.affected_modules = sorted(affected_modules)
        self.tests = list(selection.tests)
        total = selection.total_count
        selected = len(selection.tests)
        reduction = (
            round(100.0 * (total - selected) / total, 1) if total else 0.0
        )
        self.stats = {
            "total_tests": total,
            "selected_tests": selected,
            "excluded_tests": total - selected,
            "reduction_percent": reduction,
        }

    def to_dict(self) -> dict:
        """Преобразует перечень в документ версионированной структуры."""
        return {
            "schema_version": self.schema_version,
            "base": self.base,
            "head": self.head,
            "changed_files": sorted(self.changed_files),
            "affected_modules": sorted(self.affected_modules),
            "tests": [
                {
                    "id": test.id,
                    "reason": test.reason,
                    "rank": test.rank,
                    "score": round(test.score, 4),
                }
                for test in self.tests
            ],
            "warnings": sorted(self.warnings),
            "stats": self.stats,
        }

    def to_json(self) -> str:
        """Сериализует перечень в JSON (UTF-8, детерминированный вид)."""
        return json.dumps(
            self.to_dict(),
            ensure_ascii=False,
            indent=2,
            sort_keys=False,
        )

    def write(self, output_path: Optional[Path]) -> None:
        """Записывает перечень в файл атомарно либо выводит в stdout.

        Запись выполняется через временный файл в каталоге назначения:
        при сбое записи временный файл удаляется, прежний выходной файл
        сохраняется.
        """
        document = self.to_json()
        if output_path is None:
            print(document)
            return
        output_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = output_path.with_name(
            output_path.name + ".tmp"
        )
        try:
            temp_path.write_text(document + "\n", encoding="utf-8")
            os.replace(str(temp_path), str(output_path))
        except OSError:
            try:
                temp_path.unlink()
            except OSError:
                pass
            raise
