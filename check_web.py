# -*- coding: utf-8 -*-
import io
import os
import pickle
import zipfile
from pathlib import Path

from openpyxl import load_workbook

os.environ["DATABASE_PATH"] = str(Path(__file__).with_name("test.db"))
os.environ["CONFIG_PATH"] = str(Path(__file__).with_name("test_config.json"))
db = Path(os.environ["DATABASE_PATH"])
cfg = Path(os.environ["CONFIG_PATH"])
if db.exists():
    db.unlink()
if cfg.exists():
    cfg.unlink()

import app as kitchen

client = kitchen.app.test_client()
page = client.get("/")
assert page.status_code == 200
page = client.post("/register", data={"name": "Максим", "email": "max@example.com", "password": "secret1"}, follow_redirects=True)
assert "Борщ" not in page.get_data(as_text=True)
client.post("/seed", follow_redirects=True)
shop = client.get("/shop").get_data(as_text=True)
assert "Свекла" in shop and "Картофель" in shop
assert "300г" in shop and "Единица" not in shop and "3.0" not in shop
for query in ("борщ", "БОРЩ", "боРщ"):
    found = client.get("/recipes?q=" + query).get_data(as_text=True)
    assert "Борщ" in found, query
exported = client.get("/export.json").get_data(as_text=True)
assert "Оливье" in exported
recipes_page = client.get("/recipes").get_data(as_text=True)
assert "Excel" in recipes_page and "Word" in recipes_page and "/print" in recipes_page
xlsx = client.get("/export.xlsx")
assert xlsx.status_code == 200 and xlsx.data[:2] == b"PK"
cells = [cell.value for row in load_workbook(io.BytesIO(xlsx.data)).active.iter_rows() for cell in row]
assert "Свекла" in cells and "300г" in cells
docx = client.get("/export.docx")
assert docx.data[:2] == b"PK"
document = zipfile.ZipFile(io.BytesIO(docx.data)).read("word/document.xml").decode("utf-8")
assert "Свекла" in document and "300г" in document
xml = client.get("/export.xml").get_data(as_text=True)
assert "<recipe" in xml and "Свекла" in xml
packed = pickle.loads(client.get("/export.pickle").data)
assert any(item["title"] == "Борщ" for item in packed)
printed = client.get("/print").get_data(as_text=True)
assert "300г" in printed and "window.print" in printed and "Единица" not in printed
docs = client.get("/docs").get_data(as_text=True)
assert "kitchenlib.office" in docs and "Установщик.bat" in docs
bundle = zipfile.ZipFile(io.BytesIO(client.get("/dist.zip").data))
assert "Установщик.bat" in bundle.namelist() and "Dockerfile" in bundle.namelist()
assert "kitchenlib/office.py" in bundle.namelist()
journal = client.get("/journal").get_data(as_text=True)
assert "excel export" in journal
made = client.post("/recipes/new", data={
    "title": "Каша", "portions": "2", "steps": "Сварить",
    "iname": "", "iamount": "", "iunit": "г", "legacy": "Гречка 80 г, Соль 3 г",
}, follow_redirects=True)
assert made.status_code == 200 and "Каша" in made.get_data(as_text=True)
again = client.get("/shop").get_data(as_text=True)
assert "80г" in again and "3г" in again
settings = client.get("/settings").get_data(as_text=True)
assert "RECIPE_LANG" in settings
bad = client.post("/login", data={"email": "max@example.com", "password": "nope"}).get_data(as_text=True)
assert "не совпали" in bad
print("web ok")
