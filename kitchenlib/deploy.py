# -*- coding: utf-8 -*-
"""Что программа видит при запуске: порт и файл базы приходят снаружи, не из образа."""

import os
from pathlib import Path


def runtime_view(base):
    return {
        "host": os.environ.get("HOST", "127.0.0.1"),
        "port": os.environ.get("PORT", "5000"),
        "database": os.environ.get("DATABASE_PATH", str(Path(base) / "recipes.db")),
        "secret_in_image": False,
    }
