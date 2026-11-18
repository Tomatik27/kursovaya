"""Конфигурация запуска (класс «Конфигурация запуска», стереотип «entity»).

Содержит параметры запуска: путь к репозиторию, ревизии сравнения, пути
к метаданным и выходному файлу, исключаемые каталоги и критерии отбора.
Проверяет обязательные параметры и пути до обращения к Git
(скорректированный поток функции 1, ЛР 5, п. 1.3).
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .errors import InputDataError, RepositoryAccessError

#: Каталоги, исключаемые из обхода проекта по умолчанию (п. 2.3 ТЗ).
DEFAULT_EXCLUDED_DIRS = (
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
    "build",
    "dist",
)

#: Весовые коэффициенты ранжирования по умолчанию (формула (3) ТЗ).
DEFAULT_ALPHA = 0.6
DEFAULT_BETA = 0.4
#: Порог покрытия модуля тестами, % (п. 2.5, 3.2 ТЗ).
DEFAULT_COVERAGE_THRESHOLD = 80.0
#: Предельный возраст метаданных тестов, часов (табл. 1.2 ТЗ).
DEFAULT_METADATA_MAX_AGE_HOURS = 24


@dataclass(frozen=True)
class SelectionCriteria:
    """Критерии отбора (веса α и β, порог покрытия, возраст метаданных)."""

    alpha: float = DEFAULT_ALPHA
    beta: float = DEFAULT_BETA
    coverage_threshold: float = DEFAULT_COVERAGE_THRESHOLD
    metadata_max_age_hours: int = DEFAULT_METADATA_MAX_AGE_HOURS

    def validate(self) -> Tuple["SelectionCriteria", List[str]]:
        """Проверяет допустимость значений; при ошибке принимает умолчания.

        Реализует поток Е4.4 (ЛР 5, табл. 1.4): веса вне допустимых
        значений (α + β ≠ 1) заменяются значениями по умолчанию
        с предупреждением.
        """
        warnings: List[str] = []
        alpha = float(self.alpha)
        beta = float(self.beta)
        threshold = float(self.coverage_threshold)
        max_age = int(self.metadata_max_age_hours)
        valid = (
            0.0 <= alpha <= 1.0
            and 0.0 <= beta <= 1.0
            and abs(alpha + beta - 1.0) < 1e-9
            and 0.0 <= threshold <= 100.0
            and max_age > 0
        )
        if not valid:
            warnings.append(
                "Критерии отбора заданы вне допустимых значений "
                "(α + β ≠ 1 или порог вне 0–100); приняты значения "
                "по умолчанию: α = 0,6, β = 0,4, порог = 80%."
            )
            return SelectionCriteria(), warnings
        return (
            SelectionCriteria(
                alpha=alpha,
                beta=beta,
                coverage_threshold=threshold,
                metadata_max_age_hours=max_age,
            ),
            warnings,
        )


@dataclass
class RunConfig:
    """Параметры одного запуска ПП."""

    repo: Path
    base: str
    head: Optional[str]
    metadata_dir: Optional[Path] = None
    output_path: Optional[Path] = None
    verbose: bool = False
    excluded_dirs: Tuple[str, ...] = DEFAULT_EXCLUDED_DIRS
    criteria: SelectionCriteria = field(default_factory=SelectionCriteria)
    warnings: List[str] = field(default_factory=list)


class _ArgumentParser(argparse.ArgumentParser):
    """Парсер аргументов, переводящий ошибки разбора в InputDataError.

    Реализует поток Е1.1 (ЛР 5, табл. 1.1): неизвестный параметр или
    отсутствие обязательного параметра — сообщение, справка и код 1.
    """

    def error(self, message: str) -> None:
        raise InputDataError(f"{message}\n\n{self.format_help()}")


def _build_parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(
        prog="test-selector",
        description=(
            "Отбор релевантных тестов pytest по изменениям зависимостей "
            "в коде. Формирует перечень тестов в формате JSON для CI."
        ),
    )
    parser.add_argument(
        "--repo",
        default=".",
        help="путь к репозиторию проекта (по умолчанию — текущий каталог)",
    )
    parser.add_argument(
        "--base",
        default=None,
        help="базовая ревизия или ветка сравнения (обязателен)",
    )
    parser.add_argument(
        "--head",
        default=None,
        help="целевая ревизия (по умолчанию — текущая)",
    )
    parser.add_argument(
        "--metadata",
        default=None,
        help="путь к каталогу с файлами метаданных тестов",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="путь к файлу конфигурации и критериев отбора (JSON)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="путь к выходному файлу JSON (по умолчанию — стандартный вывод)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="подробный вывод диагностических сообщений",
    )
    return parser


def _load_config_file(path: Path) -> Dict[str, Any]:
    """Загружает JSON-файл конфигурации; ошибки — InputDataError (код 1)."""
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise InputDataError(
            f"Файл конфигурации недоступен: {path} ({exc})"
        ) from exc
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise InputDataError(
            f"Файл конфигурации содержит неверный JSON: {path} ({exc})"
        ) from exc
    if not isinstance(data, dict):
        raise InputDataError(
            f"Файл конфигурации должен содержать JSON-объект: {path}"
        )
    return data


def _resolve_inside_repo(repo: Path, raw: str, kind: str) -> Path:
    """Преобразует путь и проверяет его принадлежность каталогу репозитория.

    Реализует поток Е1.3 (ЛР 5, табл. 1.1): путь выходного файла
    или метаданных вне каталога репозитория — ошибка, код завершения 1.
    """
    path = Path(raw)
    if not path.is_absolute():
        path = (Path.cwd() / path).resolve()
    else:
        path = path.resolve()
    try:
        path.relative_to(repo)
    except ValueError as exc:
        raise InputDataError(
            f"Путь {kind} выходит за каталог репозитория: {path}"
        ) from exc
    return path


def load_run_config(argv: Sequence[str]) -> RunConfig:
    """Разбирает параметры командной строки и формирует конфигурацию запуска.

    Выполняет проверки Е1.1–Е1.3 до обращения к Git: обязательность базовой
    ревизии, существование репозитория, принадлежность путей репозиторию.
    """
    args = _build_parser().parse_args(argv)

    if not args.base:
        raise InputDataError(
            "Не задана обязательная базовая ревизия (--base).\n\n"
            + _build_parser().format_help()
        )

    repo = Path(args.repo).resolve()
    if not repo.is_dir():
        raise RepositoryAccessError(
            f"Указанный путь не существует или не является каталогом: {repo}"
        )
    if not (repo / ".git").exists():
        raise RepositoryAccessError(
            f"Указанный каталог не является репозиторием Git: {repo}"
        )

    metadata_dir = None
    if args.metadata:
        metadata_dir = _resolve_inside_repo(repo, args.metadata, "метаданных")

    output_path = None
    if args.output:
        output_path = _resolve_inside_repo(repo, args.output, "выходного файла")

    config_data: Dict[str, Any] = {}
    if args.config:
        config_data = _load_config_file(
            _resolve_inside_repo(repo, args.config, "конфигурации")
        )

    criteria = SelectionCriteria(
        **{
            key: value
            for key, value in dict(
                config_data.get("criteria") or {}
            ).items()
            if key in SelectionCriteria.__dataclass_fields__
        }
    )
    criteria, warnings = criteria.validate()

    excluded = list(DEFAULT_EXCLUDED_DIRS)
    extra = config_data.get("excluded_dirs")
    if isinstance(extra, list):
        excluded.extend(str(item) for item in extra)

    return RunConfig(
        repo=repo,
        base=str(args.base),
        head=str(args.head) if args.head else None,
        metadata_dir=metadata_dir,
        output_path=output_path,
        verbose=bool(args.verbose),
        excluded_dirs=tuple(sorted(set(excluded))),
        criteria=criteria,
        warnings=warnings,
    )
