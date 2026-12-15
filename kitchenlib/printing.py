# -*- coding: utf-8 -*-
"""Текстовый бланк к печати: тот же текст уходит на принтер и в окно просмотра."""

from kitchenlib.qty import plain_amount, qty_label


def _grams(recipe):
    total = 0.0
    for item in recipe["ingredients"]:
        if item["unit"] == "г":
            total += float(item["amount"])
        elif item["unit"] == "кг":
            total += float(item["amount"]) * 1000
    return total


def render_report(recipes, shop):
    """Моноширинный отчёт. Количество сразу с единицей, без отдельного столбца."""
    lines = ["КУХНЯ", "Бланк к печати", "", "СПИСОК ПОКУПОК"]
    if not shop:
        lines.append("  Пока пусто.")
    for row in shop:
        lines.append(f"  {row['name']} — {qty_label(row['amount'], row['unit'])}")
    lines += ["", "РЕЦЕПТЫ"]
    if not recipes:
        lines.append("  Пока нет рецептов.")
    total_grams = 0.0
    for recipe in recipes:
        grams = _grams(recipe)
        total_grams += grams
        lines.append(
            f"  {recipe['title']}: {recipe['portions']} порц., продукты {plain_amount(grams)}г"
        )
        for item in recipe["ingredients"]:
            lines.append(f"    {item['name']} — {qty_label(item['amount'], item['unit'])}")
        if recipe["steps"]:
            lines.append(f"    {recipe['steps']}")
    lines += ["", "ИТОГИ", f"  Рецептов: {len(recipes)}"]
    if recipes:
        average = total_grams / len(recipes)
        lines.append(f"  Средняя масса продуктов: {plain_amount(round(average, 1))}г")
    return "\n".join(lines) + "\n"
