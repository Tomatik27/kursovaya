"""Тесты расчёта полной стоимости."""

from shop.prices import total_price


def test_total():
    assert total_price([100, 50, 25]) == 175
