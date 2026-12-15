# -*- coding: utf-8 -*-
"""Настройки слоями: код, файл config.json, затем переменные окружения.

Пароль и секрет сессии сюда не пишутся.
"""

import json
import logging
import os
from pathlib import Path

DEFAULTS = {"language": "ru", "log_level": "INFO", "portions": 4}
LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


def config_path(base):
    override = os.environ.get("CONFIG_PATH")
    if override:
        return Path(override)
    return Path(base) / "config.json"


def load_config(base):
    result = dict(DEFAULTS)
    path = config_path(base)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
        if isinstance(data, dict):
            for key in DEFAULTS:
                if key in data:
                    result[key] = data[key]
    if os.environ.get("RECIPE_LANG") in ("ru", "en"):
        result["language"] = os.environ["RECIPE_LANG"]
    if os.environ.get("RECIPE_LOG") in LEVELS:
        result["log_level"] = os.environ["RECIPE_LOG"]
    if result["language"] not in ("ru", "en"):
        result["language"] = "ru"
    if result["log_level"] not in LEVELS:
        result["log_level"] = "INFO"
    try:
        result["portions"] = max(1, int(result["portions"]))
    except (TypeError, ValueError):
        result["portions"] = 4
    return result


def save_config(base, config):
    path = config_path(base)
    path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def apply_log_level(level):
    if level not in LEVELS:
        level = "INFO"
    logging.getLogger("kitchen").setLevel(level)
    logging.getLogger().setLevel(level)
    for handler in logging.getLogger().handlers:
        handler.setLevel(level)
