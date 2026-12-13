"""Тесты расчёта стоимости со скидкой."""

from shop.discount import discounted_total


class TestDiscount:
    """Проверки функции discounted_total."""

    def test_ten_percent(self):
        assert discounted_total([100, 50]) == 135

    def test_zero(self):
        assert discounted_total([0, 0]) == 0
