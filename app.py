"""Gramin Swasthya Sahayak — multilingual rural healthcare assistance (Flask)."""
import os
import re
import secrets
import sqlite3
import threading
import time
import json
import urllib.error
import urllib.parse
import urllib.request
from flask import Flask, jsonify, render_template, request, g, abort

import data
from triage import triage, nearest

DB_PATH = os.environ.get("RHA_DB", os.path.join(os.path.dirname(__file__), "appointments.db"))
PHONE_RE = re.compile(r"^[6-9]\d{9}$")

# Per-worker caches reduce load on public community services.
_GEOCODE_LOCK = threading.Lock()
_GEOCODE_CACHE = {}
_GEOCODE_LAST = [0.0]
_FACILITY_LOCK = threading.Lock()
_FACILITY_CACHE = {}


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

    @app.post("/api/gemini-suggestion")
    def gemini_suggestion():
        """Optional, consent-based general information; deterministic triage remains authoritative."""
        body = request.get_json(silent=True) or {}
        lang = body.get("lang", "en")
        if lang not in data.LANGS:
            return jsonify(error="bad lang"), 400
        try:
            res = triage(body.get("symptoms"), body.get("age", "adult"),
                         bool(body.get("pregnant", False)), body.get("days", 1))
        except ValueError as e:
            return jsonify(error=str(e)), 400

        # Never send red-flag cases to the generative model.
        if res["level"] == "emergency":
            return jsonify(error="Emergency guidance must be followed; AI suggestions are disabled."), 409

        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            return jsonify(error="AI suggestions are not configured. Follow the symptom-checker guidance."), 503

        model = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash").strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", model):
            return jsonify(error="AI suggestions are temporarily unavailable."), 503

        selected = {s["id"]: s["t"][lang] for s in data.SYMPTOMS}
        symptom_names = [selected[s] for s in body["symptoms"]]
        age_names = {
            "infant": {"en": "baby under 2", "hi": "2 साल से कम का शिशु", "ta": "2 வயதுக்குக் குறைவான குழந்தை", "te": "2 ఏళ్లలోపు శిశువు"},
            "child": {"en": "child aged 2–12", "hi": "2–12 साल का बच्चा", "ta": "2–12 வயது குழந்தை", "te": "2–12 ఏళ్ల పిల్లవాడు"},
            "adult": {"en": "adult", "hi": "वयस्क", "ta": "வயது வந்தவர்", "te": "పెద్దవారు"},
            "elder": {"en": "older adult aged 60+", "hi": "60 वर्ष से अधिक आयु का व्यक्ति", "ta": "60 வயதுக்கு மேற்பட்டவர்", "te": "60 ఏళ్లు పైబడిన వ్యక్తి"},
        }
        level_names = {
            "self_care": "general care and monitoring",
            "clinic": "contact a health worker for a check-up",
            "urgent": "seek care at a health centre today",
        }
        language_names = {"en": "English", "hi": "Hindi", "ta": "Tamil", "te": "Telugu"}
        prompt = (
            "You provide careful, practical public-health education, not medical diagnosis. "
            "Write a useful explanation of about 150-220 words in simple, accessible language. "
            "Do not identify, name, or guess a disease; explain only what the selected symptoms "
            "can generally mean and why symptoms alone cannot establish a cause. Do not prescribe "
            "medicines, recommend dosages, or claim certainty. Do not recommend delaying professional care. "
            "Respect the stated care level exactly and never reduce urgency. "
            "Use these four clearly labelled sections, with 2-3 concise bullet points under each: "
            "1. Understanding these symptoms: explain the symptom pattern in general terms and mention "
            "that several causes are possible without listing or guessing diagnoses. "
            "2. Safe steps for now: give only low-risk supportive measures relevant to the symptoms; "
            "avoid specific treatment instructions when uncertain. "
            "3. What to avoid: mention relevant actions that could worsen symptoms or delay care. "
            "4. When to get help: explain when to contact a qualified health worker and repeat the "
            "existing care level clearly. Include urgent warning signs only when relevant; never "
            "contradict the rule-based guidance. If information is insufficient, say so plainly. "
            f"Respond only in {language_names[lang]}.\n"
            f"Age group: {age_names[body.get('age', 'adult')][lang]}. "
            f"Selected symptoms: {', '.join(symptom_names)}. "
            f"Duration in days: {max(0, min(int(body.get('days', 1)), 365))}. "
            f"Existing rule-based care level: {level_names[res['level']]}. "
            "This is general information only and must not replace a clinician."
        )
        payload = json.dumps({
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": 650},
        }).encode("utf-8")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(model, safe='')}:generateContent"
        req = urllib.request.Request(
            url, data=payload,
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
            method="POST",
        )
        # Two short attempts fit within Render/Gunicorn's usual worker window.
        # Do not retry 429: quota/rate-limit rejection will not improve with an immediate repeat.
        # Retry only transient transport/provider failures.
        retryable_http_statuses = {408, 500, 502, 503, 504}
        last_failure = "unknown"
        for attempt in range(2):
            started = time.monotonic()
            try:
                with urllib.request.urlopen(req, timeout=11) as response:
                    result = json.loads(response.read().decode("utf-8"))
                suggestion = result["candidates"][0]["content"]["parts"][0]["text"].strip()
                if not suggestion:
                    raise ValueError("empty model response")
                app.logger.info("Gemini suggestion completed in %.2fs (attempt %s)",
                                time.monotonic() - started, attempt + 1)
                return jsonify(suggestion=suggestion[:1800], source="Gemini")
            except urllib.error.HTTPError as e:
                try:
                    error_body = json.loads(e.read().decode("utf-8"))
                    provider_error = error_body.get("error", {})
                    provider_message = str(provider_error.get("message", "No provider message"))[:240]
                    provider_status = str(provider_error.get("status", "unknown"))[:60]
                except (ValueError, TypeError, AttributeError):
                    provider_message, provider_status = "Non-JSON provider response", "unknown"
                last_failure = f"HTTP {e.code} ({provider_status})"
                app.logger.warning("Gemini API HTTP error: http=%s status=%s message=%s attempt=%s elapsed=%.2fs",
                                   e.code, provider_status, provider_message, attempt + 1,
                                   time.monotonic() - started)
                if e.code not in retryable_http_statuses or attempt == 1:
                    break
            except (urllib.error.URLError, TimeoutError) as e:
                last_failure = type(e).__name__
                app.logger.warning("Gemini connection/timeout failure: %s attempt=%s elapsed=%.2fs",
                                   last_failure, attempt + 1, time.monotonic() - started)
                if attempt == 1:
                    break
            except (ValueError, KeyError, IndexError, TypeError) as e:
                app.logger.warning("Gemini response could not be parsed: %s", type(e).__name__)
                last_failure = type(e).__name__
                break

            # Small bounded backoff: no long sleep and no unbounded retry loop.
            time.sleep(0.8)

        app.logger.warning("Gemini suggestion unavailable after bounded attempts: %s", last_failure)
        return jsonify(error="Gemini is temporarily slow or unavailable. Please try again shortly; follow the symptom-checker guidance in the meantime."), 503

    @app.get("/api/geocode")
    def geocode():
        """Resolve a patient-entered Indian place with a cache and Nominatim rate limit."""
        import json
        import urllib.error
        import urllib.parse
        import urllib.request

        place = str(request.args.get("q", "")).strip()
        if not 3 <= len(place) <= 160:
            return jsonify(error="Enter at least 3 characters for village, district or state."), 400
        cache_key = place.casefold()
        now = time.time()
        with _GEOCODE_LOCK:
            cached = _GEOCODE_CACHE.get(cache_key)
            if cached and now - cached[0] < 86400:
                return jsonify(cached[1])
            wait = max(0.0, 1.1 - (now - _GEOCODE_LAST[0]))
            if wait:
                time.sleep(wait)
            _GEOCODE_LAST[0] = time.time()

        params = urllib.parse.urlencode({"q": place + ", India", "format": "jsonv2", "limit": 1, "addressdetails": 1, "countrycodes": "in"})
        req = urllib.request.Request("https://nominatim.openstreetmap.org/search?" + params, headers={"User-Agent": "GraminSwasthyaSahayak/1.0 (public-interest rural healthcare discovery)", "Accept-Language": "en"})
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                results = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError):
            return jsonify(error="Place search is temporarily unavailable. Try GPS or enter a more specific village and district."), 503
        if not results:
            return jsonify(error="Place not found. Add the district and state, or use GPS."), 404
        item = results[0]
        result = {"lat": float(item["lat"]), "lon": float(item["lon"]), "label": str(item.get("display_name", place))[:300], "source": "OpenStreetMap Nominatim geocoding"}
        with _GEOCODE_LOCK:
            _GEOCODE_CACHE[cache_key] = (time.time(), result)
        return jsonify(result)

    @app.get("/api/facilities")
    def facilities():
        """Find nearby community-mapped health places; these are not government-verified."""
        import json
        import math
        import urllib.error
        import urllib.request

        try:
            lat, lon = float(request.args["lat"]), float(request.args["lon"])
        except (KeyError, ValueError):
            return jsonify(error="lat and lon required"), 400
        if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
            return jsonify(error="out of range"), 400

        cache_key = (round(lat, 3), round(lon, 3))
        with _FACILITY_LOCK:
            cached = _FACILITY_CACHE.get(cache_key)
            if cached and time.time() - cached[0] < 300:
                return jsonify(cached[1])

        query = f"""[out:json][timeout:20];
(
  nwr(around:20000,{lat},{lon})["amenity"~"hospital|clinic|doctors|health_post"];
  nwr(around:20000,{lat},{lon})["healthcare"];
);
out center tags;"""
        # Submit Overpass QL as a URL-encoded form field. Try a second public
        # instance when the primary is busy or unreachable.
        from urllib.parse import urlencode

        payload = None
        endpoints = (
            "https://overpass-api.de/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter",
        )
        for endpoint in endpoints:
            req = urllib.request.Request(
                endpoint,
                data=urlencode({"data": query}).encode("utf-8"),
                headers={"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                         "User-Agent": "GraminSwasthyaSahayak/1.0 (public-interest facility discovery)"}
            )
            try:
                with urllib.request.urlopen(req, timeout=30) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                break
            except (urllib.error.URLError, TimeoutError, ValueError):
                continue

        if payload is None:
            return jsonify(error="Nearby map service is temporarily unavailable",
                           facilities=[], source="OpenStreetMap community map"), 503

        def distance_km(a, b):
            rad = math.pi / 180
            dlat, dlon = (b[0] - a[0]) * rad, (b[1] - a[1]) * rad
            x = math.sin(dlat / 2) ** 2 + math.cos(a[0] * rad) * math.cos(b[0] * rad) * math.sin(dlon / 2) ** 2
            return 6371 * 2 * math.atan2(math.sqrt(x), math.sqrt(1 - x))

        found = []
        for item in payload.get("elements", []):
            tags = item.get("tags", {})
            name = tags.get("name") or tags.get("name:en") or tags.get("operator")
            if not name:
                continue
            center = item.get("center", {})
            item_lat = item.get("lat", center.get("lat"))
            item_lon = item.get("lon", center.get("lon"))
            if item_lat is None or item_lon is None:
                continue
            amenity = tags.get("amenity", "")
            healthcare = tags.get("healthcare", "")
            raw_kind = healthcare or amenity or "health facility"
            if "hospital" in raw_kind:
                kind = "Hospital"
            elif "health_centre" in raw_kind or "health_center" in raw_kind or "health_post" in raw_kind:
                kind = "Health centre"
            elif "clinic" in raw_kind or "doctors" in raw_kind:
                kind = "Clinic / doctor"
            else:
                kind = "Health facility"
            km = distance_km((lat, lon), (float(item_lat), float(item_lon)))
            osm_type = item.get("type", "node")
            osm_id = item.get("id")
            found.append({
                "name": str(name)[:160], "kind_label": kind,
                "km": round(km, 1), "map_url": f"https://www.openstreetmap.org/{osm_type}/{osm_id}",
                "address": ", ".join(filter(None, [tags.get("addr:full"), tags.get("addr:street"), tags.get("addr:suburb"), tags.get("addr:city"), tags.get("addr:district"), tags.get("addr:postcode")])),
                "phone": tags.get("contact:phone") or tags.get("phone") or tags.get("contact:mobile") or tags.get("mobile"),
                "website": tags.get("contact:website") or tags.get("website"),
                "opening_hours": tags.get("opening_hours"),
                "lat": float(item_lat), "lon": float(item_lon)
            })
        found.sort(key=lambda x: x["km"])
        result = {
            "facilities": found[:30],
            "source": "OpenStreetMap community-contributed data",
            "radius_km": 20,
            "notice": "Map listings may be incomplete, outdated or incorrectly classified. They are not government-verified; call or check with the district health office before travelling."
        }
        with _FACILITY_LOCK:
            _FACILITY_CACHE[cache_key] = (time.time(), result)
        return jsonify(result)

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
        if not 2 <= len(village) <= 160: errors["village"] = "invalid"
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
