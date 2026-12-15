# -*- coding: utf-8 -*-
"""Как показывать количество: целое без хвоста .0 и сразу с единицей."""


def plain_amount(value):
    """3.0 превращается в «3», дробь 1.5 остаётся «1.5»."""
    number = float(value)
    if number.is_integer():
        return str(int(number))
    return f"{number:g}"


def qty_label(amount, unit):
    """Одна подпись вместо двух столбцов: 3г, 1.5л, 4шт."""
    return f"{plain_amount(amount)}{unit}"
