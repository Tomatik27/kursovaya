"""Исключения ПП и соответствующие им коды завершения.

Коды завершения:
0 — перечень сформирован;
1 — ошибка входных данных или конфигурации;
2 — ошибка доступа к репозиторию.
"""

from __future__ import annotations


class SelectorError(Exception):
    """Базовая ошибка ПП; несёт код завершения процесса."""

    exit_code = 1


class InputDataError(SelectorError):
    """Ошибка входных данных или конфигурации (код завершения 1)."""

    exit_code = 1


class RepositoryAccessError(SelectorError):
    """Ошибка доступа к репозиторию или системе контроля версий (код 2)."""

    exit_code = 2
