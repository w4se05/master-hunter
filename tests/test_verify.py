import pytest

from fullride.verify import check_claims, check_date, check_value, looks_official, numbers, says_english

PAGE = {"url": "https://award.example/apply", "title": "Apply", "text":
        "The Northlake Award pays full tuition.\nIt also pays NLD 1,200 per month.\n"
        "Applications close on 15\nth\nJanuary 2030 | at “noon”."}


def one(field, value, quote, url="https://award.example/apply", official=("award.example",)):
    return check_claims([{"field": field, "value": value, "quote": quote, "source_url": url}], [PAGE], set(official))[0]


def test_real_quote_survives_spaces_quotes_and_case():
    assert one("deadline", "2030-01-15", 'applications close on 15th January 2030 at "noon"')["status"] == "ok"


def test_made_up_quote_is_rejected():
    claim = one("living", "covered", "The award covers all living costs")
    assert claim["status"] == "rejected" and "not on the saved page" in claim["why"]
    assert one("tuition", "full", "")["status"] == "rejected"


def test_value_must_match_quote():
    assert one("deadline", "2030-01-16", "Applications close on 15th January 2030")["status"] == "rejected"
    assert one("living_amount", "1300 NLD month", "It also pays NLD 1,200 per month")["status"] == "rejected"
    assert one("living_amount", "1200 EUR month", "It also pays NLD 1,200 per month")["status"] == "rejected"
    assert one("living_amount", "1200 NLD month", "It also pays NLD 1,200 per month")["value"] == "1200 NLD month"


def test_official_depends_on_the_page_that_holds_the_quote():
    assert one("tuition", "full", "pays full tuition")["official"]
    assert not one("tuition", "full", "pays full tuition", official=["other.example"])["official"]
    # Claiming an official address does not help when the quote is on another page.
    wrong = one("tuition", "full", "pays full tuition", url="https://gov.example/x", official=["gov.example"])
    assert wrong["url"] == PAGE["url"] and not wrong["official"]


@pytest.mark.parametrize("value, quote, expected", [
    ("2030-01-15", "by 15 January 2030", "2030-01-15"), ("2030-01-15", "by January 15, 2030", "2030-01-15"),
    ("2030-01-15", "by 15.01.2030", "2030-01-15"), ("2030-01-15", "by 2030-01-15", "2030-01-15"),
    ("2030-01-15", "until 15. Januar 2030", "2030-01-15"), ("2030-02-01", "avant le 1er février 2030", "2030-02-01"),
    ("2030-03-15", "trước ngày 15 tháng 3 năm 2030", "2030-03-15"), ("2030-03-15", "2030年3月15日", "2030-03-15"),
    ("2030-01-15", "by 15 January", "--01-15"), ("01-15", "by 15 January", "--01-15"),
    ("2030-11-01", "from 1 to 15 November 2030", "2030-11-01"),
    ("2030-04-03", "by 03/04/2030", None), ("2030-04-13", "by 13/04/2030", "2030-04-13"),
    ("2030-01-05", "by 15 January 2030", None), ("2030-01-15", "in 2030", None), ("2030-02-30", "30 February 2030", None),
    ("2030-09", "starts in September 2030", "2030-09"), ("2030-09", "autumn semester 2030", "2030-09"),
    ("2030-09", "starts in 2030", None), ("soon", "soon", None),
])
def test_dates(value, quote, expected):
    assert check_date(value, quote) == expected


def test_numbers_and_ranges():
    assert {1200, 43700, 6.5} <= numbers("EUR 1.200, HUF 43 700 and a 6,5")
    assert check_value("age_limit", "under 35", "applicants must be under 35 years") and \
        not check_value("age_limit", "under 30", "applicants must be under 35 years")
    assert check_value("residence_limit", "max 12 months in Northlake", "no longer than twelve months")
    assert check_value("intake", "2030", "academic year 2030/31") and not check_value("intake", "2031", "in 2030")
    assert check_value("tuition", "mostly", "mostly paid") is None
    assert check_value("grade_rule", "3.0 of 4.0", "a GPA of 3.0 on a 4-point scale")


def test_an_english_test_is_not_another_language():
    assert check_value("other_language", "required: English", "Proof of English language proficiency") is None
    assert check_value("other_language", "required", "Proof of English language proficiency") is None
    assert check_value("other_language", "required: 영어", "영어 능력 시험 성적") is None
    assert check_value("other_language", "compulsory_year: Sylvanian", "one year of Sylvanian language training")
    assert check_value("other_language", "compulsory_year: 한국어", "한국어 연수 1년") == "compulsory_year: 한국어"


@pytest.mark.parametrize("url, names, expected", [
    ("https://www.education.gov.xx/award", ["Anything"], True), ("https://uni.ac.xx/a", ["x"], True),
    ("https://northlake.example", ["Northlake Award"], True), ("https://nif.example", ["Northlake Innovation Fund"], True),
    ("https://best-scholarships.example", ["Northlake International Scholarship"], False),
    ("https://datx.uni.example/apply", ["Data and Texts (DATX)"], True),
    ("https://notgov.example", ["Northlake Award"], False), ("ftp:/bad", ["bad"], False)])
def test_who_owns_a_site(url, names, expected):
    assert looks_official(url, *names) is expected


@pytest.mark.parametrize("value, quote, kept", [
    ("limited number", "Awarded to a limited number of students", False),
    ("no: Maritime Policy, Laws", "Both courses are delivered by the national centre, as below", False),
    ("no: economics", "The Graduate School of Economics holds a special recruitment", True),
    ("yes: history", "Open to all applicants in the arts", True),
    ("all", "Any field of study", True)])
def test_a_field_limit_must_be_named_in_its_quote(value, quote, kept):
    assert bool(check_value("field_limit", value, quote)) == kept


@pytest.mark.parametrize("quote, kept", [
    ("Students pay only a registration fee of €250 per year", True),
    ("only a symbolic fee is charged", True),
    ("a semester contribution of 300 EUR", True),
    ("the remaining fee is €2,000 per year", False),
    ("the student pays 4.500 euros", False),
    ("Up to 90% of the tuition fee", False),
    ("covers part of the tuition fee", False)])
def test_a_small_fee_must_be_small(quote, kept):
    assert bool(check_value("tuition", "small_fee", quote)) == kept


@pytest.mark.parametrize("quote, kept", [
    ("All programmes are taught in English", True), ("The language of the program is English.", True),
    ("the language of instruction is entirely English", True), ("Syllabus (Please write in English)", False),
    ("Taught in German", False), (None, False)])
def test_english_teaching_needs_words_about_teaching(quote, kept):
    assert says_english(quote) == kept
