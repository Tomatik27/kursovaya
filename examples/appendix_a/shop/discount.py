"""Расчёт стоимости корзины со скидкой."""

from .prices import total_price


def discounted_total(items: list[float]) -> float:
    """Вернуть стоимость корзины с десятипроцентной скидкой."""
    return total_price(items) * 0.9
