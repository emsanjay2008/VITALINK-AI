"""
VITALINK AI - Intelligent Crash-to-Care Emergency Coordination Ecosystem (hackathon prototype)

Flask + SQLite backend. All ambulances, hospitals and historical incidents are SIMULATED seed data.
Run:  python app.py   ->  http://127.0.0.1:5000
"""
import json
import math
import os
import random
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from flask import Flask, g, jsonify, request, send_from_directory, session

import ml.triage_model as triage

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("VITALINK_DB", os.path.join(BASE, "vitalink.db"))
IST = timezone(timedelta(hours=5, minutes=30))

app = Flask(__name__, static_folder="static", static_url_path="/static")

from ml.response_api import response_api
app.register_blueprint(response_api)
app.secret_key = os.environ.get("VITALINK_SECRET") or secrets.token_hex(16)
app.json.sort_keys = False

STAGES = [
    "reported", "assessed", "notified", "ambulance_assigned",
    "hospital_confirmed", "handover", "closed",
]
STAGE_ROLES = {
    "reported": "Reporter / Witness",
    "assessed": "AI decision-support + Dispatcher review",
    "notified": "Dispatcher",
    "ambulance_assigned": "Dispatcher",
    "hospital_confirmed": "Hospital Coordinator",
    "handover": "Ambulance Crew",
    "closed": "Dispatcher",
}
CATEGORY_LABELS = {
    "two_wheeler": "Two-wheeler", "car": "Car / light vehicle", "heavy_vehicle": "Truck / bus",
    "pedestrian": "Pedestrian involved", "multi_vehicle": "Multi-vehicle", "other": "Other / fall",
}
ZONES = {  # approximate area centroids (Chennai region) used for nearest-area mapping
    "Adyar": (13.0067, 80.2570), "T. Nagar": (13.0418, 80.2341), "Guindy": (13.0067, 80.2206),
    "Tambaram": (12.9249, 80.1000), "Anna Nagar": (13.0850, 80.2101), "Velachery": (12.9815, 80.2180),
    "Porur": (13.0382, 80.1565), "Sholinganallur": (12.9010, 80.2279),
}
DEMO_USERS = {  # DEMO ONLY - fixed PINs for a prototype, not real authentication
    "dispatcher": {"pin": "1111", "label": "Dispatcher"},
    "hospital": {"pin": "2222", "label": "Hospital Coordinator"},
    "admin": {"pin": "0000", "label": "Demo Admin"},
}


# ------------------------------------------------------------------ helpers
def now():
    return datetime.now(IST)


def iso(dt):
    return dt.isoformat(timespec="seconds")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def rows(sql, args=()):
    return [dict(r) for r in get_db().execute(sql, args).fetchall()]


def one(sql, args=()):
    r = get_db().execute(sql, args).fetchone()
    return dict(r) if r else None


def err(msg, code=400, **extra):
    return jsonify({"ok": False, "error": msg, **extra}), code


def need_role(*allowed):
    role = session.get("role")
    if role not in allowed and role != "admin":
        return err("This action requires a demo login as: " + ", ".join(sorted(set(allowed) | {"admin"})), 403)
    return None


def nearest_zone(lat, lng):
    return min(ZONES, key=lambda z: (ZONES[z][0] - lat) ** 2 + (ZONES[z][1] - lng) ** 2)


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


# ------------------------------------------------------------------ schema + seed
SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents(
  id TEXT PRIMARY KEY, location TEXT NOT NULL, zone TEXT NOT NULL, lat REAL, lng REAL, gps_provided INTEGER DEFAULT 0,
  category TEXT NOT NULL, people_affected INTEGER NOT NULL, injuries_text TEXT, symptoms TEXT, hazards TEXT,
  witness_observations TEXT, description TEXT NOT NULL, occurred_at TEXT NOT NULL, created_at TEXT NOT NULL,
  stage INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL DEFAULT 'active', urgency TEXT, urgency_source TEXT,
  ambulance_id TEXT, hospital_id TEXT, is_seed INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS case_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL, stage INTEGER NOT NULL, stage_key TEXT NOT NULL,
  ts TEXT NOT NULL, role TEXT NOT NULL, note TEXT);
CREATE TABLE IF NOT EXISTS assessments(
  id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL, ts TEXT NOT NULL, result TEXT NOT NULL,
  overridden_to TEXT, override_reason TEXT);
CREATE TABLE IF NOT EXISTS ambulances(
  id TEXT PRIMARY KEY, callsign TEXT, base TEXT, lat REAL, lng REAL, status TEXT, incident_id TEXT, crew TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS hospitals(
  id TEXT PRIMARY KEY, name TEXT, area TEXT, lat REAL, lng REAL, ed_readiness TEXT, trauma_status TEXT,
  contact TEXT, updated_at TEXT, updated_by TEXT);
CREATE TABLE IF NOT EXISTS hospital_history(
  id INTEGER PRIMARY KEY AUTOINCREMENT, hospital_id TEXT, ts TEXT, ed_readiness TEXT, trauma_status TEXT);
CREATE TABLE IF NOT EXISTS notifications(
  id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT, ts TEXT, message TEXT, acknowledged INTEGER DEFAULT 0);
"""

HOSPITALS = [
    ("H1", "SIM Riverside Trauma Centre", "Adyar", 13.0100, 80.2600, "Ready", "Available", "044-0000-0101"),
    ("H2", "SIM Central General Hospital", "T. Nagar", 13.0400, 80.2380, "Limited", "Available", "044-0000-0102"),
    ("H3", "SIM Southgate Medical Institute", "Velachery", 12.9790, 80.2200, "Ready", "Limited", "044-0000-0103"),
    ("H4", "SIM Northfield Emergency Hospital", "Anna Nagar", 13.0880, 80.2150, "At capacity", "Unavailable", "044-0000-0104"),
    ("H5", "SIM Tambaram Community Hospital", "Tambaram", 12.9270, 80.1050, "Ready", "Limited", "044-0000-0105"),
    ("H6", "SIM Coastline Care Hospital", "Sholinganallur", 12.9040, 80.2300, "Limited", "Available", "044-0000-0106"),
]
AMBULANCES = [
    ("A1", "SIM-AMB-01", "Adyar", 13.0070, 80.2570), ("A2", "SIM-AMB-02", "T. Nagar", 13.0420, 80.2340),
    ("A3", "SIM-AMB-03", "Guindy", 13.0070, 80.2210), ("A4", "SIM-AMB-04", "Velachery", 12.9815, 80.2180),
    ("A5", "SIM-AMB-05", "Anna Nagar", 13.0850, 80.2100), ("A6", "SIM-AMB-06", "Tambaram", 12.9250, 80.1000),
    ("A7", "SIM-AMB-07", "Porur", 13.0380, 80.1560), ("A8", "SIM-AMB-08", "Sholinganallur", 12.9010, 80.2280),
]
CREW = ["Crew Alpha", "Crew Bravo", "Crew Charlie", "Crew Delta"]


def init_db(force=False):
    if force and os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    if db.execute("SELECT COUNT(*) FROM hospitals").fetchone()[0] == 0:
        seed(db)
    db.commit()
    db.close()


def add_event(db, iid, stage, ts, note=None):
    key = STAGES[stage - 1]
    db.execute("INSERT INTO case_events(incident_id,stage,stage_key,ts,role,note) VALUES(?,?,?,?,?,?)",
               (iid, stage, key, iso(ts), STAGE_ROLES[key], note))


def seed(db):
    """SIMULATED data only. Seeded with a fixed random seed so the demo is reproducible."""
    rnd = random.Random(7)
    t = now()
    for h in HOSPITALS:
        db.execute("INSERT INTO hospitals VALUES(?,?,?,?,?,?,?,?,?,?)", (*h, iso(t - timedelta(minutes=rnd.randint(5, 90))), "system seed"))
        ed_opts, tr_opts = ["Ready", "Limited", "At capacity"], ["Available", "Limited", "Unavailable"]
        for w in range(26, 0, -1):  # weekly status snapshots for ~6 months (simulated)
            db.execute("INSERT INTO hospital_history(hospital_id,ts,ed_readiness,trauma_status) VALUES(?,?,?,?)",
                       (h[0], iso(t - timedelta(weeks=w)), rnd.choices(ed_opts, [5, 3, 1.4])[0], rnd.choices(tr_opts, [5, 3, 1.2])[0]))
    for i, a in enumerate(AMBULANCES):
        db.execute("INSERT INTO ambulances VALUES(?,?,?,?,?,?,?,?,?)", (*a, "available", None, CREW[i % 4], iso(t)))
    db.execute("UPDATE ambulances SET status='offline' WHERE id='A7'")

    cats = list(CATEGORY_LABELS)
    weights = [32, 24, 10, 14, 12, 8]
    sym_pool = ["suspected_fracture", "minor_injury", "neck_back_pain", "severe_bleeding", "confusion", "unconscious", "chest_pain"]
    n_hist = 90
    for i in range(n_hist):  # closed historical cases across ~6 months
        start = t - timedelta(days=rnd.uniform(3, 180), minutes=rnd.randint(0, 1400))
        zone = rnd.choices(list(ZONES), [14, 12, 10, 9, 11, 13, 7, 10])[0]
        lat, lng = ZONES[zone][0] + rnd.uniform(-.008, .008), ZONES[zone][1] + rnd.uniform(-.008, .008)
        cat = rnd.choices(cats, weights)[0]
        syms = rnd.sample(sym_pool, rnd.choice([0, 1, 1, 2]))
        inc = dict(category=cat, people_affected=rnd.choice([1, 1, 2, 2, 3, 4]), symptoms=syms, hazards=[],
                   hour=start.hour, lat=lat, lng=lng, description="seeded", injuries_text="")
        urg = triage.assess(inc)["suggested_urgency"] if triage.model_available() else rnd.choice(triage.CLASSES)
        iid = f"VL-{start:%Y%m%d}-{1000 + i}"
        db.execute("INSERT INTO incidents VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            iid, f"Simulated incident near {zone}", zone, lat, lng, 1, cat, inc["people_affected"], "", json.dumps(syms), "[]",
            "", "Seeded simulated historical incident.", iso(start), iso(start), 7, "closed", urg, "seed",
            rnd.choice(["A1", "A2", "A3", "A4", "A5", "A6", "A8"]), rnd.choice(["H1", "H2", "H3", "H5", "H6"]), 1))
        ts = start
        gaps = [0, rnd.uniform(0.5, 2), rnd.uniform(1, 3), rnd.uniform(1, 4), rnd.uniform(4, 12), rnd.uniform(8, 25), rnd.uniform(5, 15)]
        for s in range(1, 8):
            ts = ts + timedelta(minutes=gaps[s - 1])
            add_event(db, iid, s, ts, "Simulated seed event")
    # a few live cases at different stages for the dashboard demo
    live = [("Simulated crash, Mount Road signal", "Guindy", "two_wheeler", 2, ["unconscious", "severe_bleeding"], 2),
            ("Simulated collision, OMR junction", "Sholinganallur", "multi_vehicle", 4, ["suspected_fracture", "neck_back_pain"], 4),
            ("Simulated pedestrian accident, Anna Salai", "T. Nagar", "pedestrian", 1, ["suspected_fracture"], 3),
            ("Simulated truck-car collision, GST Road", "Tambaram", "heavy_vehicle", 3, ["minor_injury"], 1)]
    for k, (loc, zone, cat, ppl, syms, stage) in enumerate(live):
        start = t - timedelta(minutes=rnd.randint(6, 40))
        lat, lng = ZONES[zone][0] + rnd.uniform(-.004, .004), ZONES[zone][1] + rnd.uniform(-.004, .004)
        inc = dict(category=cat, people_affected=ppl, symptoms=syms, hazards=[], hour=start.hour, lat=lat, lng=lng,
                   description="seeded live", injuries_text="")
        res = triage.assess(inc) if triage.model_available() else None
        iid = f"VL-{start:%Y%m%d}-{9001 + k}"
        amb = ["A3", "A8", None, None][k] if stage >= 4 else None
        hosp = ["H1", "H6", None, None][k] if stage >= 5 else None
        db.execute("INSERT INTO incidents VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            iid, loc, zone, lat, lng, 1, cat, ppl, "", json.dumps(syms), "[]", "", "Seeded simulated live incident.",
            iso(start), iso(start), stage, "active", res["suggested_urgency"] if res else None, "ai", amb, hosp, 1))
        if res:
            db.execute("INSERT INTO assessments(incident_id,ts,result) VALUES(?,?,?)", (iid, iso(start), json.dumps(res)))
        for s in range(1, stage + 1):
            add_event(db, iid, s, start + timedelta(minutes=s * 1.5), "Simulated seed event")
        if stage >= 3:
            db.execute("INSERT INTO notifications(incident_id,ts,message,acknowledged) VALUES(?,?,?,?)",
                       (iid, iso(start + timedelta(minutes=4)), f"Emergency notification recorded for {iid}", 1 if stage >= 4 else 0))
        if amb:
            db.execute("UPDATE ambulances SET status=?, incident_id=? WHERE id=?",
                       ("en_route" if k == 0 else "transporting", iid, amb))
    db.execute("UPDATE ambulances SET status='en_route' WHERE id='A3'")


# ------------------------------------------------------------------ pages
@app.route("/")
def landing():
    return send_from_directory(os.path.join(BASE, "static"), "index.html")


@app.route("/platform")
def platform():
    return send_from_directory(os.path.join(BASE, "static"), "platform.html")


# ------------------------------------------------------------------ auth (demo)
@app.post("/api/login")
def login():
    d = request.get_json(silent=True) or {}
    u = DEMO_USERS.get(d.get("role"))
    if not u or str(d.get("pin")) != u["pin"]:
        return err("Invalid demo role or PIN.", 401)
    session["role"] = d["role"]
    return jsonify({"ok": True, "role": d["role"], "label": u["label"]})


@app.post("/api/logout")
def logout():
    session.pop("role", None)
    return jsonify({"ok": True})


@app.get("/api/me")
def me():
    r = session.get("role")
    return jsonify({"role": r, "label": DEMO_USERS[r]["label"] if r else None})


# ------------------------------------------------------------------ incidents
def hydrate(i):
    i["symptoms"] = json.loads(i["symptoms"] or "[]")
    i["hazards"] = json.loads(i["hazards"] or "[]")
    return i


def new_incident_id(db, ts):
    n = db.execute("SELECT COUNT(*) FROM incidents WHERE id LIKE ?", (f"VL-{ts:%Y%m%d}-%",)).fetchone()[0]
    return f"VL-{ts:%Y%m%d}-{n + 1:04d}"


@app.get("/api/next-id")
def next_id():
    return jsonify({"id": new_incident_id(get_db(), now())})


@app.post("/api/incidents")
def create_incident():
    d = request.get_json(silent=True) or {}
    errors = {}
    loc = (d.get("location") or "").strip()
    desc = (d.get("description") or "").strip()
    cat = d.get("category")
    zone = d.get("zone")
    try:
        people = int(d.get("people_affected"))
    except (TypeError, ValueError):
        people = None
    if len(loc) < 3:
        errors["location"] = "Enter the accident location (at least 3 characters)."
    if cat not in CATEGORY_LABELS:
        errors["category"] = "Choose an accident category."
    if people is None or not 1 <= people <= 100:
        errors["people_affected"] = "Enter a number of people between 1 and 100."
    if len(desc) < 10:
        errors["description"] = "Describe the incident (at least 10 characters)."
    lat, lng = d.get("lat"), d.get("lng")
    gps = 0
    if lat not in (None, "") or lng not in (None, ""):
        try:
            lat, lng = float(lat), float(lng)
            if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                raise ValueError
            gps = 1
        except (TypeError, ValueError):
            errors["gps"] = "GPS coordinates are invalid."
    else:
        lat = lng = None
    if gps == 0:
        if zone not in ZONES:
            errors["zone"] = "Select the nearest area (or share GPS / click the map)."
        else:
            lat, lng = ZONES[zone]
    elif zone not in ZONES:
        zone = nearest_zone(lat, lng)
    try:
        occurred = datetime.fromisoformat(d.get("occurred_at")).replace(tzinfo=IST) if d.get("occurred_at") else now()
        if occurred > now() + timedelta(minutes=5):
            errors["occurred_at"] = "Date and time cannot be in the future."
    except ValueError:
        errors["occurred_at"] = "Invalid date and time."
    syms = [s for s in (d.get("symptoms") or []) if s in triage.SYMPTOMS]
    haz = [h for h in (d.get("hazards") or []) if h in triage.HAZARDS]
    if errors:
        return err("Please correct the highlighted fields.", 422, fields=errors)

    db = get_db()
    ts = now()
    iid = new_incident_id(db, ts)
    db.execute("INSERT INTO incidents VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
        iid, loc, zone, lat, lng, gps, cat, people, (d.get("injuries_text") or "").strip()[:500], json.dumps(syms),
        json.dumps(haz), (d.get("witness_observations") or "").strip()[:800], desc[:1500], iso(occurred), iso(ts),
        1, "active", None, None, None, None, 0))
    add_event(db, iid, 1, ts, "Incident submitted")
    result = None
    if triage.model_available():
        result = run_assessment(db, iid)
    db.commit()
    return jsonify({"ok": True, "id": iid, "assessment": result}), 201


def incident_for_model(i):
    occurred = datetime.fromisoformat(i["occurred_at"])
    return dict(category=i["category"], people_affected=i["people_affected"], symptoms=json.loads(i["symptoms"] or "[]"),
                hazards=json.loads(i["hazards"] or "[]"), injuries_text=i["injuries_text"],
                witness_observations=i["witness_observations"], description=i["description"],
                hour=occurred.hour, lat=i["lat"] if i["gps_provided"] else None, lng=i["lng"] if i["gps_provided"] else None)


def run_assessment(db, iid):
    row = db.execute("SELECT * FROM incidents WHERE id=?", (iid,)).fetchone()
    res = triage.assess(incident_for_model(dict(row)))
    ts = now()
    db.execute("INSERT INTO assessments(incident_id,ts,result) VALUES(?,?,?)", (iid, iso(ts), json.dumps(res)))
    db.execute("UPDATE incidents SET urgency=?, urgency_source='ai', stage=MAX(stage,2) WHERE id=?", (res["suggested_urgency"], iid))
    if not db.execute("SELECT 1 FROM case_events WHERE incident_id=? AND stage=2", (iid,)).fetchone():
        add_event(db, iid, 2, ts, f"AI-assisted assessment (advisory): {res['suggested_urgency']}")
    return res


@app.get("/api/incidents")
def list_incidents():
    q = (request.args.get("q") or "").strip().lower()
    status = request.args.get("status")
    urgency = request.args.get("urgency")
    sql, args = "SELECT * FROM incidents WHERE 1=1", []
    if status in ("active", "closed"):
        sql += " AND status=?"
        args.append(status)
    if urgency:
        sql += " AND urgency=?"
        args.append(urgency)
    if q:
        sql += " AND (LOWER(id) LIKE ? OR LOWER(location) LIKE ? OR LOWER(zone) LIKE ? OR LOWER(category) LIKE ?)"
        args += [f"%{q}%"] * 4
    sql += " ORDER BY created_at DESC LIMIT ?"
    args.append(min(int(request.args.get("limit", 200)), 500))
    return jsonify([hydrate(i) for i in rows(sql, args)])


@app.get("/api/incidents/<iid>")
def get_incident(iid):
    i = one("SELECT * FROM incidents WHERE id=?", (iid,))
    if not i:
        return err("Incident not found.", 404)
    i = hydrate(i)
    i["events"] = rows("SELECT * FROM case_events WHERE incident_id=? ORDER BY stage, id", (iid,))
    i["assessments"] = [{**a, "result": json.loads(a["result"])} for a in
                        rows("SELECT * FROM assessments WHERE incident_id=? ORDER BY id DESC", (iid,))]
    i["ambulance"] = one("SELECT * FROM ambulances WHERE id=?", (i["ambulance_id"],)) if i["ambulance_id"] else None
    i["hospital"] = one("SELECT * FROM hospitals WHERE id=?", (i["hospital_id"],)) if i["hospital_id"] else None
    return jsonify(i)


@app.post("/api/incidents/<iid>/assess")
def reassess(iid):
    bad = need_role("dispatcher")
    if bad:
        return bad
    if not triage.model_available():
        return err("Model file not found. Run python ml/train_model.py", 503)
    if not one("SELECT 1 x FROM incidents WHERE id=?", (iid,)):
        return err("Incident not found.", 404)
    db = get_db()
    res = run_assessment(db, iid)
    db.commit()
    return jsonify({"ok": True, "assessment": res})


@app.post("/api/incidents/<iid>/override")
def override(iid):
    bad = need_role("dispatcher")
    if bad:
        return bad
    d = request.get_json(silent=True) or {}
    if d.get("urgency") not in triage.CLASSES or len((d.get("reason") or "").strip()) < 5:
        return err("Choose an urgency level and give a reason (min 5 characters).", 422)
    db = get_db()
    last = db.execute("SELECT id FROM assessments WHERE incident_id=? ORDER BY id DESC LIMIT 1", (iid,)).fetchone()
    if not last:
        return err("No assessment exists to override.", 404)
    db.execute("UPDATE assessments SET overridden_to=?, override_reason=? WHERE id=?", (d["urgency"], d["reason"].strip(), last["id"]))
    db.execute("UPDATE incidents SET urgency=?, urgency_source='dispatcher' WHERE id=?", (d["urgency"], iid))
    add_event(db, iid, 2, now(), f"Dispatcher set urgency to {d['urgency']}: {d['reason'].strip()}")
    db.commit()
    return jsonify({"ok": True})


def load_active(iid, min_stage):
    i = one("SELECT * FROM incidents WHERE id=?", (iid,))
    if not i:
        return None, err("Incident not found.", 404)
    if i["status"] == "closed":
        return None, err("Case is already closed.", 409)
    if i["stage"] < min_stage:
        return None, err(f"Previous workflow stage ({STAGES[min_stage - 1].replace('_', ' ')}) is not complete.", 409)
    return i, None


@app.post("/api/incidents/<iid>/notify")
def notify(iid):
    bad = need_role("dispatcher")
    if bad:
        return bad
    i, e = load_active(iid, 2)
    if e:
        return e
    if i["stage"] >= 3:
        return err("Emergency notification already recorded.", 409)
    db = get_db()
    ts = now()
    msg = f"Emergency notification recorded for {iid} ({i['zone']}, urgency {i['urgency'] or 'unassessed'}) - SIMULATED, no real alert sent"
    db.execute("INSERT INTO notifications(incident_id,ts,message) VALUES(?,?,?)", (iid, iso(ts), msg))
    db.execute("UPDATE incidents SET stage=3 WHERE id=?", (iid,))
    add_event(db, iid, 3, ts, "Emergency notification recorded (simulated)")
    db.commit()
    return jsonify({"ok": True})


@app.post("/api/incidents/<iid>/assign")
def assign(iid):
    bad = need_role("dispatcher")
    if bad:
        return bad
    i, e = load_active(iid, 3)
    if e:
        return e
    if i["stage"] >= 4:
        return err("An ambulance is already assigned to this case.", 409)
    amb_id = (request.get_json(silent=True) or {}).get("ambulance_id")
    a = one("SELECT * FROM ambulances WHERE id=?", (amb_id,))
    if not a:
        return err("Ambulance not found.", 404)
    if a["status"] != "available":
        return err(f"{a['callsign']} is not available (status: {a['status']}).", 409)
    db = get_db()
    ts = now()
    dist = km((a["lat"], a["lng"]), (i["lat"], i["lng"]))
    db.execute("UPDATE ambulances SET status='en_route', incident_id=?, updated_at=? WHERE id=?", (iid, iso(ts), amb_id))
    db.execute("UPDATE incidents SET stage=4, ambulance_id=? WHERE id=?", (amb_id, iid))
    add_event(db, iid, 4, ts, f"{a['callsign']} assigned ({dist:.1f} km straight-line from scene)")
    db.commit()
    return jsonify({"ok": True, "distance_km": round(dist, 1)})


@app.post("/api/incidents/<iid>/hospital")
def confirm_hospital(iid):
    bad = need_role("dispatcher", "hospital")
    if bad:
        return bad
    i, e = load_active(iid, 4)
    if e:
        return e
    if i["stage"] >= 5:
        return err("Hospital readiness already confirmed.", 409)
    hid = (request.get_json(silent=True) or {}).get("hospital_id")
    h = one("SELECT * FROM hospitals WHERE id=?", (hid,))
    if not h:
        return err("Hospital not found.", 404)
    if h["ed_readiness"] == "At capacity":
        return err(f"{h['name']} reports ED at capacity. Choose another facility.", 409)
    db = get_db()
    ts = now()
    db.execute("UPDATE incidents SET stage=5, hospital_id=? WHERE id=?", (hid, iid))
    add_event(db, iid, 5, ts, f"Readiness confirmed with {h['name']} (ED {h['ed_readiness']}, trauma {h['trauma_status']})")
    db.commit()
    return jsonify({"ok": True})


@app.post("/api/incidents/<iid>/handover")
def handover(iid):
    bad = need_role("dispatcher", "hospital")
    if bad:
        return bad
    i, e = load_active(iid, 5)
    if e:
        return e
    if i["stage"] >= 6:
        return err("Handover already recorded.", 409)
    db = get_db()
    ts = now()
    db.execute("UPDATE incidents SET stage=6 WHERE id=?", (iid,))
    db.execute("UPDATE ambulances SET status='at_hospital', updated_at=? WHERE id=?", (iso(ts), i["ambulance_id"]))
    add_event(db, iid, 6, ts, "Patient handover recorded")
    db.commit()
    return jsonify({"ok": True})


@app.post("/api/incidents/<iid>/close")
def close_case(iid):
    bad = need_role("dispatcher")
    if bad:
        return bad
    i, e = load_active(iid, 6)
    if e:
        return e
    db = get_db()
    ts = now()
    db.execute("UPDATE incidents SET stage=7, status='closed' WHERE id=?", (iid,))
    db.execute("UPDATE ambulances SET status='available', incident_id=NULL, updated_at=? WHERE id=?", (iso(ts), i["ambulance_id"]))
    add_event(db, iid, 7, ts, "Case closed; ambulance released")
    db.commit()
    return jsonify({"ok": True})


# ------------------------------------------------------------------ ambulances / hospitals / notifications
@app.get("/api/ambulances")
def ambulances():
    return jsonify(rows("SELECT * FROM ambulances ORDER BY id"))


@app.post("/api/ambulances/<aid>/status")
def amb_status(aid):
    bad = need_role("dispatcher")
    if bad:
        return bad
    s = (request.get_json(silent=True) or {}).get("status")
    a = one("SELECT * FROM ambulances WHERE id=?", (aid,))
    if not a:
        return err("Ambulance not found.", 404)
    allowed = {"available", "en_route", "on_scene", "transporting", "at_hospital", "offline"}
    if s not in allowed:
        return err("Invalid status.", 422)
    if a["incident_id"] and s in ("available", "offline"):
        return err("Ambulance is attached to an open case. Close the case to release it.", 409)
    db = get_db()
    db.execute("UPDATE ambulances SET status=?, updated_at=? WHERE id=?", (s, iso(now()), aid))
    db.commit()
    return jsonify({"ok": True})


@app.get("/api/hospitals")
def hospitals():
    return jsonify(rows("SELECT * FROM hospitals ORDER BY id"))


@app.post("/api/hospitals/<hid>/readiness")
def hospital_update(hid):
    bad = need_role("hospital")
    if bad:
        return bad
    d = request.get_json(silent=True) or {}
    if d.get("ed_readiness") not in ("Ready", "Limited", "At capacity") or d.get("trauma_status") not in ("Available", "Limited", "Unavailable"):
        return err("Invalid readiness values.", 422)
    if not one("SELECT 1 x FROM hospitals WHERE id=?", (hid,)):
        return err("Hospital not found.", 404)
    db = get_db()
    ts = iso(now())
    role = DEMO_USERS[session["role"]]["label"]
    db.execute("UPDATE hospitals SET ed_readiness=?, trauma_status=?, updated_at=?, updated_by=? WHERE id=?",
               (d["ed_readiness"], d["trauma_status"], ts, role, hid))
    db.execute("INSERT INTO hospital_history(hospital_id,ts,ed_readiness,trauma_status) VALUES(?,?,?,?)",
               (hid, ts, d["ed_readiness"], d["trauma_status"]))
    db.commit()
    return jsonify({"ok": True})


@app.get("/api/notifications")
def notifications():
    return jsonify(rows("SELECT * FROM notifications ORDER BY id DESC LIMIT 30"))


@app.post("/api/notifications/<int:nid>/ack")
def ack(nid):
    bad = need_role("dispatcher", "hospital")
    if bad:
        return bad
    db = get_db()
    db.execute("UPDATE notifications SET acknowledged=1 WHERE id=?", (nid,))
    db.commit()
    return jsonify({"ok": True})


@app.get("/api/timeline")
def timeline():
    return jsonify(rows("""SELECT e.*, i.zone, i.urgency FROM case_events e JOIN incidents i ON i.id=e.incident_id
                           ORDER BY e.ts DESC, e.id DESC LIMIT 25"""))


@app.post("/api/simulate/tick")
def tick():
    """Prototype simulation: moves en-route ambulances toward their incident; marks arrival."""
    db = get_db()
    moved = []
    for a in rows("SELECT a.*, i.lat ilat, i.lng ilng FROM ambulances a JOIN incidents i ON i.id=a.incident_id WHERE a.status='en_route'"):
        d = km((a["lat"], a["lng"]), (a["ilat"], a["ilng"]))
        if d < 0.15:
            db.execute("UPDATE ambulances SET lat=?, lng=?, status='on_scene', updated_at=? WHERE id=?",
                       (a["ilat"], a["ilng"], iso(now()), a["id"]))
        else:
            f = 0.3
            db.execute("UPDATE ambulances SET lat=?, lng=?, updated_at=? WHERE id=?",
                       (a["lat"] + (a["ilat"] - a["lat"]) * f, a["lng"] + (a["ilng"] - a["lng"]) * f, iso(now()), a["id"]))
        moved.append(a["id"])
    db.commit()
    return jsonify({"ok": True, "moved": moved})


# ------------------------------------------------------------------ dashboard + analytics
@app.get("/api/dashboard")
def dashboard():
    c = lambda sql: get_db().execute(sql).fetchone()[0]
    hosp = rows("SELECT ed_readiness, COUNT(*) n FROM hospitals GROUP BY ed_readiness")
    return jsonify({
        "total_incidents": c("SELECT COUNT(*) FROM incidents"),
        "active_cases": c("SELECT COUNT(*) FROM incidents WHERE status='active'"),
        "ambulances_available": c("SELECT COUNT(*) FROM ambulances WHERE status='available'"),
        "ambulances_total": c("SELECT COUNT(*) FROM ambulances"),
        "pending_notifications": c("SELECT COUNT(*) FROM notifications WHERE acknowledged=0"),
        "completed_handovers": c("SELECT COUNT(*) FROM incidents WHERE stage>=6"),
        "hospital_readiness": {r["ed_readiness"]: r["n"] for r in hosp},
        "hospitals_total": c("SELECT COUNT(*) FROM hospitals"),
        "data_notice": "All ambulances, hospitals and historical cases are SIMULATED demo data.",
    })


@app.get("/api/analytics")
def analytics():
    db = get_db()
    cat = rows("SELECT category label, COUNT(*) n FROM incidents GROUP BY category ORDER BY n DESC")
    zone = rows("SELECT zone label, COUNT(*) n FROM incidents GROUP BY zone ORDER BY n DESC")
    monthly = rows("SELECT substr(created_at,1,7) month, COUNT(*) n FROM incidents GROUP BY month ORDER BY month")
    urg = rows("SELECT COALESCE(urgency,'Unassessed') label, COUNT(*) n FROM incidents GROUP BY urgency")
    # workflow durations: average minutes between consecutive stages
    ev = rows("SELECT incident_id, stage, MIN(ts) ts FROM case_events GROUP BY incident_id, stage ORDER BY incident_id, stage")
    by = {}
    for e in ev:
        by.setdefault(e["incident_id"], {})[e["stage"]] = datetime.fromisoformat(e["ts"])
    names = ["Reported → Assessed", "Assessed → Notified", "Notified → Ambulance assigned", "Assigned → Hospital confirmed",
             "Hospital confirmed → Handover", "Handover → Closed"]
    sums, cnts = [0.0] * 6, [0] * 6
    total, tcnt = 0.0, 0
    for stages in by.values():
        for k in range(6):
            if k + 1 in stages and k + 2 in stages:
                sums[k] += (stages[k + 2] - stages[k + 1]).total_seconds() / 60
                cnts[k] += 1
        if 1 in stages and 7 in stages:
            total += (stages[7] - stages[1]).total_seconds() / 60
            tcnt += 1
    durations = [{"label": names[k], "avg_minutes": round(sums[k] / cnts[k], 1) if cnts[k] else None, "n": cnts[k]} for k in range(6)]
    amb = rows("""SELECT a.callsign label, COUNT(i.id) n FROM ambulances a LEFT JOIN incidents i ON i.ambulance_id=a.id
                  GROUP BY a.id ORDER BY a.id""")
    trend = rows("""SELECT hospital_id, substr(ts,1,7) month,
                    ROUND(AVG(CASE ed_readiness WHEN 'Ready' THEN 2 WHEN 'Limited' THEN 1 ELSE 0 END),2) score
                    FROM hospital_history GROUP BY hospital_id, month ORDER BY month""")
    names_h = {h["id"]: h["name"] for h in rows("SELECT id,name FROM hospitals")}
    for t in trend:
        t["hospital"] = names_h[t["hospital_id"]]
    return jsonify({
        "categories": cat, "zones": zone, "monthly": monthly, "urgency": urg, "durations": durations,
        "avg_total_minutes": round(total / tcnt, 1) if tcnt else None, "cases_in_average": tcnt,
        "ambulance_assignments": amb, "readiness_trend": trend,
        "notice": "Computed from SIMULATED prototype data stored in this demo database. These are not real-world performance statistics.",
    })


@app.get("/api/model")
def model_info():
    info = triage.model_status()
    info["classes"] = triage.CLASSES
    info["features"] = triage.FEATURES
    info["assessment_count"] = one("SELECT COUNT(*) n FROM assessments")["n"]
    return jsonify(info)


@app.get("/api/assessments")
def assessments():
    out = []
    for a in rows("""SELECT a.*, i.zone, i.category FROM assessments a JOIN incidents i ON i.id=a.incident_id
                     ORDER BY a.id DESC LIMIT 40"""):
        r = json.loads(a["result"])
        out.append({"id": a["id"], "incident_id": a["incident_id"], "ts": a["ts"], "zone": a["zone"], "category": a["category"],
                    "suggested_urgency": r["suggested_urgency"], "confidence": r["confidence"],
                    "overridden_to": a["overridden_to"], "override_reason": a["override_reason"]})
    return jsonify(out)


@app.get("/api/meta")
def meta():
    return jsonify({"categories": CATEGORY_LABELS, "zones": {z: {"lat": v[0], "lng": v[1]} for z, v in ZONES.items()},
                    "symptoms": triage.SYMPTOMS, "hazards": triage.HAZARDS})


@app.post("/api/admin/reset")
def reset():
    bad = need_role("admin")
    if bad:
        return bad
    init_db(force=True)
    return jsonify({"ok": True})


init_db()

if __name__ == "__main__":
    app.run(debug=False, port=int(os.environ.get("PORT", 5000)))
