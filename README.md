# VITALINK AI
**Every Emergency. Every Connection. Every Second Matters.**
*An Intelligent Crash-to-Care Emergency Coordination Ecosystem*

| | |
|---|---|
| Hackathon | Road Safety Innovation Challenge and Hackathon 2027 |
| Organiser | Indian Institute of Technology Madras (IIT Madras) |
| Theme | Theme 3 - Emergency Care that Saves Crash Victims |
| Team Leader | **E M SANJAY** - AI Development, Backend Architecture and System Integration |
| Team Member | **M MANISHA** - UI/UX Design, Frontend Development, Research and Documentation |

VITALINK AI is a working prototype of the full flow:
**Accident Reporting -> AI-Assisted Assessment -> Emergency Notification -> Ambulance Coordination -> Hospital Readiness -> Patient Handover.**

## Honesty statement (please read)
- **Simulated data.** All ambulances, hospitals, phone numbers and the ~90 historical cases are *simulated seed data*. Hospital names are prefixed `SIM`. No real alerts, calls or dispatches happen. **In a real emergency dial 112 (India).**
- **Real ML, synthetic training data.** The urgency model is a genuine scikit-learn pipeline (`StandardScaler` + multinomial `LogisticRegression`) trained on **synthetic** records produced by `ml/train_model.py`. It is *not* clinically validated. The reported hold-out accuracy (0.739 vs. a 0.373 majority baseline) measures agreement with the synthetic labelling rule only - never quote it as real-world accuracy. See `ml/MODEL_CARD.md`.
- **Rules are labelled as rules.** Keyword extraction from free text and the red-flag "safety floor" (unconscious / severe bleeding / breathing difficulty -> at least *High*) are plain rules, shown separately in the UI.
- **Decision support only.** AI never replaces medical professionals or triage protocols; a dispatcher can override any suggestion and the override + reason is recorded.
- **Analytics** are computed from the prototype database (simulated + anything you submit). They are not real-world statistics.
- **Demo sign-in** uses fixed PINs (dispatcher `1111`, hospital `2222`, admin `0000`) - a prototype stand-in, **not** real authentication.

## Quick start
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python ml/train_model.py        # optional: a trained model is already included
python app.py                   # open http://127.0.0.1:5000
```
The SQLite database (`vitalink.db`) is created and seeded automatically on first run. Delete it (or sign in as admin and `POST /api/admin/reset`) to start fresh.
Leaflet and Chart.js are bundled in `static/vendor/`, so only map *tiles* (OpenStreetMap) need internet.

Run the tests: `python tests/test_workflow.py`

## Suggested 3-minute demo
1. **Landing page** (`/`) -> *Launch Platform*.
2. **Report Incident**: fill the form (try "rider not responding, heavy bleeding"), use *Use my location* or click the map, submit.
3. The result card shows the **AI suggestion** with confidence. Open **AI Intelligence** to see probabilities, contributing factors, missing information and the model card summary.
4. **Demo sign in** as *Dispatcher* (PIN 1111). In **Case Tracking** step through: notification -> assign nearest ambulance -> confirm hospital.
5. Watch the ambulance move on the **Command Centre** map (live simulation toggle).
6. Sign in as *Hospital Coordinator* (2222) to change hospital readiness; a hospital marked *At capacity* is refused for confirmation.
7. Record **handover**, **close** the case, then open **Analytics**.
8. Switch language (English / தமிழ் / हिन्दी) from the selector.

## Modules
| Module | What it does |
|---|---|
| Landing page | Brand, ECG animation, workflow, capabilities, AI honesty notes, stack, team |
| Command Centre | 6 KPIs, incident map, activity timeline, pending notifications, searchable/filterable incident table, charts |
| Report Incident | Validated form (client + server), auto incident ID, GPS with browser permission, map picker, saved records, success/error toasts |
| AI Intelligence | Per-incident assessment: probabilities, contributing factors, uncertainty & missing info, model status/limitations, history, dispatcher override |
| Ambulances | Simulated fleet, status updates, dispatch queue sorted by straight-line distance, map |
| Hospitals | Simulated hospitals; Hospital Coordinator can update ED/trauma readiness (history stored) |
| Case Tracking | 7-stage timeline with timestamps, roles and role-gated actions; stage order is enforced server-side |
| Analytics | Category, location, urgency, monthly reports, workflow durations, ambulance assignments, hospital readiness trend |
| Multilingual | English / Tamil / Hindi for navigation, forms, workflow stages, urgency and notices |

## Project layout
```
app.py                  Flask API + SQLite schema + simulated seed data
ml/train_model.py       Synthetic data generator + training (scikit-learn)
ml/triage_model.py      Feature schema, keyword extraction, inference, explanations
ml/urgency_model.joblib Trained model   |  ml/metrics.json  Synthetic-test metrics
ml/MODEL_CARD.md        Model documentation and limitations
static/index.html       Landing page    |  static/platform.html  Application shell
static/css/style.css    "Neon Clinical" design system (shared by every page)
static/js/              app.js, i18n.js (EN/TA/HI), icons.js
static/vendor/          Leaflet 1.9.4 and Chart.js 4.4.1 (local copies)
tests/test_workflow.py  End-to-end API test of the crash-to-care flow
```

## API overview
`GET /api/dashboard, /api/incidents, /api/incidents/<id>, /api/ambulances, /api/hospitals, /api/analytics, /api/model, /api/assessments, /api/timeline, /api/notifications`
`POST /api/incidents` (public report) - role-gated: `/api/incidents/<id>/{assess,override,notify,assign,hospital,handover,close}`, `/api/ambulances/<id>/status`, `/api/hospitals/<id>/readiness`.

## Known limitations / next steps
- Distances are straight-line, not road routing. Ambulance movement is a simple simulation.
- Tamil/Hindi strings should be reviewed by native speakers; long landing-page paragraphs and incident category names remain English.
- Needs real data sources, real authentication, audit logging, privacy review and clinical validation before any real-world use.
- A model trained on real, consented, de-identified crash outcome data (with calibration and subgroup evaluation) would replace the synthetic one.

## Credits
Leaflet (BSD-2), Chart.js (MIT), OpenStreetMap contributors, scikit-learn, Flask.


## AI components

### Urgency assessment
- Logistic Regression classifier.
- Trained on 8,000 synthetic incidents.
- Test accuracy: 0.739 against synthetic labels only.
- Not clinically validated.
- Details: `ml/MODEL_CARD.md`.

### Experimental response-time prediction
- Random Forest Regressor.
- 15,000 category-balanced historical San Francisco EMS records.
- Categories: ALS, AMB, BLS.
- Features: response type, weekday, month.
- Test MAE: 2.959 minutes.
- Test RMSE: 4.464 minutes.
- R-squared: 0.211.
- Supported months: November and December 2026.
- Details: `ml/RESPONSE_MODEL_CARD.md`.

This is San Francisco historical data, not Chennai or Tamil Nadu data.
Predictions are experimental estimates, not live ETAs, and must not be
used for emergency dispatch or clinical decisions.

### Response prediction API
`POST /api/response-time-prediction`
