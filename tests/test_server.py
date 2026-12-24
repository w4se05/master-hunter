import json

import pytest
from fastapi.testclient import TestClient

from fullride import calendar_file, config, db, pipeline, server

PERSON = {"graduation_date": "2030-06-30", "fields": ["history"]}
RESULT = {"verdict": "Check", "why": "w", "money": "m", "warnings": [], "old_intake": False, "rules": [], "conflicts": [],
          "documents": [], "rejected": [], "next": "Read the page.", "checked": "2030-01-01T00:00:00+00:00",
          "round": {"deadline": "2031-03-01", "closes": "2031-03-01", "projected": True, "days_left": 1, "steps": []}}


@pytest.fixture
def client():
    with TestClient(server.app, base_url=f"http://127.0.0.1:{config.PORT}", headers={"X-Session-Token": server.TOKEN}) as c:
        yield c


def add_run(*leads, status="done"):
    run_id = db.execute("INSERT INTO runs (mode, started, status, stage, profile, state) VALUES ('quick', ?, ?, 'done', ?, '{}')",
                        db.now(), status, json.dumps(PERSON))
    for key, verdict in leads:
        db.execute("INSERT INTO leads (run_id, key, name, url, angle, stage, result) VALUES (?, ?, ?, 'https://a.example', 1, 'done', ?)",
                   run_id, key, key.title(), json.dumps({**RESULT, "verdict": verdict}))
    return run_id


def test_only_our_own_page_is_answered(client):
    assert client.get("/api/state", headers={"Host": "evil.example"}).status_code == 403
    assert client.get("/api/state", headers={"Origin": "http://evil.example"}).status_code == 403
    assert client.get("/api/state", headers={"Origin": "null"}).status_code == 403
    assert client.get("/api/state", headers={"Origin": f"http://127.0.0.1:{config.PORT}"}).status_code == 200


def test_every_change_needs_the_token(client):
    changing = [(m, r.path) for r in server.app.routes for m in getattr(r, "methods", None) or [] if m not in ("GET", "HEAD")]
    assert len(changing) >= 8
    for method, path in changing:
        for token in ("", "wrong", "\u00e9".encode()):
            assert client.request(method, path.replace("{run_id}", "1").replace("{lead_id}", "1"), json={},
                                  headers={"X-Session-Token": token}).status_code == 403, path


def test_page_carries_token_and_strict_policy(client):
    page = client.get("/")
    assert server.TOKEN in page.text and "script-src 'self'" in page.headers["content-security-policy"]


def test_profile_needs_two_fields_and_names_the_bad_ones(client):
    bad = client.put("/api/profile", json={"fields": []})
    assert bad.status_code == 422 and {e["loc"][1] for e in bad.json()["detail"]} == {"graduation_date", "fields"}
    assert client.post("/api/runs", json={"mode": "quick"}).status_code == 400
    assert client.put("/api/profile", json=PERSON).status_code == 200
    assert client.get("/api/state").json()["profile"]["nationality"] == ""


def test_run_starts_once(client, monkeypatch):
    client.put("/api/profile", json=PERSON)
    monkeypatch.setattr(pipeline, "active", lambda: True)
    assert client.post("/api/runs", json={"mode": "quick"}).status_code == 409


def test_changes_since_the_last_run(client):
    add_run(("alpha", "Check"), ("bravo", "Check"), ("delta", "No"))
    data = client.get(f"/api/runs/{add_run(('alpha', 'Check'), ('bravo', 'Match'), ('echo', 'Later'))}").json()
    assert [(r["name"], r["verdict"], r.get("change")) for r in data["results"]] == \
        [("Bravo", "Match", "Changed, was Check"), ("Alpha", "Check", None), ("Echo", "Later", "New")]
    assert data["not_found_this_time"] == ["Delta"]


def test_best_fit_comes_first_and_a_no_last(client):
    run_id = add_run(("weak", "Match"), ("strong", "Later"), ("old", "Check"), ("no", "No"))
    for key in ("weak", "strong", "no"):
        fit = {"level": "strong" if key == "no" else key, "why": "", "points": [], "gap": None}
        db.execute("UPDATE leads SET result = json_set(result, '$.fit', json(?)) WHERE key = ?", json.dumps(fit), key)
    assert [r["key"] for r in client.get(f"/api/runs/{run_id}").json()["results"]] == ["strong", "old", "weak", "no"]


def test_an_open_scholarship_ranks_as_its_best_programme(client):
    run_id = add_run(("good", "Check"), ("open", "Check"))
    programme = {"name": "MA", "university": "U", "level": "strong", "why": "", "points": []}
    for key, extra in (("good", {"fit": {"level": "good"}}), ("open", {"fit": {"level": "open"}, "programmes": [programme]})):
        db.execute("UPDATE leads SET result = json_patch(result, ?) WHERE key = ?", json.dumps(extra), key)
    first = client.get(f"/api/runs/{run_id}").json()["results"][0]
    assert first["key"] == "open" and first["programmes"] == [{"name": "MA", "university": "U", "level": "strong"}]


def test_progress_stream_ends(client):
    run_id = add_run()
    db.execute("INSERT INTO events (run_id, at, text) VALUES (?, ?, 'Hello')", run_id, db.now())
    text = client.get(f"/api/runs/{run_id}/events").text
    assert '"text": "Hello"' in text and "event: end" in text


def test_tracking_and_calendar(client):
    lead = client.get(f"/api/runs/{add_run(('alpha', 'Check'))}").json()["results"][0]["id"]
    client.post(f"/api/leads/{lead}/track")
    assert client.get(f"/api/leads/{lead}").json()["tracked"]
    item = client.get("/api/tracked").json()["items"][0]
    assert item["projected"] == 1 and item["date"] == "2031-03-01"
    assert "Projected\\, not confirmed: Alpha" in client.get("/api/calendar.ics").text
    client.put("/api/tracked/alpha", json={"status": "Applied", "date": "2031-02-01", "notes": "n"})
    item = client.get("/api/tracked").json()["items"][0]
    assert (item["status"], item["projected"]) == ("Applied", 0)
    client.delete("/api/tracked/alpha")
    assert not client.get("/api/tracked").json()["items"]


def test_calendar_text_is_escaped_and_folded():
    text = calendar_file.build([{"key": "k", "name": "Ä" * 80 + "; a, b", "date": "2031-12-31", "projected": 0, "next_action": "x",
                                 "status": "Applied", "notes": "one\ntwo\r\nEND:VEVENT", "url": "https://a.example"}])
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n")) and "\\; a\\, b" in text.replace("\r\n ", "")
    assert text.count("\r\nEND:VEVENT") == 1 and "DTEND;VALUE=DATE:20320101" in text


def test_recheck_reports_problems_in_plain_words(client, monkeypatch):
    lead = client.get(f"/api/runs/{add_run(('alpha', 'Check'))}").json()["results"][0]["id"]
    monkeypatch.setattr(pipeline.engine, "online", lambda: False)
    reply = client.post(f"/api/leads/{lead}/recheck")
    assert reply.status_code == 502 and "internet" in reply.json()["detail"]
    assert client.get(f"/api/leads/{lead}").json()["result"]["verdict"] == "Check"
