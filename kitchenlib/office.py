# -*- coding: utf-8 -*-
"""Выгрузка книги в Excel и Word. Сторонние библиотеки: openpyxl и python-docx."""

from io import BytesIO

from docx import Document
from docx.shared import Pt
from openpyxl import Workbook
from openpyxl.styles import Border, Font, Side
from openpyxl.utils import get_column_letter

from kitchenlib.qty import qty_label


def excel_bytes(recipes):
    """Книга рецептов: жирный заголовок, границы, закреплённая первая строка."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Рецепты"
    sheet.append(["Рецепт", "Порции", "Продукт", "Сколько", "Как готовить"])
    for recipe in recipes:
        items = recipe["ingredients"] or [None]
        for item in items:
            sheet.append([
                recipe["title"],
                recipe["portions"],
                "" if item is None else item["name"],
                "" if item is None else qty_label(item["amount"], item["unit"]),
                recipe["steps"],
            ])
    thin = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for row in sheet.iter_rows(min_row=1, max_row=sheet.max_row, max_col=5):
        for cell in row:
            cell.border = thin
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:E{sheet.max_row}"
    for index, width in enumerate((22, 12, 22, 14, 48), 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def word_bytes(recipes, shop):
    """Документ: список покупок одной колонкой «3г» и выбранные рецепты."""
    document = Document()
    document.add_heading("Кухня. Книга рецептов", 0)
    document.add_heading("Список покупок", 1)
    table = document.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    table.rows[0].cells[0].text = "Продукт"
    table.rows[0].cells[1].text = "Сколько"
    for row in shop:
        cells = table.add_row().cells
        cells[0].text = row["name"]
        cells[1].text = qty_label(row["amount"], row["unit"])
    if not shop:
        cells = table.add_row().cells
        cells[0].text = "Пока пусто"
    for recipe in recipes:
        document.add_heading(recipe["title"], 1)
        portion = document.add_paragraph(f"Порций: {recipe['portions']}")
        for run in portion.runs:
            run.font.size = Pt(12)
        for item in recipe["ingredients"]:
            document.add_paragraph(
                f"{item['name']} — {qty_label(item['amount'], item['unit'])}",
                style="List Bullet",
            )
        steps = document.add_paragraph(recipe["steps"] or "Шаги не записаны.")
        for run in steps.runs:
            run.font.size = Pt(12)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()
