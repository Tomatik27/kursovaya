"""Интерфейс системы контроля версий (стереотип «boundary»).

Граница системы для Git: проверяет доступность клиента Git,
разрешает текущую ревизию и получает от СКВ данные об изменениях
(diff) между ревизиями. Репозиторий используется только на чтение
(п. 3.1 ТЗ).
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import List, Tuple

from .errors import InputDataError, RepositoryAccessError


class VcsInterface:
    """Обёртка над клиентом Git для чтения данных об изменениях."""

    def __init__(self, repo: Path) -> None:
        self._repo = repo

    def _run(self, args: List[str]) -> str:
        """Выполняет команду Git в каталоге репозитория и возвращает вывод.

        Ошибки запуска (Git недоступен, каталог не читается) переводятся
        в RepositoryAccessError (код 2, поток Е1.4 ЛР 5).
        """
        try:
            result = subprocess.run(
                ["git", *args],
                cwd=str(self._repo),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        except OSError as exc:
            raise RepositoryAccessError(
                f"Git недоступен или каталог проекта не читается: {exc}"
            ) from exc
        if result.returncode != 0:
            raise RepositoryAccessError(
                "Ошибка выполнения команды Git: git "
                + " ".join(args)
                + f"\n{result.stderr.strip()}"
            )
        return result.stdout

    def check_available(self) -> None:
        """Проверяет доступность Git и читаемость каталога проекта."""
        self._run(["rev-parse", "--is-inside-work-tree"])

    def resolve_current_revision(self) -> str:
        """Возвращает хеш текущей ревизии (HEAD)."""
        return self._run(["rev-parse", "HEAD"]).strip()

    def check_revision(self, revision: str) -> None:
        """Проверяет существование ревизии; иначе InputDataError (Е1.5)."""
        result = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", revision],
            cwd=str(self._repo),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if result.returncode != 0:
            raise InputDataError(f"Ревизия не найдена: {revision}")

    def get_changed_files(
        self, base: str, head: str
    ) -> List[Tuple[str, str, str]]:
        """Возвращает список изменённых файлов между ревизиями.

        Каждая запись — кортеж (тип изменения, прежний путь, новый путь).
        Для переименованных (R) и удалённых (D) файлов прежний путь
        сохраняется (потоки А1.3 и А1.4 ЛР 5); для прочих типов новый
        путь равен прежнему. Пути — относительно корня репозитория,
        в формате с прямыми слэшами (POSIX).
        """
        out = self._run(
            ["diff", "--name-status", "-M", base, head]
        )
        records: List[Tuple[str, str, str]] = []
        for line in out.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split("\t")
            status = parts[0]
            code = status[0]
            if code == "R" and len(parts) >= 3:
                records.append(("renamed", parts[1], parts[2]))
            elif code == "A" and len(parts) >= 2:
                records.append(("added", parts[1], parts[1]))
            elif code == "M" and len(parts) >= 2:
                records.append(("modified", parts[1], parts[1]))
            elif code == "D" and len(parts) >= 2:
                records.append(("deleted", parts[1], parts[1]))
            elif len(parts) >= 2:
                records.append(("modified", parts[1], parts[1]))
        return records
