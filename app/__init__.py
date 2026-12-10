"""StockLite – mini raktárkészlet-kezelő alkalmazás."""
import os
import sqlite3

from flask import Flask, g, jsonify, render_template, request

__version__ = os.environ.get("APP_VERSION", "dev")


def create_app(db_path=None):
    app = Flask(__name__)
    app.config["DB_PATH"] = db_path or os.environ.get("DB_PATH", "stocklite.db")

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DB_PATH"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    with app.app_context():
        db = get_db()
        db.execute(
            """CREATE TABLE IF NOT EXISTS products (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   sku TEXT UNIQUE NOT NULL,
                   name TEXT NOT NULL,
                   quantity INTEGER NOT NULL DEFAULT 0,
                   min_quantity INTEGER NOT NULL DEFAULT 0
               )"""
        )
        db.commit()

    def to_dict(row):
        d = dict(row)
        d["low_stock"] = d["quantity"] < d["min_quantity"]
        return d

    def error(msg, code):
        return jsonify({"error": msg}), code

    # ---------- Üzemeltetési végpontok ----------
    @app.get("/health")
    def health():
        get_db().execute("SELECT 1")
        return jsonify({"status": "ok", "version": __version__})

    # ---------- Webes felület ----------
    @app.get("/")
    def index():
        return render_template("index.html", version=__version__)

    # ---------- Üzleti API ----------
    @app.get("/api/products")
    def list_products():
        rows = get_db().execute("SELECT * FROM products ORDER BY name").fetchall()
        items = [to_dict(r) for r in rows]
        if request.args.get("low_stock") == "true":
            items = [i for i in items if i["low_stock"]]
        return jsonify(items)

    @app.post("/api/products")
    def create_product():
        data = request.get_json(silent=True) or {}
        sku, name = str(data.get("sku", "")).strip(), str(data.get("name", "")).strip()
        try:
            qty = int(data.get("quantity", 0))
            min_qty = int(data.get("min_quantity", 0))
        except (TypeError, ValueError):
            return error("quantity és min_quantity egész szám legyen", 400)
        if not sku or not name:
            return error("sku és name kötelező", 400)
        if qty < 0 or min_qty < 0:
            return error("a mennyiség nem lehet negatív", 400)
        db = get_db()
        try:
            cur = db.execute(
                "INSERT INTO products (sku, name, quantity, min_quantity) VALUES (?, ?, ?, ?)",
                (sku, name, qty, min_qty),
            )
            db.commit()
        except sqlite3.IntegrityError:
            return error(f"a(z) {sku} cikkszám már létezik", 409)
        row = db.execute("SELECT * FROM products WHERE id = ?", (cur.lastrowid,)).fetchone()
        return jsonify(to_dict(row)), 201

    @app.get("/api/products/<int:pid>")
    def get_product(pid):
        row = get_db().execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
        return jsonify(to_dict(row)) if row else error("nincs ilyen termék", 404)

    @app.post("/api/products/<int:pid>/movements")
    def stock_movement(pid):
        """Készletmozgás: pozitív delta = bevételezés, negatív = kiadás."""
        data = request.get_json(silent=True) or {}
        try:
            delta = int(data.get("delta"))
        except (TypeError, ValueError):
            return error("delta egész szám legyen", 400)
        if delta == 0:
            return error("delta nem lehet 0", 400)
        db = get_db()
        row = db.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
        if not row:
            return error("nincs ilyen termék", 404)
        new_qty = row["quantity"] + delta
        if new_qty < 0:
            return error(f"nincs elég készlet (elérhető: {row['quantity']})", 409)
        db.execute("UPDATE products SET quantity = ? WHERE id = ?", (new_qty, pid))
        db.commit()
        row = db.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
        return jsonify(to_dict(row))

    @app.delete("/api/products/<int:pid>")
    def delete_product(pid):
        db = get_db()
        cur = db.execute("DELETE FROM products WHERE id = ?", (pid,))
        db.commit()
        return ("", 204) if cur.rowcount else error("nincs ilyen termék", 404)

    return app
