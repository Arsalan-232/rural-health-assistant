"""Gramin Swasthya Sahayak — multilingual rural healthcare assistance (Flask)."""
import os
import re
import secrets
import sqlite3
from flask import Flask, jsonify, render_template, request, g, abort

import data
from triage import triage, nearest

DB_PATH = os.environ.get("RHA_DB", os.path.join(os.path.dirname(__file__), "appointments.db"))
PHONE_RE = re.compile(r"^[6-9]\d{9}$")


def create_app(db_path=None):
    app = Flask(__name__)
    app.config["DB_PATH"] = db_path or DB_PATH
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DB_PATH"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close(_):
        d = g.pop("db", None)
        if d:
            d.close()

    with sqlite3.connect(app.config["DB_PATH"]) as c:
        c.execute("""CREATE TABLE IF NOT EXISTS appointments(
            ref TEXT PRIMARY KEY, name TEXT, phone TEXT, village TEXT, lang TEXT,
            reason TEXT, slot TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP)""")

    @app.after_request
    def headers(r):
        r.headers["X-Content-Type-Options"] = "nosniff"
        if request.path.startswith("/api/") or request.path == "/":
            r.headers["Cache-Control"] = "no-store"
        else:
            r.headers["Cache-Control"] = "public, max-age=300"
        return r

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/config")
    def config():
        return jsonify(langs=data.LANGS, speech=data.SPEECH_CODES, ui=data.UI, symptoms=data.SYMPTOMS,
                       phrases=data.PHRASES, first_aid=data.FIRST_AID, numbers=data.EMERGENCY_NUMBERS,
                       villages=data.VILLAGES, kinds=data.KIND_LABEL,
                       facilitiesConfigured=bool(data.FACILITIES))

    @app.post("/api/triage")
    def triage_api():
        body = request.get_json(silent=True) or {}
        lang = body.get("lang", "en")
        if lang not in data.LANGS:
            return jsonify(error="bad lang"), 400
        try:
            res = triage(body.get("symptoms"), body.get("age", "adult"),
                         bool(body.get("pregnant")), body.get("days", 1))
        except ValueError as e:
            return jsonify(error=str(e)), 400
        cond = next((c for c in data.CONDITIONS if c["id"] == res["condition"]), data.GENERIC)
        if res["level"] == "emergency":
            name, advice = None, data.EMERGENCY_ADVICE[lang]
        else:
            name, advice = cond["name"][lang], cond["advice"][lang]
        extras = [data.UI["extra_" + r][lang] for r in res["reasons"]]
        return jsonify(level=res["level"], condition=name, advice=advice, extras=extras,
                       headline=data.UI["level_" + res["level"]][lang])

    @app.get("/api/facilities")
    def facilities():
        try:
            lat, lon = float(request.args["lat"]), float(request.args["lon"])
        except (KeyError, ValueError):
            return jsonify(error="lat and lon required"), 400
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return jsonify(error="out of range"), 400
        lang = request.args.get("lang", "en")
        if lang not in data.LANGS:
            lang = "en"
        rows = nearest(lat, lon)
        for r in rows:
            r["kind_label"] = data.KIND_LABEL[r["kind"]][lang]
        return jsonify(facilities=rows, sample_data=False, source="No facility records loaded; use official directories linked in Nearby Care.")

    @app.post("/api/appointments")
    def book():
        b = request.get_json(silent=True) or {}
        name = str(b.get("name", "")).strip()
        phone = re.sub(r"\D", "", str(b.get("phone", "")))
        reason = str(b.get("reason", "")).strip()
        village = str(b.get("village", "")).strip()
        lang = b.get("lang", "en")
        slot = b.get("slot", "morning")
        errors = {}
        if not 2 <= len(name) <= 80: errors["name"] = "invalid"
        if not PHONE_RE.match(phone): errors["phone"] = "invalid"
        if not 3 <= len(reason) <= 500: errors["reason"] = "invalid"
        if village not in {v["id"] for v in data.VILLAGES}: errors["village"] = "invalid"
        if lang not in data.LANGS: errors["lang"] = "invalid"
        if slot not in ("morning", "afternoon"): errors["slot"] = "invalid"
        if errors:
            return jsonify(errors=errors), 400
        ref = "GS-" + secrets.token_hex(3).upper()
        db().execute("INSERT INTO appointments(ref,name,phone,village,lang,reason,slot) VALUES(?,?,?,?,?,?,?)",
                     (ref, name, phone, village, lang, reason, slot))
        db().commit()
        return jsonify(ref=ref), 201

    @app.get("/api/appointments")
    def list_appointments():
        token = os.environ.get("ADMIN_TOKEN")
        if not token or not secrets.compare_digest(request.headers.get("X-Admin-Token", ""), token):
            abort(403)
        rows = db().execute("SELECT * FROM appointments ORDER BY created DESC").fetchall()
        return jsonify([dict(r) for r in rows])

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)))
