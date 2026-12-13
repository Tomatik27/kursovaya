"""Восстановление истории коммитов демонстрационного репозитория.

После клонирования основного репозитория каталог appendix_a содержит
только файлы. Запуск ``python init_repo.py`` создаёт два коммита:
начальную версию проекта и изменение shop/prices.py (HEAD~1 → HEAD),
после чего демонстрацию можно запустить через run_example.cmd.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROUNDED = "return round(sum(items), 2)"
UNROUNDED = "return sum(items)"


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(root), check=True)


def main() -> None:
    root = Path(__file__).resolve().parent
    if (root / ".git").exists():
        print("Репозиторий уже инициализирован.")
        return

    prices = root / "shop" / "prices.py"
    rounded_source = prices.read_text(encoding="utf-8")
    identity = ["-c", "user.name=Demo Author", "-c", "user.email=demo@example.local"]

    _git(root, "init", "-q")
    try:
        prices.write_text(
            rounded_source.replace(ROUNDED, UNROUNDED), encoding="utf-8"
        )
        _git(root, "add", "-A")
        _git(
            root,
            *identity,
            "commit",
            "-qm",
            "Initial shop example with four tests",
        )
        prices.write_text(rounded_source, encoding="utf-8")
        _git(root, "add", "shop/prices.py")
        _git(root, *identity, "commit", "-qm", "Round calculated prices")
    except BaseException:
        prices.write_text(rounded_source, encoding="utf-8")
        raise
    print("История коммитов восстановлена (HEAD~1 -> HEAD).")


if __name__ == "__main__":
    main()
