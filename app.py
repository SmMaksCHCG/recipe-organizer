# -*- coding: utf-8 -*-
"""Веб-органайзер рецептов: регистрация, SQLite, список покупок."""

import inspect
import logging
import os
import pkgutil
import re
import sqlite3
from datetime import datetime
from functools import wraps
from io import BytesIO
from pathlib import Path

from flask import (
    Flask, Response, g, jsonify, redirect, render_template, request, send_file, session, url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from kitchenlib.config import LEVELS, apply_log_level, load_config, save_config
from kitchenlib.deploy import runtime_view
from kitchenlib.legacy import parse_legacy
from kitchenlib.office import excel_bytes, word_bytes
from kitchenlib.package import build_zip_bytes
from kitchenlib.printing import render_report
from kitchenlib.qty import plain_amount
from kitchenlib.serialize import to_pickle, to_xml

HERE = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("DATABASE_PATH", HERE / "recipes.db"))
LOG_PATH = HERE / "logs" / "app.log"

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
NAME_RE = re.compile(r"^[A-Za-zА-Яа-яЁё][A-Za-zА-Яа-яЁё \-]{1,40}$")
UNIT_RE = re.compile(r"^[A-Za-zА-Яа-яЁё.]{1,12}$")
UNITS = ["г", "кг", "мл", "л", "шт", "ч.л.", "ст.л.", "стакан", "щепотка"]

STARTERS = [
    ("Борщ", 4, "Свеклу и морковь натереть, лук обжарить. Картофель сварить, добавить овощи и томат.",
     [("Свекла", 300, "г"), ("Капуста", 300, "г"), ("Картофель", 400, "г"), ("Лук", 100, "г"), ("Морковь", 100, "г")]),
    ("Оливье", 6, "Овощи и яйца отварить, нарезать, смешать с горошком и майонезом.",
     [("Картофель", 400, "г"), ("Морковь", 200, "г"), ("Яйцо", 4, "шт"), ("Горошек", 200, "г")]),
    ("Сырники", 2, "Творог смешать с яйцом и мукой, обжарить.",
     [("Творог", 400, "г"), ("Яйцо", 1, "шт"), ("Мука", 40, "г"), ("Сахар", 30, "г")]),
]

TEXT = {
    "ru": {
        "brand": "Кухня", "tag": "Книга рецептов", "login": "Войти", "register": "Регистрация",
        "logout": "Выйти", "recipes": "Рецепты", "shop": "Покупки", "new": "Новый рецепт",
        "hero": "Свои блюда, свои порции, один список покупок.",
        "lead": "Запишите рецепт, пересчитайте продукты на нужное число порций и соберите закупку без повторов.",
        "open": "Открыть книгу", "email": "Почта", "password": "Пароль", "name": "Имя",
        "title": "Название", "portions": "Порции", "steps": "Как готовить", "save": "Сохранить",
        "delete": "Удалить", "back": "К списку", "empty": "Пока нет рецептов.", "seed": "Добавить три примера",
        "search": "Найти блюдо", "lang": "English",
        "print": "Печать", "journal": "Журнал", "settings": "Настройки", "docs": "Документация",
        "dist": "Сборка", "product": "Продукт", "qty": "Сколько",
        "journal_note": "Последние строки журнала приложения.",
        "settings_note": "Файл config.json. Язык и уровень журнала можно перекрыть переменными RECIPE_LANG и RECIPE_LOG.",
        "language": "Язык", "log_level": "Уровень журнала", "default_portions": "Порций в новом рецепте",
        "legacy": "Вставить продукты одной строкой",
    },
    "en": {
        "brand": "Kitchen", "tag": "Recipe book", "login": "Sign in", "register": "Create account",
        "logout": "Sign out", "recipes": "Recipes", "shop": "Shopping", "new": "New recipe",
        "hero": "Your dishes, your portions, one shopping list.",
        "lead": "Write a recipe, scale the ingredients and merge the shopping list.",
        "open": "Open the book", "email": "Email", "password": "Password", "name": "Name",
        "title": "Title", "portions": "Portions", "steps": "Method", "save": "Save",
        "delete": "Delete", "back": "Back", "empty": "No recipes yet.", "seed": "Add three examples",
        "search": "Find a dish", "lang": "Русский",
        "print": "Print", "journal": "Log", "settings": "Settings", "docs": "Docs",
        "dist": "Package", "product": "Product", "qty": "Amount",
        "journal_note": "Latest lines of the application log.",
        "settings_note": "File config.json. RECIPE_LANG and RECIPE_LOG override the file.",
        "language": "Language", "log_level": "Log level", "default_portions": "Portions for a new recipe",
        "legacy": "Paste ingredients in one line",
    },
}


def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-kitchen-key")
    app.config["KITCHEN"] = load_config(HERE)
    app.json.ensure_ascii = False
    app.jinja_env.filters["plain"] = plain_amount
    LOG_PATH.parent.mkdir(exist_ok=True)
    logging.basicConfig(
        filename=LOG_PATH,
        level=getattr(logging, app.config["KITCHEN"]["log_level"], logging.INFO),
        format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8",
    )
    apply_log_level(app.config["KITCHEN"]["log_level"])
    log = logging.getLogger("kitchen")

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(DB_PATH)
            g.db.row_factory = sqlite3.Row
            g.db.create_function(
                "fold", 1, lambda value: value.casefold() if isinstance(value, str) else ""
            )
        return g.db

    def init_db():
        conn = sqlite3.connect(DB_PATH)
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS recipes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id),
                title TEXT NOT NULL,
                portions INTEGER NOT NULL,
                steps TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ingredients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                amount REAL NOT NULL,
                unit TEXT NOT NULL
            );
            """
        )
        conn.commit()
        conn.close()

    init_db()

    @app.teardown_appcontext
    def close_db(_exc):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    def lang():
        return session.get("lang", app.config["KITCHEN"]["language"])

    def t(key):
        return TEXT[lang()][key]

    @app.context_processor
    def inject():
        return {
            "t": t,
            "lang": lang(),
            "default_portions": app.config["KITCHEN"]["portions"],
        }

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped

    def parse_ingredients(raw_names, raw_amounts, raw_units):
        items = []
        errors = []
        for name, amount, unit in zip(raw_names, raw_amounts, raw_units):
            name, unit = name.strip(), unit.strip()
            if not name and not amount:
                continue
            if NAME_RE.fullmatch(name) is None:
                errors.append(f"Продукт «{name}»: только буквы, пробел и дефис.")
            if UNIT_RE.fullmatch(unit) is None or unit not in UNITS:
                errors.append(f"Единица «{unit}» не из списка.")
            try:
                value = float(amount.replace(",", "."))
                if value <= 0:
                    raise ValueError
            except ValueError:
                errors.append(f"Количество «{name}» должно быть больше нуля.")
                value = 0
            items.append((name, value, unit))
        if not items:
            errors.append("Нужен хотя бы один продукт.")
        return items, errors

    @app.route("/lang/<code>")
    def set_lang(code):
        if code in TEXT:
            session["lang"] = code
        return redirect(request.referrer or url_for("index"))

    @app.route("/")
    def index():
        if session.get("user_id"):
            return redirect(url_for("recipes"))
        return render_template("index.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            name = request.form.get("name", "").strip()
            password = request.form.get("password", "")
            errors = []
            if EMAIL_RE.fullmatch(email) is None:
                errors.append("Почта выглядит некорректно.")
            if NAME_RE.fullmatch(name) is None:
                errors.append("Имя: буквы, от 2 до 40 знаков.")
            if len(password) < 6:
                errors.append("Пароль не короче 6 знаков.")
            if not errors and db().execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone():
                errors.append("Такая почта уже зарегистрирована.")
            if errors:
                return render_template("register.html", errors=errors, email=email, name=name)
            now = datetime.now().isoformat(timespec="seconds")
            db().execute(
                "INSERT INTO users (email, name, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (email, name, generate_password_hash(password), now),
            )
            db().commit()
            user = db().execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
            session["user_id"] = user["id"]
            session["user_name"] = name
            log.info("register user_id=%s", user["id"])
            return redirect(url_for("recipes"))
        return render_template("register.html", errors=[], email="", name="")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            user = db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if user is None or not check_password_hash(user["password_hash"], password):
                log.warning("failed login email=%s", email)
                return render_template("login.html", error="Почта или пароль не совпали.", email=email)
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            log.info("login user_id=%s", user["id"])
            return redirect(url_for("recipes"))
        return render_template("login.html", error="", email="")

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("index"))

    def own_recipes(query=""):
        sql = "SELECT * FROM recipes WHERE user_id = ?"
        args = [session["user_id"]]
        if query:
            sql += " AND fold(title) LIKE ?"
            args.append(f"%{query.casefold()}%")
        sql += " ORDER BY title"
        return db().execute(sql, args).fetchall()

    def ingredients_of(recipe_id):
        return db().execute(
            "SELECT * FROM ingredients WHERE recipe_id = ? ORDER BY id", (recipe_id,)
        ).fetchall()

    @app.route("/recipes")
    @login_required
    def recipes():
        query = request.args.get("q", "").strip()
        return render_template("recipes.html", recipes=own_recipes(query), query=query)

    @app.route("/recipes/new", methods=["GET", "POST"])
    @login_required
    def recipe_new():
        if request.method == "POST":
            return save_recipe(None)
        return render_template("form.html", recipe=None, ingredients=[], errors=[], units=UNITS)

    @app.route("/recipes/<int:recipe_id>", methods=["GET", "POST"])
    @login_required
    def recipe_edit(recipe_id):
        recipe = db().execute(
            "SELECT * FROM recipes WHERE id = ? AND user_id = ?", (recipe_id, session["user_id"])
        ).fetchone()
        if recipe is None:
            return redirect(url_for("recipes"))
        if request.method == "POST":
            return save_recipe(recipe_id)
        return render_template("form.html", recipe=recipe, ingredients=ingredients_of(recipe_id), errors=[], units=UNITS)

    def save_recipe(recipe_id):
        title = request.form.get("title", "").strip()
        steps = request.form.get("steps", "").strip()
        try:
            portions = int(request.form.get("portions", "0"))
        except ValueError:
            portions = 0
        names = request.form.getlist("iname")
        amounts = request.form.getlist("iamount")
        units = request.form.getlist("iunit")
        extra, legacy_errors = parse_legacy(request.form.get("legacy", ""))
        for name, amount, unit in extra:
            names.append(name)
            amounts.append(str(amount))
            units.append(unit)
        items, errors = parse_ingredients(names, amounts, units)
        errors = legacy_errors + errors
        if NAME_RE.fullmatch(title) is None:
            errors.insert(0, "Название: буквы, пробел и дефис, от 2 знаков.")
        if portions <= 0:
            errors.append("Порций должно быть больше нуля.")
        if errors:
            flash_recipe = {"title": title, "portions": portions or 1, "steps": steps}
            return render_template("form.html", recipe=flash_recipe, ingredients=[
                {"name": n, "amount": a, "unit": u} for n, a, u in items
            ], errors=errors, units=UNITS)
        now = datetime.now().isoformat(timespec="seconds")
        if recipe_id is None:
            cur = db().execute(
                "INSERT INTO recipes (user_id, title, portions, steps, created_at) VALUES (?, ?, ?, ?, ?)",
                (session["user_id"], title, portions, steps, now),
            )
            recipe_id = cur.lastrowid
            log.info("recipe created id=%s user=%s", recipe_id, session["user_id"])
        else:
            db().execute(
                "UPDATE recipes SET title = ?, portions = ?, steps = ? WHERE id = ? AND user_id = ?",
                (title, portions, steps, recipe_id, session["user_id"]),
            )
            db().execute("DELETE FROM ingredients WHERE recipe_id = ?", (recipe_id,))
        db().executemany(
            "INSERT INTO ingredients (recipe_id, name, amount, unit) VALUES (?, ?, ?, ?)",
            [(recipe_id, n, a, u) for n, a, u in items],
        )
        db().commit()
        return redirect(url_for("recipes"))

    @app.post("/recipes/<int:recipe_id>/delete")
    @login_required
    def recipe_delete(recipe_id):
        db().execute("DELETE FROM ingredients WHERE recipe_id = ?", (recipe_id,))
        db().execute("DELETE FROM recipes WHERE id = ? AND user_id = ?", (recipe_id, session["user_id"]))
        db().commit()
        log.info("recipe deleted id=%s", recipe_id)
        return redirect(url_for("recipes"))

    @app.post("/seed")
    @login_required
    def seed():
        now = datetime.now().isoformat(timespec="seconds")
        for title, portions, steps, items in STARTERS:
            cur = db().execute(
                "INSERT INTO recipes (user_id, title, portions, steps, created_at) VALUES (?, ?, ?, ?, ?)",
                (session["user_id"], title, portions, steps, now),
            )
            db().executemany(
                "INSERT INTO ingredients (recipe_id, name, amount, unit) VALUES (?, ?, ?, ?)",
                [(cur.lastrowid, n, a, u) for n, a, u in items],
            )
        db().commit()
        return redirect(url_for("recipes"))

    @app.route("/shop")
    @login_required
    def shop():
        rows = db().execute(
            """
            SELECT i.name, i.unit, SUM(i.amount) AS amount
            FROM ingredients i JOIN recipes r ON r.id = i.recipe_id
            WHERE r.user_id = ?
            GROUP BY i.name, i.unit
            ORDER BY i.name
            """,
            (session["user_id"],),
        ).fetchall()
        return render_template("shop.html", rows=rows)

    def snapshot():
        recipes = []
        for recipe in own_recipes():
            recipes.append({
                "title": recipe["title"],
                "portions": recipe["portions"],
                "steps": recipe["steps"],
                "ingredients": [
                    {"name": i["name"], "amount": i["amount"], "unit": i["unit"]}
                    for i in ingredients_of(recipe["id"])
                ],
            })
        rows = db().execute(
            """
            SELECT i.name, i.unit, SUM(i.amount) AS amount
            FROM ingredients i JOIN recipes r ON r.id = i.recipe_id
            WHERE r.user_id = ?
            GROUP BY i.name, i.unit
            ORDER BY i.name
            """,
            (session["user_id"],),
        ).fetchall()
        shop = [{"name": row["name"], "amount": row["amount"], "unit": row["unit"]} for row in rows]
        return recipes, shop

    def download(payload, name, mimetype):
        return send_file(BytesIO(payload), as_attachment=True, download_name=name, mimetype=mimetype)

    @app.route("/export.json")
    @login_required
    def export_json():
        recipes, _shop = snapshot()
        log.info("json export user=%s count=%s", session["user_id"], len(recipes))
        return jsonify(recipes)

    @app.route("/export.xlsx")
    @login_required
    def export_excel():
        recipes, _shop = snapshot()
        log.info("excel export user=%s count=%s", session["user_id"], len(recipes))
        return download(
            excel_bytes(recipes), "recipes.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    @app.route("/export.docx")
    @login_required
    def export_word():
        recipes, shop = snapshot()
        log.info("word export user=%s count=%s", session["user_id"], len(recipes))
        return download(
            word_bytes(recipes, shop), "recipes.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

    @app.route("/export.xml")
    @login_required
    def export_xml():
        recipes, _shop = snapshot()
        log.info("xml export user=%s count=%s", session["user_id"], len(recipes))
        return Response(
            to_xml(recipes), mimetype="application/xml",
            headers={"Content-Disposition": "attachment; filename=recipes.xml"},
        )

    @app.route("/export.pickle")
    @login_required
    def export_pickle():
        recipes, _shop = snapshot()
        log.info("pickle export user=%s count=%s", session["user_id"], len(recipes))
        return download(to_pickle(recipes), "recipes.pickle", "application/octet-stream")

    @app.route("/print")
    @login_required
    def print_view():
        recipes, shop = snapshot()
        return render_template(
            "print.html", recipes=recipes, rows=shop, report=render_report(recipes, shop)
        )

    @app.route("/journal")
    @login_required
    def journal():
        if LOG_PATH.exists():
            lines = LOG_PATH.read_text(encoding="utf-8", errors="replace").splitlines()
            text = "\n".join(lines[-80:])
        else:
            text = ""
        return render_template("journal.html", text=text or "Журнал пока пуст.")

    @app.route("/settings", methods=["GET", "POST"])
    @login_required
    def settings():
        cfg = dict(app.config["KITCHEN"])
        if request.method == "POST":
            language = request.form.get("language", "ru")
            level = request.form.get("log_level", "INFO")
            try:
                portions = max(1, int(request.form.get("portions", "4")))
            except ValueError:
                portions = 4
            cfg["language"] = language if language in ("ru", "en") else "ru"
            cfg["log_level"] = level if level in LEVELS else "INFO"
            cfg["portions"] = portions
            save_config(HERE, cfg)
            app.config["KITCHEN"] = cfg
            session["lang"] = cfg["language"]
            apply_log_level(cfg["log_level"])
            log.info("settings saved user=%s", session["user_id"])
            return redirect(url_for("settings"))
        return render_template("settings.html", cfg=cfg, levels=LEVELS)

    @app.route("/docs")
    @login_required
    def docs():
        modules = []
        for module in pkgutil.iter_modules(__import__("kitchenlib").__path__):
            loaded = __import__(f"kitchenlib.{module.name}", fromlist=["*"])
            modules.append({"name": module.name, "doc": inspect.getdoc(loaded) or ""})
        return render_template("docs.html", modules=modules, runtime=runtime_view(HERE))

    @app.route("/dist.zip")
    @login_required
    def export_dist():
        log.info("dist export user=%s", session["user_id"])
        return download(build_zip_bytes(HERE), "Kitchen-src.zip", "application/zip")

    return app


app = create_app()

if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
    )
