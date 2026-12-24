import pytest

from fullride import ask, cv, net, server
from tests.test_server import client  # noqa: F401

CV = """An Binh Tran
an.tran@mail.example | +84 912 345 678 | 0912 345 678 | linkedin.com/in/anbinh
Date of birth: 3 February 2005
Freedonia State University, BSc History, 09.2026 - 06.2030, grade 3.6
Archive assistant (2028 - 2029), 03.2019 - 05.2021
Built a map of old trade routes. IELTS 7.5
References: AN BINH TRAN"""


def test_personal_details_are_removed_but_dates_stay():
    text = cv.clean(CV)
    for secret in ("Binh", "BINH", "mail.example", "912", "linkedin", "February 2005"):
        assert secret not in text
    for kept in ("09.2026 - 06.2030", "(2028 - 2029)", "03.2019 - 05.2021", "IELTS 7.5", "Freedonia State University"):
        assert kept in text
    assert cv.clean("Computer Science Student\nSkills").startswith("Computer Science Student")


def answer(**changes):
    empty = {name: None for name in cv.Suggestion.model_fields}
    return cv.Suggestion(**{**empty, "fields": ["history"], "lived": [], "strengths": ["Maps by an.tran@mail.example"], "background": "Built maps. Write to an.tran@mail.example.", **changes})


def test_numbers_the_cv_does_not_state_are_dropped(monkeypatch):
    prompts = []
    monkeypatch.setattr(ask, "ask", lambda prompt, schema, web=False: prompts.append((prompt, web)) or answer(
        grade=3.6, grade_scale=4.0, english_score=7.5, graduation_date="2030-06-30", work_hours=1920))
    found = cv.suggest(CV)
    assert found["grade"] == 3.6 and "grade_scale" not in found and found["english_score"] == 7.5 and found["work_hours"] == 1920
    assert found["graduation_date"] == "2030-06-30" and "mail.example" not in found["background"] + found["strengths"][0]
    assert "Binh" not in prompts[0][0] and prompts[0][1] is False
    monkeypatch.setattr(ask, "ask", lambda *a, **k: answer(graduation_date="2033-06-30"))
    assert "graduation_date" not in cv.suggest(CV)


def test_cv_upload(client, monkeypatch):  # noqa: F811
    assert "Binh" not in client.post("/api/cv/text", content=CV.encode()).json()["text"]
    assert client.post("/api/cv/text", content=b"PK\x03\x04\xff\xfe").status_code == 400
    assert client.post("/api/cv/text", content=b"%PDF-broken").status_code == 400
    assert "scan" in client.post("/api/cv/text", content=b"short").json()["detail"]
    monkeypatch.setattr(server.config, "CV_MAX_BYTES", 50)
    assert client.post("/api/cv/text", content=CV.encode()).status_code == 413
    assert client.post("/api/cv/text", content=CV.encode(), headers={"X-Session-Token": "x"}).status_code == 403
    monkeypatch.setattr(ask, "ask", lambda *a, **k: answer())
    assert client.post("/api/cv/read", json={"text": CV}).json()["fields"] == ["history"]
    assert client.get("/api/state").json()["profile"] is None  # suggestions are never saved


def test_pdf_text_goes_through_the_same_cleaning(monkeypatch):
    monkeypatch.setattr(net, "pdf_text", lambda body: CV)
    assert "Binh" not in cv.text_of(b"%PDF-1.7")
