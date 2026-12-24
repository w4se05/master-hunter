import unicodedata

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


CV_VI = """CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM
Độc lập - Tự do - Hạnh phúc
SƠ YẾU LÝ LỊCH
1. Họ và tên: Nguyễn Văn Mẫu Giới tính: Nam
2. Địa chỉ thường trú: 12 Đường Ví Dụ,
Phường Thử, Quận 1
II. HỌC VẤN
Trường Đại học Ví Dụ, 09/2019 - 06/2023
Đồ án: Nguyễn Văn Mẫu, NGUYEN VAN MAU
III. NGƯỜI THAM CHIẾU
Trần Thị Thử, Trưởng phòng
Công ty Giả Định
IV. KỸ NĂNG MỀM
Làm việc nhóm"""


def test_name_address_and_referees_are_removed_from_a_vietnamese_cv():
    text = cv.clean(CV_VI)
    for secret in ("Mẫu", "MAU", "Ví Dụ,\n", "12 Đường", "Phường", "Trần", "Giả Định"):
        assert secret not in text
    for kept in ("SƠ YẾU LÝ LỊCH", "Trường Đại học Ví Dụ, 09/2019 - 06/2023", "Đồ án", "KỸ NĂNG MỀM\nLàm việc nhóm"):
        assert kept in text
    assert cv.clean(text) == text  # it runs again on the text the user has checked
    assert cv.clean(unicodedata.normalize("NFD", CV_VI)) == text  # some PDFs store the accents separately


@pytest.mark.parametrize("top", ["CURRICULUM VITAE\nNguyễn Văn Mẫu", "Resume\nSoftware Engineer\nNguyễn Văn Mẫu | Hà Nội", "SO YEU LY LICH\nHo va ten:\nNguyễn Văn Mẫu",
                                 "CV - Nguyễn Văn Mẫu", "HỒ SƠ XIN VIỆC\nHà Nội\nNGUYỄN VĂN MẪU"])
def test_the_name_is_found_below_a_heading(top):
    text = cv.clean(top + "\nEducation\nFreedonia State\nSigned: nguyễn văn mẫu")
    assert "mẫu" not in text.lower() and "Education\nFreedonia State\nSigned: [removed]" in text


def test_a_school_below_a_heading_is_not_taken_for_the_name():
    for text in ("CURRICULUM VITAE\nEDUCATION\nFreedonia State", "CV\nHọc vấn\nTrường Quốc Tế Ví Dụ"):
        assert cv.clean(text) == text
    assert cv.clean("CV\nĐỗ An\nĐồ án tốt nghiệp") == "CV\n[removed]\nĐồ án tốt nghiệp"


@pytest.mark.parametrize("raw, cleaned", [
    ("Address: 12 Example Street, Freedonia City | IELTS 7.5", "[removed] | IELTS 7.5"),
    ("Home address\n12 Example Street\nSkills", "[removed]\nSkills"),
    ("Address:\nEducation", "[removed]\nEducation"),
    ("Address: 2019 Example Street; Nationality: Freedonian", "[removed]; Nationality: Freedonian"),
    ("Acme, address: 5 Example Road, 03.2019 - 05.2021", "Acme, [removed] 03.2019 - 05.2021"),
    ("Addressed customer needs", "Addressed customer needs"),
    ("References\nMax Muster\nResearch Manager, Acme\nLanguages: English", "[removed]\nLanguages: English"),
    ("Referee 1: Max Muster\nEve Example\nClerk at Acme, Mar 2019 - May 2021", "[removed]\nClerk at Acme, Mar 2019 - May 2021"),
    ("References: available upon request\nBuilt a map", "References: available upon request\nBuilt a map"),
])
def test_addresses_and_referees_go_and_the_rest_stays(raw, cleaned):
    assert cv.clean("Skills\n" + raw) == "Skills\n" + cleaned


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
