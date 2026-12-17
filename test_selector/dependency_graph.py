"""Граф зависимостей (класс «Граф зависимостей», стереотип «entity»).

Ориентированный граф импортов между модулями проекта; хранит прямой
граф «модуль → импортируемые модули» и обратный граф «модуль → зависящие
от него модули». Транзитивное замыкание выполняется обходом обратного
графа в ширину со сложностью O(|V| + |E|); посещённые вершины
запоминаются, циклические зависимости обрабатываются без зацикливания.
"""

from __future__ import annotations

from collections import deque
from typing import Dict, Iterable, List, Set


class DependencyGraph:
    """Прямой и обратный графы зависимостей между модулями проекта."""

    def __init__(self) -> None:
        self._forward: Dict[str, Set[str]] = {}
        self._reverse: Dict[str, Set[str]] = {}

    def add_module(self, module_path: str) -> None:
        """Добавляет модуль в качестве узла графа."""
        self._forward.setdefault(module_path, set())
        self._reverse.setdefault(module_path, set())

    def add_dependency(self, importer: str, imported: str) -> None:
        """Добавляет ребро «importer импортирует imported»."""
        self.add_module(importer)
        self.add_module(imported)
        self._forward[importer].add(imported)
        self._reverse[imported].add(importer)

    @property
    def modules(self) -> Set[str]:
        """Множество всех модулей-узлов графа."""
        return set(self._forward)

    def __contains__(self, module_path: str) -> bool:
        return module_path in self._forward

    def __len__(self) -> int:
        return len(self._forward)

    def imported_by(self, module_path: str) -> Set[str]:
        """Возвращает модули, прямо импортируемые данным."""
        return set(self._forward.get(module_path, set()))

    def importers_of(self, module_path: str) -> Set[str]:
        """Возвращает модули, прямо зависящие от данного."""
        return set(self._reverse.get(module_path, set()))

    def find_dependents(
        self, changed: Iterable[str]
    ) -> Dict[str, List[str]]:
        """Находит все модули, прямо или косвенно зависящие от изменённых.

        Выполняет обход обратного графа в ширину от изменённых узлов.
        Возвращает словарь «затронутый модуль → цепочка причин»
        (последний элемент — непосредственный импортёр, первый —
        изменённый модуль). Обход детерминирован: соседи обрабатываются
        в алфавитном порядке.
        """
        starts = sorted(set(changed))
        chains: Dict[str, List[str]] = {}
        visited: Set[str] = set(starts)
        queue: deque = deque()
        for start in starts:
            if start in self._reverse:
                queue.append((start, [start]))
        while queue:
            current, chain = queue.popleft()
            for dependent in sorted(self._reverse.get(current, set())):
                if dependent in visited:
                    continue
                visited.add(dependent)
                new_chain = [*chain, dependent]
                chains[dependent] = new_chain
                queue.append((dependent, new_chain))
        return chains

    def reachable_from(self, starts: Iterable[str]) -> Set[str]:
        """Находит все модули, от которых прямо или косвенно зависят начальные.

        Обход прямого графа в ширину; сами начальные модули в результат
        не входят, если до них нет пути из других начальных.
        """
        found: Set[str] = set()
        queue: deque = deque(starts)
        while queue:
            current = queue.popleft()
            for imported in self._forward.get(current, ()):
                if imported not in found:
                    found.add(imported)
                    queue.append(imported)
        return found
