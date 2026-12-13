# Демонстрация приложения А

Небольшой репозиторий для демонстрации работы ПП `test_selector` из курсовой работы.

## Структура

- `shop/__init__.py`, `shop/prices.py`, `shop/discount.py` — пакет из трёх модулей;
- `shop/discount.py` импортирует `shop/prices.py`;
- три тестовых файла содержат четыре теста:
  - `test_discount.py` — `TestDiscount::test_ten_percent`, `TestDiscount::test_zero`;
  - `test_prices.py` — `test_total`;
  - `test_catalog.py` — `test_version`, независимый тест.

Во втором коммите изменён только `shop/prices.py`. Затронуты `shop/prices.py`, зависимый `shop/discount.py` и два связанных тестовых файла. Из четырёх тестов отбираются три; `test_version` исключается, сокращение — 25 %.

## Запуск

После клонирования основного репозитория сначала восстановите историю
коммитов демонстрационного примера:

```bat
D:\kursovaya\venv\Scripts\python.exe examples\appendix_a\init_repo.py
```

Затем из каталога `D:\kursovaya` (в PowerShell или командной строке):

```bat
examples\appendix_a\run_example.cmd
```

Эквивалентная команда из самого демонстрационного репозитория:

```bat
cd /d D:\kursovaya\examples\appendix_a
set PYTHONPATH=D:\kursovaya
D:\kursovaya\venv\Scripts\python.exe -m test_selector --repo . --base HEAD~1
```

В PowerShell вместо `set PYTHONPATH=...` используется `$env:PYTHONPATH = "D:\kursovaya"`.

Проверка тестов примера:

```bat
cd /d D:\kursovaya\examples\appendix_a
D:\kursovaya\venv\Scripts\python.exe -m pytest -q
```

## Запуск на другой машине через wheel

1. Соберите пакет из корня проекта: `pip wheel . --no-deps -w dist`
   и скопируйте файл `dist\test_selector-1.0.0-py3-none-any.whl`
   вместе с папкой `examples\appendix_a`.
2. Установите пакет в окружение на целевой машине:
   `python -m pip install test_selector-1.0.0-py3-none-any.whl`.
3. Восстановите историю примера: `python init_repo.py`.
4. Запустите `run_example.cmd` (при отсутствии `venv` он использует
   системный `python`) или вызовите напрямую:
   `test-selector --repo . --base HEAD~1`.
