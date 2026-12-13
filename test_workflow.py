"""End-to-end test of the crash-to-care workflow. Run: python tests/test_workflow.py"""
import os, sys, tempfile
os.environ["VITALINK_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as A

c = A.app.test_client()
def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    return bool(cond)
results = []

# validation
r = c.post("/api/incidents", json={"location": "x"})
results.append(ok(r.status_code == 422 and "location" in r.json["fields"] and "category" in r.json["fields"], "validation rejects bad report"))
r = c.post("/api/incidents", json={"location": "Test junction", "zone": "Guindy", "category": "two_wheeler", "people_affected": 2,
    "description": "Rider down, not responding and heavy bleeding", "symptoms": [], "hazards": []})
results.append(ok(r.status_code == 201 and r.json["id"].startswith("VL-"), "valid report saved with auto ID " + r.json.get("id", "")))
iid = r.json["id"]; a = r.json["assessment"]
results.append(ok(a["suggested_urgency"] in ("High", "Critical") and "unconscious" in a["detected_symptoms"], f"AI flags red flags from text -> {a['suggested_urgency']}"))
results.append(ok(a["contributing_factors"] and a["disclaimer"], "explanation + disclaimer present"))
r = c.post("/api/incidents", json={"location": "Quiet road", "zone": "Adyar", "category": "car", "people_affected": 1, "description": "Minor scrape, nobody hurt at all"})
results.append(ok(any("GPS" in m for m in r.json["assessment"]["missing_information"]), "missing information (no GPS) reported"))

# permission checks
results.append(ok(c.post(f"/api/incidents/{iid}/notify").status_code == 403, "notify blocked when not signed in"))
results.append(ok(c.post("/api/login", json={"role": "dispatcher", "pin": "bad"}).status_code == 401, "bad PIN rejected"))
c.post("/api/login", json={"role": "dispatcher", "pin": "1111"})
results.append(ok(c.post(f"/api/incidents/{iid}/assign", json={"ambulance_id": "A1"}).status_code == 409, "cannot skip workflow stages"))
results.append(ok(c.post(f"/api/incidents/{iid}/notify").status_code == 200, "stage 3 notify"))
results.append(ok(c.post(f"/api/incidents/{iid}/assign", json={"ambulance_id": "A7"}).status_code == 409, "offline ambulance refused"))
results.append(ok(c.post(f"/api/incidents/{iid}/assign", json={"ambulance_id": "A1"}).status_code == 200, "stage 4 assign A1"))
results.append(ok(c.post(f"/api/incidents/{iid}/hospital", json={"hospital_id": "H4"}).status_code == 409, "at-capacity hospital refused"))
results.append(ok(c.post(f"/api/incidents/{iid}/hospital", json={"hospital_id": "H1"}).status_code == 200, "stage 5 hospital"))
results.append(ok(c.post(f"/api/incidents/{iid}/handover").status_code == 200, "stage 6 handover"))
results.append(ok(c.post(f"/api/incidents/{iid}/close").status_code == 200, "stage 7 close"))
d = c.get(f"/api/incidents/{iid}").json
results.append(ok(d["status"] == "closed" and len(d["events"]) == 7, "7 timeline events, closed"))
results.append(ok([x for x in c.get("/api/ambulances").json if x["id"] == "A1"][0]["status"] == "available", "ambulance released"))
# override
r2 = c.post("/api/incidents", json={"location": "Override test", "zone": "Adyar", "category": "car", "people_affected": 1, "description": "Car hit a divider, driver shaken"})
results.append(ok(c.post(f"/api/incidents/{r2.json['id']}/override", json={"urgency": "High", "reason": "Dispatcher call-back"}).status_code == 200, "dispatcher override recorded"))
# hospital permissions
results.append(ok(c.post("/api/hospitals/H1/readiness", json={"ed_readiness": "Limited", "trauma_status": "Limited"}).status_code == 403, "dispatcher cannot edit hospital"))
c.post("/api/logout"); c.post("/api/login", json={"role": "hospital", "pin": "2222"})
results.append(ok(c.post("/api/hospitals/H1/readiness", json={"ed_readiness": "Limited", "trauma_status": "Limited"}).status_code == 200, "hospital coordinator updates readiness"))
# analytics + sim
an = c.get("/api/analytics").json
results.append(ok(an["categories"] and an["durations"][0]["n"] > 0 and "SIMULATED" in an["notice"], "analytics computed + labelled simulated"))
results.append(ok(c.get("/api/model").json["available"], "model loaded"))
for p in ("/", "/platform", "/static/js/app.js", "/static/css/style.css"):
    results.append(ok(c.get(p).status_code == 200, f"GET {p}"))
print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
