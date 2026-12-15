# -*- coding: utf-8 -*-
"""Старая запись продуктов одной строкой: «Свекла 300 г, Лук 100 г»."""


def parse_legacy(raw):
    """Вернуть список (название, число, единица) и отдельные ошибки разбора."""
    items = []
    errors = []
    raw = (raw or "").strip()
    if not raw:
        return items, errors
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        bits = part.split()
        if len(bits) != 3:
            errors.append(f"«{part}»: нужно три слова — продукт, число, единица.")
            continue
        name, amount, unit = bits
        try:
            value = float(amount.replace(",", "."))
        except ValueError:
            errors.append(f"«{part}»: количество не число.")
            continue
        items.append((name, value, unit))
    return items, errors
