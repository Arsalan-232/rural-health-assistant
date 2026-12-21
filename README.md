# Gramin Swasthya Sahayak — Multilingual Rural Health Information and Facility Discovery

A mobile-first web app that gives rural users general health information and facility-discovery tools in **English, Hindi, Tamil and Telugu**. It is not a diagnostic system or a live doctor service.

| Feature | What it does |
|---|---|
| Symptom checker | Rule-based triage (self-care / see health worker / go today / **emergency**) using symptoms, age group, pregnancy and duration. Red-flag symptoms always escalate to "Call 108". Users may separately opt in to a Gemini-generated general explanation; it never changes the rule-based urgency. |
| Talk to doctor | Medical phrasebook between any two supported languages, with read-aloud (browser speech synthesis). |
| Nearby care | GPS-based or patient-entered village/town/district search for nearby health places within 20 km using OpenStreetMap community contributions. These are not government-verified; users are told to confirm details before travelling. Links to official national hospital and doctor-registration portals are provided for independent verification. |
| First aid | ORS, burns, snakebite — step-by-step, read-aloud. |
| Book a call | Demo request stored in SQLite with validation; it does **not** notify a health worker or schedule a call. Admin list protected by `ADMIN_TOKEN`. |

## Optional Gemini suggestions

Set `GEMINI_API_KEY` as a server-side environment variable (for example, in the hosting provider's environment settings). Optionally set `GEMINI_MODEL`; the default is `gemini-3.8-flash`. Never put the API key in frontend JavaScript or commit it to GitHub. The optional AI explanation is requested only after the user checks the consent box. The request sends selected symptom categories, broad age group and duration to Google; it does not send a name, phone number, pregnancy status or location. Emergency cases never call Gemini. If Gemini is unavailable, the original rule-based result remains visible. Review Google's current API availability, quotas and terms before deployment.

## Nearby facility data
The `/api/geocode` endpoint resolves a manually entered Indian place through OpenStreetMap Nominatim; GPS is also supported. The `/api/facilities` endpoint queries OpenStreetMap Overpass using the selected coordinates. Place lookups are cached and throttled to respect the public geocoding service. Facility responses are cached briefly to reduce repeated requests. Results are plotted on an interactive map and include approximate straight-line distance. Phone numbers, websites, addresses and opening hours are displayed only when those details exist in the community map records; missing details are explicitly identified rather than guessed. Each facility links to its OpenStreetMap record. Attribution: OpenStreetMap contributors. The map service may be unavailable or rate-limited.

## Run
```bash
pip install -r requirements.txt
python app.py            # http://127.0.0.1:5000
pytest                   # regression tests
```
`ADMIN_TOKEN=... ` enables `GET /api/appointments` (header `X-Admin-Token`). Without it that endpoint returns 403.

## Layout
`app.py` Flask API · `triage.py` rules + distance · `data.py` all content/translations · `static/`, `templates/` UI · `tests/`.

## Limitations — read before real use
- "AI-driven" here means a transparent, clinician-editable rule engine, not a trained model. It is guidance, not diagnosis.
- Translations are first drafts: **have native speakers and a clinician review them**.
- Nearby Care queries the OpenStreetMap Overpass service after the user taps “Use my location”. It displays named community-mapped health places within 20 km and links to their map records. OpenStreetMap coverage can be incomplete, stale or incorrectly classified; this is a discovery aid, not a verified referral service. Confirm the facility is open and provides the required service before travelling. Do not use it for emergencies.
- The app does not yet ingest an authoritative nationwide government facility dataset. The Government of India Hospital Directory, Health Facility Registry and NMC doctor registers are linked for independent lookup; they are not automatically synced into this app. Doctor registration does not prove current clinic address, availability or appointment slots.
- On Render, attach a persistent disk mounted at `/var/data` and set `RHA_DB=/var/data/appointments.db`. Without a persistent disk, SQLite data may be lost on deploy/restart. Protect access to the disk and admin token because appointment requests contain personal information.
- The call-back form only stores a request; it does not contact a health worker or create an appointment. Do not use it for urgent care or advertise it as a confirmed booking. A staffed provider notification workflow, consent/privacy process and secure retention policy are required before real patient use.
- Read-aloud depends on the device having a voice for the language; Android/Chrome usually does.
- Not a medical device; no patient data beyond call-back requests is stored. Add HTTPS, rate limiting and consent text before deployment.


## Location search and verification
- Patients may type a village/town, district and state in Nearby Care, or explicitly share GPS coordinates.
- Manual geocoding is limited to India, uses the public Nominatim service, and is cached/throttled. Do not use it for bulk geocoding.
- Nearby facility results come from OpenStreetMap and may be incomplete. The app displays only contact details actually present in map tags.
- Official verification links: [Government of India Hospital Directory](https://data.gov.in/catalog/hospital-directory-national-health-portal), [Ayushman Bharat HFR](https://facility.abdm.gov.in/), [NMC Indian Medical Register](https://nmc.org.in/information-desk/indian-medical-register), [National Medical Register](https://nmr.nmc.org.in/search-doctor).
- Automated regression tests run through GitHub Actions on pushes and pull requests.
