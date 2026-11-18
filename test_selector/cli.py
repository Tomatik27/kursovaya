"""Интерфейс командной строки (класс «Интерфейс командной строки», «boundary»).

Принимает параметры запуска, выводит справку и сообщения об ошибках,
запускает конвейер отбора тестов и записывает перечень в файл или
стандартный вывод. Возвращает CI-серверу код завершения:
0 — перечень сформирован; 1 — ошибка входных данных или конфигурации;
2 — ошибка доступа к репозиторию.
"""

from __future__ import annotations

import sys
from typing import List, Optional, Sequence, TextIO

from .change_analyzer import ChangeAnalyzer
from .changes_loader import ChangesLoader
from .config import RunConfig, load_run_config
from .errors import SelectorError
from .graph_builder import GraphBuilder
from .metadata import load_metadata
from .selector import SelectionResult, TestSelector
from .test_list import TestList
from .vcs import VcsInterface


def _log(config: RunConfig, message: str, err: TextIO = sys.stderr) -> None:
    """Выводит диагностическое сообщение в подробном режиме."""
    if config.verbose:
        err.write(message + "\n")


def _run_pipeline(config: RunConfig, err: TextIO = sys.stderr) -> TestList:
    """Выполняет пять задач конвейера и возвращает итоговый перечень."""
    vcs = VcsInterface(config.repo)
    loader = ChangesLoader(vcs)

    head = loader.resolve_head(config.head)
    _log(config, f"Ревизии сравнения: base={config.base} head={head}", err)
    changed, others_count, load_warnings = loader.load(config.base, head)
    _log(
        config,
        f"Изменённых файлов: {len(changed)} (прочих: {others_count})",
        err,
    )

    test_list = TestList(config.base, head)
    test_list.add_warnings(config.warnings)
    test_list.add_warnings(load_warnings)

    if not changed:
        test_list.add_warning("Между ревизиями нет изменений.")
        test_list.collect([], [], SelectionResult())
        return test_list

    builder = GraphBuilder(config.repo, config.excluded_dirs)
    built = builder.build()
    _log(config, f"Модулей в графе: {len(built.graph)}", err)
    test_list.add_warnings(built.warnings)

    analysis = ChangeAnalyzer(built.graph).analyze(changed)
    _log(
        config,
        f"Затронутых модулей: {len(analysis.affected)}; "
        f"область отбора: "
        + ("весь проект" if analysis.scope_all else ", ".join(
            sorted(analysis.scope_dirs)
        ) or "не расширена"),
        err,
    )
    test_list.add_warnings(analysis.warnings)

    metadata, meta_warnings = load_metadata(
        config.metadata_dir, config.criteria.metadata_max_age_hours
    )
    test_list.add_warnings(meta_warnings)

    selector = TestSelector(config.criteria)
    selection = selector.select(
        analysis,
        built.modules,
        built.skipped_files,
        changed,
        metadata,
    )
    test_list.add_warnings(selection.warnings)
    _log(
        config,
        f"Отобрано тестов: {len(selection.tests)} "
        f"из {selection.total_count}",
        err,
    )

    test_list.collect(
        [item.path for item in changed],
        analysis.affected_modules,
        selection,
    )
    return test_list


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Точка входа: разбирает параметры, запускает конвейер, возвращает код."""
    args = list(argv) if argv is not None else sys.argv[1:]
    try:
        config = load_run_config(args)
        test_list = _run_pipeline(config)
        test_list.write(config.output_path)
        return 0
    except SelectorError as exc:
        sys.stderr.write(f"Ошибка: {exc}\n")
        return exc.exit_code
    except OSError as exc:
        sys.stderr.write(f"Ошибка записи перечня: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
