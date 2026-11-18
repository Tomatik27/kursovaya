"""Точка входа для запуска ПП командой ``python -m test_selector``."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
