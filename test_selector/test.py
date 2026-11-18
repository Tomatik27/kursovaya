"""Тест (класс «Тест», стереотип «entity»).

Тестовая функция pytest с идентификатором «путь::[класс::]функция».
Определяет причину своего выбора и получает ранг.
"""

from __future__ import annotations

from typing import Optional

#: Причины выбора теста для перечня.
REASON_CHANGED_TEST = "изменённый тест"
REASON_DEPENDENCY = "транзитивная зависимость"
REASON_COVERAGE = "карта покрытия"


class Test:
    """Релевантный тест: идентификатор, причина выбора, значимость, ранг."""

    def __init__(
        self,
        module_path: str,
        name: str,
        class_name: Optional[str] = None,
    ) -> None:
        self.module_path = module_path
        self.name = name
        self.class_name = class_name
        self.reason = REASON_DEPENDENCY
        self.score = 0.0
        self.rank = 0

    @property
    def id(self) -> str:
        """Идентификатор теста в формате «путь::[класс::]функция».

        Для псевдотеста, объединяющего файл целиком (идентификаторы
        тестов файла не определены из-за ошибки разбора), возвращает
        просто путь файла.
        """
        if not self.name:
            return self.module_path
        if self.class_name:
            return f"{self.module_path}::{self.class_name}::{self.name}"
        return f"{self.module_path}::{self.name}"

    def set_reason(self, reason: str) -> None:
        """Определяет причину выбора теста."""
        self.reason = reason

    def assign_rank(self, rank: int) -> None:
        """Присваивает тесту порядковый номер в перечне."""
        self.rank = rank

    def __repr__(self) -> str:
        return f"Test({self.id!r}, rank={self.rank}, score={self.score:.4f})"
