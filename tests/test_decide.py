from datetime import date

import pytest

from fullride.decide import Need, Round, add_months, decide, first_round, work_ready
from fullride.profile import Profile

TODAY = date(2030, 1, 10)
HOME = {"names": ["Freedonia", "Freedonian"], "groups": ["developing country"], "outside_groups": ["EU citizens"]}
LEAD = {"name": "Northlake Award", "country": "Northlake"}
WINTER = Round(date(2030, 1, 15), date(2030, 1, 15), date(2030, 9, 1), 2030)


def claim(field, value, intake=2030, label=None, official=True, quote=None, status="ok", url="https://a.example"):
    return {"field": field, "value": value, "quote": quote or f"{field} is {value}", "url": url, "label": label,
            "intake": intake, "official": official, "status": status, "why": None}


GOOD = [claim("level", "master"), claim("tuition", "full"), claim("living", "covered"), claim("whole_degree", "yes"),
        claim("teaching_language", "english"), claim("nationality", "all"), claim("deadline", "2030-03-01"),
        claim("study_start", "2030-09-01"), claim("degree_needed_by", "start"), claim("offers_full", "yes"),
        claim("requirements_list", "yes")]


def without(*names):
    return [c for c in GOOD if c["field"] not in names]


def person(**changes):
    return Profile(**{"graduation_date": "2030-06-30", "fields": ["history"], "nationality": "Freedonia", **changes})


def run(claims=GOOD, profile=None, today=TODAY, **more):
    return decide(LEAD, claims, profile or person(), HOME, today, **more)


def status(result, rule_id):
    return next(r["status"] for r in result["rules"] if r["id"] == rule_id)


# ---------- dates ----------

def test_degree_needed_at_deadline_moves_to_next_year():
    r = first_round([WINTER], date(2030, 6, 30), Need("deadline"), TODAY)
    assert r.closes == date(2031, 1, 15) and r.projected


def test_degree_needed_at_start_keeps_this_round():
    r = first_round([WINTER], date(2030, 6, 30), Need("start"), TODAY)
    assert r.closes == date(2030, 1, 15) and not r.projected


def test_degree_needed_on_a_fixed_day():
    fixed = Need("fixed", (5, 31), 0)
    assert first_round([WINTER], date(2030, 5, 31), fixed, TODAY).closes == date(2030, 1, 15)
    assert first_round([WINTER], date(2030, 6, 1), fixed, TODAY).closes == date(2031, 1, 15)


def test_intake_without_a_start_date_is_not_offered_to_later_graduates():
    unknown_start = [c for c in GOOD if c["field"] not in ("study_start", "degree_needed_by")]
    assert run(unknown_start, person(graduation_date="2030-06-30"))["round"]["intake"] == 2030
    assert run(unknown_start, person(graduation_date="2030-11-30"))["round"]["intake"] == 2031


def test_today_is_the_deadline_still_counts():
    assert first_round([WINTER], date(2029, 6, 30), Need("deadline"), date(2030, 1, 15)).closes == date(2030, 1, 15)
    assert first_round([WINTER], date(2029, 6, 30), Need("deadline"), date(2030, 1, 16)).closes == date(2031, 1, 15)


def test_work_before_and_after_the_degree():
    graduation = date(2030, 6, 30)
    assert work_ready(graduation, 2800, 0) == date(2031, 12, 30)  # 17.5 months, rounded up to 18
    assert work_ready(graduation, 2800, 2800) == graduation
    assert work_ready(graduation, 2800, 2641) == date(2030, 7, 30)
    after = run(GOOD + [claim("work_hours", "2800 hours"), claim("work_timing", "after_degree")], person(work_hours=5000))
    before = run(GOOD + [claim("work_hours", "2800 hours"), claim("work_timing", "any_time")], person(work_hours=2800))
    assert (after["verdict"], after["round"]["deadline"]) == ("Later", "2032-03-01")
    assert (before["verdict"], before["round"]["deadline"]) == ("Later", "2031-03-01")  # ready on graduation day
    graduated = run(GOOD + [claim("work_hours", "2800 hours"), claim("work_timing", "any_time")],
                    person(work_hours=2800, graduation_date="2029-06-30"))
    assert (graduated["verdict"], graduated["round"]["deadline"]) == ("Match", "2030-03-01")


def test_leap_day():
    assert add_months(date(2032, 2, 29), 12) == date(2033, 2, 28)
    leap = Round(date(2032, 2, 29), date(2032, 2, 29), date(2032, 9, 1), 2032)
    r = first_round([leap], date(2033, 1, 1), Need("deadline"), date(2032, 3, 1))
    assert r.closes == date(2033, 2, 28) and r.projected
    yearless = without("deadline", "study_start") + [claim("deadline", "--02-29", intake=None)]
    assert run(yearless)["round"]["deadline"] == "2032-02-29"


def test_earliest_required_step_is_the_deadline():
    result = run(GOOD + [claim("step", "2030-01-20", label="University admission")])
    assert result["round"]["deadline"] == "2030-01-20" and result["round"]["closes"] == "2030-03-01"
    assert "University admission" in result["next"]
    missed = run(GOOD + [claim("step", "2030-01-05", label="University admission")])
    assert missed["round"]["deadline"] == "2031-01-05" and missed["round"]["projected"]


def test_projected_round_is_labelled_and_never_a_match():
    result = run(today=date(2030, 3, 2))
    assert result["round"]["projected"] and result["round"]["deadline"] == "2031-03-01"
    assert result["verdict"] != "Match"


def test_date_without_a_year_is_projected():
    result = run(without("deadline") + [claim("deadline", "--03-01", intake=None)])
    assert result["round"]["projected"] and result["verdict"] == "Check"


def test_tight_and_near_miss():
    assert "Tight" in run(without("degree_needed_by") + [claim("degree_needed_by", "2030-07-31")])["warnings"][0]
    miss = run(without("degree_needed_by") + [claim("degree_needed_by", "2030-05-31")])
    assert miss["verdict"] == "Later" and "30 days earlier" in miss["warnings"][-1]
    assert not run(without("degree_needed_by") + [claim("degree_needed_by", "2030-02-01")])["warnings"]


# ---------- verdicts ----------

def test_match_needs_official_words_about_the_users_intake():
    assert run()["verdict"] == "Match"
    assert run(without("offers_full"))["verdict"] == "Check"
    assert run(without("offers_full") + [claim("offers_full", "yes", intake=2029)])["verdict"] == "Check"
    assert run(without("offers_full") + [claim("offers_full", "yes", official=False)])["verdict"] == "Check"
    assert run(without("offers_full") + [claim("offers_full", "no")])["verdict"] == "No"
    both = run(GOOD + [claim("offers_full", "no")])
    assert both["verdict"] == "Check" and status(both, "round") == "unknown"


def test_unofficial_page_is_never_enough():
    result = run([{**c, "official": False} for c in GOOD])
    assert result["verdict"] == "Check"
    assert run(without("tuition") + [claim("tuition", "none", official=False)])["verdict"] == "Check"


def test_conflicting_deadlines_both_show():
    result = run(GOOD + [claim("deadline", "2030-02-15", url="https://b.example")])
    shown = {e["value"] for c in result["conflicts"] for e in c["evidence"]}
    assert shown == {"2030-03-01", "2030-02-15"} and result["verdict"] == "Check"
    assert result["round"]["deadline"] == "2030-02-15"  # plan for the earlier one until it is settled


def test_two_rounds_of_one_intake_are_not_a_conflict():
    result = run(without("deadline") + [claim("deadline", "2030-01-05", label="Round 1"),
                                        claim("deadline", "2030-03-01", label="Round 2")])
    assert not result["conflicts"] and result["round"]["deadline"] == "2030-03-01"


def test_disagreeing_pages_are_not_settled_silently():
    result = run(GOOD + [claim("tuition", "partial")])
    assert status(result, "tuition") == "unknown" and len(result["conflicts"][0]["evidence"]) == 2


def test_old_intake_is_labelled():
    old = [{**c, "intake": 2028, "value": c["value"].replace("2030", "2028")} for c in GOOD]
    result = run(old)
    assert result["old_intake"] and result["round"]["projected"] and result["verdict"] == "Check"
    assert all(e["old"] for r in result["rules"] for e in r["evidence"])


@pytest.mark.parametrize("extra, change, rule_id", [
    (claim("age_limit", "under 30"), {"birth_date": "2005-01-01"}, "age"),
    (claim("residence_limit", "max 12 months in Northlake"), {"lived": [{"country": "Northlake", "months": 3}]}, "residence"),
    (claim("grade_rule", "3.0 of 4.0"), {"grade": 3.5, "grade_scale": 4}, "grade"),
    (claim("grade_rule", "top 10%"), {"class_rank_percent": 5}, "grade"),
    (claim("english_score", "IELTS 6.5"), {"english_test": "IELTS", "english_score": 7}, "english"),
    (claim("work_hours", "100 hours"), {"work_hours": 0}, "work"),
])
def test_empty_profile_field_is_unknown_and_named(extra, change, rule_id):
    empty = run(GOOD + [extra])
    assert status(empty, rule_id) == "unknown" and empty["verdict"] in ("Check", "Later")
    assert "to your profile" in empty["next"]
    assert status(run(GOOD + [extra], person(**change)), rule_id) == "pass"


@pytest.mark.parametrize("rule, grade, best, expected", [
    ("3.0 of 4.0", 2.9, 4, "fail"), ("3.0 of 4.0", 3.0, 4, "pass"), ("3.0 of 4.0", 9, 4, "unknown"),
    ("2.5 of 1.0", 1.7, 1, "pass"), ("2.5 of 1.0", 3.0, 1, "fail"), ("3.0 of 4.0", 8, 10, "unknown"),
])
def test_grade_scales(rule, grade, best, expected):
    result = run(GOOD + [claim("grade_rule", rule)], person(grade=grade, grade_scale=best))
    assert status(result, "grade") == expected


def test_opening_date_never_follows_the_deadline():
    result = run(without("deadline") + [claim("deadline", "2029-09-01"), claim("deadline", "2030-01-15"),
                                        claim("opening_date", "2030-01-07")])
    assert result["round"]["deadline"][5:] == "09-01" and result["round"]["opens"] is None


def test_empty_nationality_is_unknown():
    limited = without("nationality") + [claim("nationality", "only: Freedonia, Sylvania",
                                              quote="citizens of Freedonia or Sylvania")]
    assert status(run(limited, person(nationality="")), "nationality") == "unknown"
    assert status(run(limited), "nationality") == "pass"


@pytest.mark.parametrize("value, quote, expected", [
    ("only: Sylvania", "Open to citizens of Sylvania", "fail"),
    ("except: Freedonia", "Everyone but Freedonian citizens", "fail"),
    ("except: Sylvania", "Everyone but citizens of Sylvania", "pass"),
    ("group: developing countries", "Applicants from a developing country", "pass"),
    ("group: EU", "Only EU citizens may apply", "fail"),
    ("group: partner states", "Applicants from partner states", "unknown"),
])
def test_nationality(value, quote, expected):
    result = run(without("nationality") + [claim("nationality", value, quote=quote)])
    assert status(result, "nationality") == expected


def test_country_elsewhere_on_the_page_blocks_a_false_no():
    result = run(without("nationality") + [claim("nationality", "only: Sylvania", quote="citizens of Sylvania")],
                 pages=[{"url": "https://a.example", "text": "Eligible: Sylvania, Ruritania, Freedonia"}])
    assert status(result, "nationality") == "unknown"


def test_age_is_checked_on_the_right_day():
    limit = [claim("age_limit", "under 25")]
    turning = person(birth_date="2005-05-01")  # 24 at the deadline, 25 at the start
    assert status(run(GOOD + limit + [claim("age_date", "deadline")], turning), "age") == "pass"
    assert status(run(GOOD + limit + [claim("age_date", "start")], turning), "age") == "fail"
    assert status(run(GOOD + limit, turning), "age") == "unknown"
    assert status(run(GOOD + [claim("age_limit", "born after 2005-05-01")], turning), "age") == "pass"


def test_small_stipend_fails_against_official_living_cost():
    money = without("living") + [claim("living", "covered"), claim("living_amount", "200 EUR month")]
    cost = {"monthly": 900.0, "currency": "EUR", "quote": "about 900 EUR", "url": "https://gov.example"}
    assert run(money, cost=cost)["verdict"] == "No"
    assert run(without("living") + [claim("living_amount", "1000 EUR month")], cost=cost)["verdict"] == "Match"
    word = without("living") + [claim("living", "partial")]  # "a contribution towards living costs"
    assert status(run(word, cost=cost), "living") == "fail"
    assert status(run(word + [claim("living_amount", "1000 EUR month")], cost=cost), "living") == "pass"
    assert run(without("living") + [claim("living_amount", "1000 EUR month")])["verdict"] == "Check"


@pytest.mark.parametrize("field, value", [
    ("level", "phd"), ("tuition", "partial"), ("living", "none"), ("whole_degree", "no"),
    ("teaching_language", "other"), ("other_language", "compulsory_year: sylvanian"), ("field_limit", "no: farming")])
def test_one_failed_rule_is_a_no_with_its_quote(field, value):
    result = run(without(field) + [claim(field, value)])
    failed = [r for r in result["rules"] if r["status"] == "fail"]
    assert result["verdict"] == "No" and failed[0]["evidence"][0]["quote"]


def test_excluded_country_and_second_check():
    assert run(profile=person(excluded_countries=["northlake"]))["verdict"] == "No"
    doubt = {"quote": "Fee waivers only this year", "url": "https://a.example", "explanation": "fee waiver only"}
    result = run(problems=[doubt])
    assert result["verdict"] == "Check" and "fee waiver only" in result["next"]


def test_silence_on_core_rules_is_unknown():
    for name in ("level", "tuition", "living", "whole_degree", "teaching_language", "nationality", "deadline",
                 "degree_needed_by"):
        assert run(without(name))["verdict"] == "Check", name


def test_silence_about_limits_only_passes_when_the_requirements_were_read():
    result = run(without("requirements_list"))
    assert result["verdict"] == "Check" and status(result, "work") == "unknown"
    assert "full list of requirements" in result["why"]


def test_telltale_words_stop_silence_from_passing():
    page = {"url": "https://a.example", "text": "Money\nSylvanian language training (1 year) + master's degree (2 years)"}
    result = run(pages=[page])
    rule = next(r for r in result["rules"] if r["id"] == "other_language")
    assert rule["status"] == "unknown" and "language training" in rule["evidence"][0]["quote"]
    assert status(result, "work") == "pass" and result["verdict"] == "Check"


def test_a_small_fee_is_accepted_and_shown():
    result = run(without("tuition") + [claim("tuition", "small_fee")])
    assert result["verdict"] == "Match" and "small fee" in result["money"] and "small fee" in result["warnings"][0]
