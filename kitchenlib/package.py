# -*- coding: utf-8 -*-
"""Сборка zip-дистрибутива: программа, библиотека, шаблоны, Docker и установщик."""

import zipfile
from io import BytesIO
from pathlib import Path

FILES = (
    "app.py", "requirements.txt", "README.md", "Dockerfile", "docker-compose.yml",
    ".dockerignore", "Установщик.bat", "install.ps1",
)
DIRS = ("kitchenlib", "templates", "static")
SKIP_DIRS = {"__pycache__", ".venv", "venv", "logs", "dist"}


def build_zip_bytes(root):
    root = Path(root)
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in FILES:
            path = root / name
            if path.is_file():
                archive.write(path, name)
        for folder in DIRS:
            base = root / folder
            if not base.is_dir():
                continue
            for path in base.rglob("*"):
                if not path.is_file() or SKIP_DIRS.intersection(path.parts):
                    continue
                archive.write(path, path.relative_to(root).as_posix())
    return buffer.getvalue()
