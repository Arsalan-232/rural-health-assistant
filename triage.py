"""Rule-based symptom triage. Guidance only — never a diagnosis."""
import math
from data import SYMPTOMS, CONDITIONS, GENERIC, FACILITIES

RED = {s["id"] for s in SYMPTOMS if s["red"]}
VALID = {s["id"] for s in SYMPTOMS}
LEVELS = ["self_care", "clinic", "urgent", "emergency"]
AGES = {"infant", "child", "adult", "elder"}
MIN_SCORE = 3


def triage(symptoms, age="adult", pregnant=False, days=1):
    """Return dict(level, condition_id, reasons[]). Raises ValueError on bad input."""
    if not isinstance(symptoms, list) or not symptoms:
        raise ValueError("symptoms must be a non-empty list")
    syms = set(symptoms)
    if not syms <= VALID:
        raise ValueError("unknown symptom")
    if age not in AGES:
        raise ValueError("bad age")
    try:
        days = int(days)
    except (TypeError, ValueError):
        raise ValueError("bad days")
    days = max(0, min(days, 365))

    if syms & RED:
        return {"level": "emergency", "condition": None, "reasons": []}

    best, best_score = None, 0
    for c in CONDITIONS:
        score = sum(w for s, w in c["weights"].items() if s in syms)
        if score > best_score:
            best, best_score = c, score
    cond = best if best and best_score >= MIN_SCORE else GENERIC
    level = cond["level"]
    reasons = []

    if level == 0 and days > 3:
        level = 1
        reasons.append("days")
    if age == "infant" and level < 2:
        level = 2 if "fever" in syms or "diarrhea" in syms or "vomiting" in syms else 1
        reasons.append("infant")
    if pregnant and level < 1:
        level = 1
    if pregnant:
        reasons.append("pregnant")
    if age == "elder" and level == 1 and "fever" in syms:
        level = 2
    return {"level": LEVELS[level], "condition": cond.get("id"), "reasons": reasons}


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def nearest(lat, lon, limit=5, kinds=None):
    rows = []
    for f in FACILITIES:
        if kinds and f["kind"] not in kinds:
            continue
        rows.append({**f, "km": round(haversine_km(lat, lon, f["lat"], f["lon"]), 1)})
    rows.sort(key=lambda r: r["km"])
    return rows[:limit]
