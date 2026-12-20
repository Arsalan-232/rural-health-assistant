# Gramin Swasthya Sahayak — AI-Driven Healthcare Assistance Platform for Rural Communities

A mobile-first web app that gives rural users health guidance in **English, Hindi, Tamil and Telugu**.

| Feature | What it does |
|---|---|
| Symptom checker | Rule-based triage (self-care / see health worker / go today / **emergency**) using symptoms, age group, pregnancy and duration. Red-flag symptoms always escalate to "Call 108". |
| Talk to doctor | Medical phrasebook between any two supported languages, with read-aloud (browser speech synthesis). |
| Nearby care | Nearest verified Sub-Centre / PHC / CHC / hospital by village or GPS. The directory is intentionally empty until an official local registry is added. |
| First aid | ORS, burns, snakebite — step-by-step, read-aloud. |
| Book a call | Demo request stored in SQLite with validation; it does **not** notify a health worker or schedule a call. Admin list protected by `ADMIN_TOKEN`. |

## Run
```bash
pip install -r requirements.txt
python app.py            # http://127.0.0.1:5000
pytest                   # 22 tests
```
`ADMIN_TOKEN=... ` enables `GET /api/appointments` (header `X-Admin-Token`). Without it that endpoint returns 403.

## Layout
`app.py` Flask API · `triage.py` rules + distance · `data.py` all content/translations · `static/`, `templates/` UI · `tests/`.

## Limitations — read before real use
- "AI-driven" here means a transparent, clinician-editable rule engine, not a trained model. It is guidance, not diagnosis.
- Translations are first drafts: **have native speakers and a clinician review them**.
- The facility and village directory starts empty. Add only details verified against the official district health registry; never publish guessed names, locations, hours or phone numbers.
- On Render, attach a persistent disk mounted at `/var/data` and set `RHA_DB=/var/data/appointments.db`. Without a persistent disk, SQLite data may be lost on deploy/restart. Protect access to the disk and admin token because appointment requests contain personal information.
- The call-back form currently only stores a request; it does not contact a health worker. Do not advertise it as a working booking/call-back service until a staffed notification workflow and consent/privacy process are in place.
- Read-aloud depends on the device having a voice for the language; Android/Chrome usually does.
- Not a medical device; no patient data beyond call-back requests is stored. Add HTTPS, rate limiting and consent text before deployment.
