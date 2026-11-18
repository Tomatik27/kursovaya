"""Загрузчик изменений (класс «Загрузчик изменений», стереотип «control»).

Запрашивает изменения у интерфейса системы контроля версий, фильтрует
пути, присваивает каждому файлу категорию (исходный код, тест,
конфигурация, прочее) и передаёт результат на анализ
(п. 2.2 ТЗ, потоки А1.2–А1.5 ЛР 5).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import List, Optional, Tuple

from .vcs import VcsInterface

#: Типы изменения файла (п. 2.2 ТЗ).
CHANGE_TYPES = ("added", "modified", "deleted", "renamed")

#: Категории изменённых файлов.
CATEGORY_CODE = "code"
CATEGORY_TEST = "test"
CATEGORY_CONFIG = "config"
CATEGORY_OTHER = "other"

#: Файлы конфигурации тестирования и зависимостей (п. 2.2, 2.4 ТЗ).
_CONFIG_FILENAMES = (
    "pytest.ini",
    "setup.cfg",
    "pyproject.toml",
    "tox.ini",
    "conftest.py",
)


def _is_config(path: str) -> bool:
    name = PurePosixPath(path).name
    if name in _CONFIG_FILENAMES:
        return True
    return name.startswith("requirements") and name.endswith(".txt")


def is_test_path(path: str) -> bool:
    """Проверяет путь по соглашению pytest: test_*.py, *_test.py, tests/."""
    posix = PurePosixPath(path)
    name = posix.name
    if name.startswith("test_") and name.endswith(".py"):
        return True
    if name.endswith("_test.py"):
        return True
    return "tests" in posix.parts[:-1] or "test" in posix.parts[:-1]


@dataclass(frozen=True)
class ChangedFile:
    """Зафиксированное изменение файла с путём и типом (ЛР 5, табл. 2.2)."""

    path: str
    change_type: str
    category: str
    old_path: Optional[str] = None

    @property
    def effective_path(self) -> str:
        """Путь для анализа: для удалённых и переименованных — прежний."""
        if self.change_type in ("deleted", "renamed") and self.old_path:
            return self.old_path
        return self.path


def categorize(path: str) -> str:
    """Определяет категорию файла (шаг 8 скорректированного потока ЛР 5)."""
    name = PurePosixPath(path).name
    if name == "conftest.py":
        return CATEGORY_CONFIG
    if _is_config(path):
        return CATEGORY_CONFIG
    if not path.endswith(".py"):
        return CATEGORY_OTHER
    if is_test_path(path):
        return CATEGORY_TEST
    return CATEGORY_CODE


class ChangesLoader:
    """Получает список изменённых файлов и готовит его к анализу."""

    def __init__(self, vcs: VcsInterface) -> None:
        self._vcs = vcs

    def resolve_head(self, head: Optional[str]) -> str:
        """Определяет целевую ревизию: заданную или текущую (А1.1)."""
        if head:
            self._vcs.check_revision(head)
            return head
        return self._vcs.resolve_current_revision()

    def load(
        self, base: str, head: str
    ) -> Tuple[List[ChangedFile], int, List[str]]:
        """Возвращает (изменённые файлы, число прочих файлов, предупреждения).

        Проверяет доступность Git и существование ревизий до запроса
        списка файлов (потоки Е1.4, Е1.5 ЛР 5). Файлы категории «прочее»
        учитываются только в статистике (поток А1.5).
        """
        self._vcs.check_available()
        self._vcs.check_revision(base)
        self._vcs.check_revision(head)

        records = self._vcs.get_changed_files(base, head)
        changed: List[ChangedFile] = []
        others_count = 0
        for change_type, old_path, new_path in records:
            category = categorize(new_path)
            if category == CATEGORY_OTHER:
                others_count += 1
            changed.append(
                ChangedFile(
                    path=new_path,
                    change_type=change_type,
                    category=category,
                    old_path=old_path if old_path != new_path else None,
                )
            )
        changed.sort(key=lambda item: item.path)
        warnings: List[str] = []
        if others_count:
            warnings.append(
                f"{others_count} изменённых файл(ов) вне области анализа "
                "учтены только в статистике."
            )
        return changed, others_count, warnings
