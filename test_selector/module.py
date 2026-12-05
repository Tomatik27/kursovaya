"""Модуль проекта (класс «Модуль проекта», стереотип «entity»).

Файл .py проекта как узел графа зависимостей. Определяет импортируемые
модули по своему синтаксическому дереву без выполнения кода.
О динамических импортах формируется предупреждение.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Iterator, List, Optional, Tuple

#: Имена вызовов, указывающих на динамический импорт.
_DYNAMIC_IMPORT_CALLS = {"__import__", "import_module", "load_module"}


@dataclass(frozen=True)
class ImportRecord:
    """Одна инструкция импорта из синтаксического дерева."""

    module: str
    level: int
    names: Tuple[str, ...]


def module_name_from_path(repo_root: Path, rel_path: str) -> str:
    """Преобразует относительный путь файла в точечное имя модуля.

    Например, ``pkg/sub/mod.py`` → ``pkg.sub.mod``; для ``__init__.py``
    возвращается имя пакета. Каталог ``src`` в начале пути не входит в имя
    модуля: при раскладке ``src/pkg/mod.py`` имя модуля — ``pkg.mod``,
    как в инструкциях import.
    """
    posix = PurePosixPath(rel_path)
    parts = list(posix.parts)
    if len(parts) > 1 and parts[0] == "src":
        parts = parts[1:]
    if parts and parts[-1] == "__init__.py":
        parts = parts[:-1]
    elif parts and parts[-1].endswith(".py"):
        parts[-1] = parts[-1][:-3]
    return ".".join(parts)


class ProjectModule:
    """Файл .py проекта: путь, имя модуля, дерево разбора."""

    def __init__(self, repo_root: Path, rel_path: str) -> None:
        self.repo_root = repo_root
        self.rel_path = rel_path
        self.name = module_name_from_path(repo_root, rel_path)
        self._tree: Optional[ast.Module] = None

    @property
    def abs_path(self) -> Path:
        """Абсолютный путь файла модуля."""
        return self.repo_root / Path(self.rel_path)

    def parse(self) -> None:
        """Разбирает файл в абстрактное синтаксическое дерево.

        Код не выполняется и не импортируется. Бросает SyntaxError
        и OSError, которые обрабатывает построитель графа.
        """
        source = self.abs_path.read_text(encoding="utf-8")
        self._tree = ast.parse(source, filename=self.rel_path)

    @property
    def tree(self) -> Optional[ast.Module]:
        """Синтаксическое дерево модуля (после parse())."""
        return self._tree

    def iter_imports(self) -> Iterator[ImportRecord]:
        """Перечисляет инструкции import и from … import, включая относительные."""
        if self._tree is None:
            return
        for node in ast.walk(self._tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    yield ImportRecord(module=alias.name, level=0, names=())
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                names = tuple(alias.name for alias in node.names)
                yield ImportRecord(module=module, level=node.level, names=names)

    def find_dynamic_imports(self) -> List[str]:
        """Находит вызовы динамического импорта (importlib, __import__).

        Возвращает описания найденных вызовов для предупреждений.
        """
        found: List[str] = []
        if self._tree is None:
            return found
        for node in ast.walk(self._tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            target = ""
            if isinstance(func, ast.Name):
                target = func.id
            elif isinstance(func, ast.Attribute):
                target = func.attr
            if target in _DYNAMIC_IMPORT_CALLS:
                found.append(f"{self.rel_path}: вызов {target}()")
        return found
