# Gramin Swasthya Sahayak — AI-Driven Healthcare Assistance Platform for Rural Communities

A mobile-first web app that gives rural users health guidance in **English, Hindi, Tamil and Telugu**.

| Feature | What it does |
|---|---|
| Symptom checker | Rule-based triage (self-care / see health worker / go today / **emergency**) using symptoms, age group, pregnancy and duration. Red-flag symptoms always escalate to "Call 108". |
| Talk to doctor | Medical phrasebook between any two supported languages, with read-aloud (browser speech synthesis). |
| Nearby care | GPS-based search for nearby health places within 20 km using OpenStreetMap community contributions. These are not government-verified; users are told to confirm details before travelling. Official government directory links are also provided. |
| First aid | ORS, burns, snakebite — step-by-step, read-aloud. |
| Book a call | Demo request stored in SQLite with validation; it does **not** notify a health worker or schedule a call. Admin list protected by `ADMIN_TOKEN`. |

## Nearby facility data
The `/api/facilities` endpoint queries OpenStreetMap Overpass live using the coordinates explicitly shared by the user through the browser location prompt. Results are plotted on an interactive map and include approximate straight-line distance. Phone numbers, websites, addresses and opening hours are displayed only when those details exist in the community map records; missing details are explicitly identified rather than guessed. Each facility links to its OpenStreetMap record. Attribution: OpenStreetMap contributors. The map service may be unavailable or rate-limited.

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
- Nearby Care queries the OpenStreetMap Overpass service after the user taps “Use my location”. It displays named community-mapped health places within 20 km and links to their map records. OpenStreetMap coverage can be incomplete, stale or incorrectly classified; this is a discovery aid, not a verified referral service. Confirm the facility is open and provides the required service before travelling. Do not use it for emergencies.
- The app does not yet have an integrated, authoritative nationwide government facility dataset. The official India-wide Health Centres Directory and Health Facility Registry links remain available in the Nearby Care tab. Do not describe community map results as government-verified.
- On Render, attach a persistent disk mounted at `/var/data` and set `RHA_DB=/var/data/appointments.db`. Without a persistent disk, SQLite data may be lost on deploy/restart. Protect access to the disk and admin token because appointment requests contain personal information.
- The call-back form currently only stores a request; it does not contact a health worker. Do not advertise it as a working booking/call-back service until a staffed notification workflow and consent/privacy process are in place.
- Read-aloud depends on the device having a voice for the language; Android/Chrome usually does.
- Not a medical device; no patient data beyond call-back requests is stored. Add HTTPS, rate limiting and consent text before deployment.
