"""Построитель графа (класс «Построитель графа», стереотип «control»).

Находит файлы .py проекта, разбирает их в синтаксические деревья,
извлекает и разрешает импорты и строит граф зависимостей. Файл
с синтаксической ошибкой или ошибкой чтения пропускается
с предупреждением и не прерывает работу; импорты внешних библиотек
отбрасываются без предупреждения; о динамических импортах формируется
предупреждение.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from .dependency_graph import DependencyGraph
from .module import ImportRecord, ProjectModule, module_name_from_path


@dataclass
class BuildResult:
    """Результат построения графа: граф, модули и предупреждения."""

    graph: DependencyGraph
    modules: Dict[str, ProjectModule] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    skipped_files: List[str] = field(default_factory=list)


class GraphBuilder:
    """Строит граф зависимостей по файлам проекта."""

    def __init__(self, repo_root: Path, excluded_dirs: Tuple[str, ...]) -> None:
        self._repo_root = repo_root
        self._excluded = frozenset(excluded_dirs)
        self._warnings: List[str] = []

    def _find_py_files(self) -> List[str]:
        """Обходит каталоги проекта в алфавитном порядке и находит файлы .py.

        Каталоги, указанные в конфигурации как исключаемые (виртуальное
        окружение, служебные каталоги), пропускаются.
        """
        found: List[str] = []
        for dirpath, dirnames, filenames in os.walk(self._repo_root):
            dirnames.sort()
            rel_dir = Path(dirpath).relative_to(self._repo_root)
            if any(part in self._excluded for part in rel_dir.parts):
                dirnames[:] = []
                continue
            dirnames[:] = [d for d in dirnames if d not in self._excluded]
            for name in sorted(filenames):
                if name.endswith(".py"):
                    rel = (rel_dir / name).as_posix()
                    if rel_dir.parts and rel_dir.parts[0] in self._excluded:
                        continue
                    found.append(rel)
        return found

    def build(self) -> BuildResult:
        """Строит граф зависимостей и возвращает результат с предупреждениями."""
        self._warnings = []
        rel_paths = self._find_py_files()
        modules: Dict[str, ProjectModule] = {}
        skipped: List[str] = []
        for rel_path in rel_paths:
            module = ProjectModule(self._repo_root, rel_path)
            try:
                module.parse()
            except SyntaxError as exc:
                self._warnings.append(
                    f"Файл пропущен из-за синтаксической ошибки: "
                    f"{rel_path} ({exc})"
                )
                skipped.append(rel_path)
                continue
            except (OSError, UnicodeDecodeError) as exc:
                self._warnings.append(
                    f"Файл не прочитан и пропущен: {rel_path} ({exc})"
                )
                skipped.append(rel_path)
                continue
            modules[rel_path] = module

        for module in modules.values():
            self._warnings.extend(module.find_dynamic_imports())

        index = self._build_index(modules)
        graph = DependencyGraph()
        for rel_path, module in modules.items():
            graph.add_module(rel_path)
        for rel_path, module in modules.items():
            for record in module.iter_imports():
                for target in self._resolve(rel_path, record, index):
                    if target != rel_path:
                        graph.add_dependency(rel_path, target)

        if not modules:
            self._warnings.append("В проекте не найдено файлов .py.")
        return BuildResult(
            graph=graph,
            modules=modules,
            warnings=self._warnings,
            skipped_files=skipped,
        )

    def _build_index(
        self, modules: Dict[str, ProjectModule]
    ) -> Dict[str, str]:
        """Индекс «точечное имя модуля → относительный путь файла»."""
        index: Dict[str, str] = {}
        for rel_path, module in modules.items():
            if module.name:
                index[module.name] = rel_path
        return index

    def _resolve(
        self,
        importer_path: str,
        record: ImportRecord,
        index: Dict[str, str],
    ) -> Set[str]:
        """Разрешает имя импорта в пути файлов проекта.

        Импорты внешних библиотек, не разрешившиеся в файлы проекта,
        отбрасываются без предупреждения. Для инструкции
        ``from x import a`` дополнительно проверяется, не является ли
        каждое имя подмодулем ``x.a``.
        """
        full = self._absolute_name(importer_path, record)
        if not full:
            return set()
        results: Set[str] = set()
        target = self._lookup(full, index)
        if target:
            results.add(target)
        if record.names and full:
            for name in record.names:
                if name == "*":
                    continue
                sub = f"{full}.{name}"
                if sub in index:
                    results.add(index[sub])
        return results

    def _absolute_name(self, importer_path: str, record: ImportRecord) -> str:
        """Преобразует (возможно, относительный) импорт в абсолютное имя."""
        if record.level == 0:
            return record.module
        importer_name = module_name_from_path(self._repo_root, importer_path)
        parts = importer_name.split(".")
        if not importer_path.endswith("__init__.py"):
            parts = parts[:-1]
        up = record.level - 1
        if up > len(parts):
            return ""
        if up:
            parts = parts[: len(parts) - up]
        if record.module:
            parts.extend(record.module.split("."))
        return ".".join(parts)

    @staticmethod
    def _lookup(full: str, index: Dict[str, str]) -> Optional[str]:
        """Ищет модуль по абсолютному имени, сокращая составное имя."""
        if full in index:
            return index[full]
        parts = full.split(".")
        for count in range(len(parts) - 1, 0, -1):
            candidate = ".".join(parts[:count])
            if candidate in index:
                return index[candidate]
        return None
