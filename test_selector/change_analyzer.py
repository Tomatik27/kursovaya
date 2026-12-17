"""Анализатор изменений (класс «Анализатор изменений», стереотип «control»).

Сопоставляет изменённые файлы с узлами графа зависимостей, обходит
обратный граф от изменённых узлов, расширяет область отбора при
неопределённости и фиксирует причину включения каждого затронутого
модуля. Принцип отбора: при неуверенности область отбора расширяется,
а не сужается — лишний тест допустимее пропущенного.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Dict, List, Set

from .changes_loader import (
    CATEGORY_CONFIG,
    CATEGORY_OTHER,
    ChangedFile,
    is_test_path,
)
from .dependency_graph import DependencyGraph

#: Причина включения: модуль изменён сам.
REASON_CHANGED = "изменён"
#: Причина включения: модуль зависит от изменённого через цепочку импортов.
REASON_DEPENDENT = "транзитивная зависимость"

#: Область отбора, расширенная до всего проекта.
SCOPE_ALL = "*"


@dataclass
class AnalysisResult:
    """Результат анализа изменений зависимостей."""

    affected: Dict[str, str] = field(default_factory=dict)
    reasons: Dict[str, List[str]] = field(default_factory=dict)
    scope_dirs: Set[str] = field(default_factory=set)
    scope_all: bool = False
    warnings: List[str] = field(default_factory=list)
    #: Модули, от которых прямо или косвенно зависит хотя бы один тестовый файл.
    tested_modules: Set[str] = field(default_factory=set)

    @property
    def affected_modules(self) -> List[str]:
        """Затронутые модули в алфавитном порядке."""
        return sorted(self.affected)


class ChangeAnalyzer:
    """Определяет множество модулей, затронутых изменениями."""

    def __init__(self, graph: DependencyGraph) -> None:
        self._graph = graph

    def analyze(self, changed_files: List[ChangedFile]) -> AnalysisResult:
        """Находит затронутые модули и расширяет область отбора.

        Удалённые и переименованные файлы сопоставляются с узлами графа
        по прежнему пути. Изменение conftest.py расширяет область отбора
        до тестов каталога этого файла; изменение файла конфигурации
        тестирования или зависимостей — до всего проекта. Если файл .py
        не найден в графе (пропущен при разборе или добавлен вне проекта),
        область отбора расширяется до его каталога с предупреждением;
        если граф пуст при непустом списке изменений — до всего проекта.
        """
        result = AnalysisResult()
        code_changes: List[ChangedFile] = []
        matched: Set[str] = set()

        for item in changed_files:
            if item.category == CATEGORY_CONFIG:
                self._expand_for_config(item, result)
                continue
            if item.category == CATEGORY_OTHER:
                continue
            code_changes.append(item)

        for item in code_changes:
            effective = item.effective_path
            if effective in self._graph:
                matched.add(effective)

        if code_changes and not self._graph.modules:
            result.scope_all = True
            result.warnings.append(
                "Граф зависимостей пуст при непустом списке изменений; "
                "область отбора расширена до всего проекта."
            )
            for item in code_changes:
                result.affected[item.effective_path] = REASON_CHANGED
                result.reasons[item.effective_path] = [item.effective_path]
            return result

        for item in code_changes:
            effective = item.effective_path
            if effective not in matched:
                directory = str(PurePosixPath(effective).parent)
                if directory == ".":
                    result.scope_all = True
                else:
                    result.scope_dirs.add(directory)
                result.warnings.append(
                    f"Файл {effective} не найден в графе зависимостей; "
                    "область отбора расширена до его каталога."
                )

        for path in sorted(matched):
            result.affected[path] = REASON_CHANGED
            result.reasons[path] = [path]

        test_files = [m for m in self._graph.modules if is_test_path(m)]
        result.tested_modules = self._graph.reachable_from(test_files)

        chains = self._graph.find_dependents(matched)
        for dependent in sorted(chains):
            result.affected[dependent] = REASON_DEPENDENT
            result.reasons[dependent] = chains[dependent]

        return result

    @staticmethod
    def _expand_for_config(
        item: ChangedFile, result: AnalysisResult
    ) -> None:
        """Расширяет область отбора при изменении конфигурации.

        Для conftest.py область расширяется до каталога файла, для прочих
        файлов конфигурации тестирования и зависимостей — до всего проекта.
        """
        effective = item.effective_path
        name = PurePosixPath(effective).name
        if name == "conftest.py":
            directory = str(PurePosixPath(effective).parent)
            if directory == ".":
                result.scope_all = True
            else:
                result.scope_dirs.add(directory)
        else:
            result.scope_all = True
