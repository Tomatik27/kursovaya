"""Расчёт стоимости корзины."""


def total_price(items: list[float]) -> float:
    """Вернуть сумму цен всех позиций."""
    return round(sum(items), 2)
