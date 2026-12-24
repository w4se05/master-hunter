"""Stage F: rules and dates. Plain Python, no model, no clock (today is passed in)."""
import calendar
import math
import re
from dataclasses import asdict, dataclass, field, replace
from datetime import date, timedelta

from . import config
from .profile import Profile
from .verify import plain

PASS, FAIL, UNKNOWN = "pass", "fail", "unknown"


# ---------- dates ----------

def add_months(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    year, month = divmod(index, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def shift_years(day: date | None, years: int) -> date | None:
    return add_months(day, years * 12) if day else None


TWO_READINGS = "Two readings disagree, so read the quote yourself. "


def work_ready(graduation: date, needed: float, counted: float) -> date:
    return add_months(graduation, math.ceil(max(0.0, needed - counted) / config.HOURS_PER_MONTH))


@dataclass(frozen=True)
class Round:
    closes: date  # the application deadline itself
    deadline: date  # the earliest required step, which is what the user must not miss
    start: date | None = None
    intake: int | None = None
    opens: date | None = None
    projected: bool = False
    label: str | None = None
    steps: tuple = ()  # (name, date)

    def later(self, years: int) -> "Round":
        return replace(self, closes=shift_years(self.closes, years), deadline=shift_years(self.deadline, years),
                       start=shift_years(self.start, years), opens=shift_years(self.opens, years),
                       intake=self.intake + years if self.intake else None, projected=True,
                       steps=tuple((name, shift_years(day, years)) for name, day in self.steps))


@dataclass(frozen=True)
class Need:
    """When the degree must be finished: 'deadline', 'start', a fixed day given as years after closing, or unknown."""
    kind: str | None = None
    month_day: tuple[int, int] | None = None
    years_after_close: int = 0

    def day(self, r: Round) -> date | None:
        if self.kind == "deadline":
            return r.closes
        if self.kind == "fixed":
            month, day = self.month_day
            year = r.closes.year + self.years_after_close
            return date(year, month, min(day, calendar.monthrange(year, month)[1]))
        return r.start  # the best case when the page does not say


def degree_in_time(graduation: date, r: Round, need: Need) -> bool:
    day = need.day(r)
    if day:
        return graduation <= day
    # Only the intake year is known: assume the latest usual start, 1 October.
    return graduation <= date(r.intake, 10, 1) if r.intake else graduation <= r.closes


def timeline(rounds: list[Round], years: int = 8) -> list[Round]:
    """Known rounds, then the last known round of each kind repeated yearly and marked as projected."""
    result = list(rounds)
    for label in {r.label for r in rounds}:
        last = max((r for r in rounds if r.label == label), key=lambda r: r.closes)
        result += [last.later(n) for n in range(1, years + 1)]
    return sorted(result, key=lambda r: (r.deadline, r.projected))


def first_round(rounds: list[Round], graduation: date, need: Need, today: date, ready: date | None = None) -> Round | None:
    return next((r for r in timeline(rounds) if r.deadline >= today and degree_in_time(graduation, r, need)
                 and (ready is None or ready <= r.closes)), None)


# ---------- evidence ----------

@dataclass
class Rule:
    id: str
    label: str
    status: str
    note: str
    evidence: list = field(default_factory=list)


def parse(value: str) -> tuple[int | None, int, int | None]:
    """'2030-01-15', '--01-15', '2030-01' or '--01' to (year, month, day)."""
    year, month, day = re.fullmatch(r"(?:(\d{4})-|--)(\d{2})(?:-(\d{2}))?", value).groups()
    return int(year) if year else None, int(month), int(day) if day else None


def to_day(value: str, not_before: date) -> tuple[date, bool]:
    """A real day, and whether part of it had to be filled in."""
    year, month, day = parse(value)
    if year:
        return date(year, month, day or 1), day is None
    for y in range(not_before.year, not_before.year + 9):  # nine years always include a leap year
        try:
            if date(y, month, day or 1) >= not_before:
                return date(y, month, day or 1), True
        except ValueError:
            continue
    raise ValueError(value)


def is_old(intake: int | None, today: date) -> bool:
    """By October the studies of that year have begun."""
    return bool(intake) and date(intake, 10, 1) < today


class Facts:
    """Verified claims, grouped by field."""

    def __init__(self, claims: list[dict], today: date, pages: list[dict] = ()):
        self.today, self.pages = today, pages
        self.claims = [c for c in claims if c["status"] == "ok"]
        for c in self.claims:
            c["old"] = is_old(c["intake"], today)

    def all(self, name: str) -> list[dict]:
        return [c for c in self.claims if c["field"] == name]

    def current(self, name: str) -> list[dict]:
        """Claims about the newest intake the pages describe, plus claims that name no intake."""
        found = self.all(name)
        newest = max((c["intake"] or 0 for c in found), default=0)
        return [c for c in found if (c["intake"] or newest) == newest]

    def pick(self, name: str) -> tuple[str | None, list[dict], str]:
        """The value, its evidence, and 'ok', 'silent', 'unofficial' or 'conflict'."""
        current = self.current(name)
        if not current:
            return None, [], "silent"
        if len({plain(c["value"]) for c in current}) > 1:
            return None, current, "conflict"
        official = [c for c in current if c["official"]]
        return current[0]["value"], official or current, "ok" if official else "unofficial"


def same_round(a: dict, b: dict) -> bool:
    return plain(a["label"] or "") == plain(b["label"] or "") and (
        a["intake"] == b["intake"] or a["intake"] is None or b["intake"] is None)


def find_rounds(facts: Facts) -> tuple[list[Round], list[list[dict]]]:
    """Build application rounds from deadline, step and start claims. Also returns deadline conflicts."""
    official = [c for c in facts.all("deadline") if c["official"]] or facts.all("deadline")
    conflicts, rounds = [], []
    for i, a in enumerate(official):
        for b in official[i + 1:]:
            if a["value"] != b["value"] and same_round(a, b) and parse(a["value"])[0] and parse(b["value"])[0]:
                gap = abs((to_day(a["value"], facts.today)[0] - to_day(b["value"], facts.today)[0]).days)
                if gap < 300:  # further apart than this and they are two yearly rounds
                    conflicts.append([a, b])
    starts = [(c["intake"], *to_day(c["value"], facts.today)) for c in facts.all("study_start")]
    opens = [(c["intake"], c["value"]) for c in facts.all("opening_date")]
    steps = [(c["label"] or "Earlier step", c["intake"], c["value"])
             for c in facts.all("step") if "optional" not in plain(c["label"] or "")]
    basis = [(c["value"], c["intake"], c["label"]) for c in official]
    for value, intake, label in basis:
        closes, filled = to_day(value, facts.today)
        start = _start_for(closes, intake, starts)
        intake = intake or (start.year if start else None)
        own = tuple(sorted(((name, day) for name, step_intake, text in steps
                            if (step_intake is None or intake is None or step_intake == intake)
                            and (day := day_before(text, closes))), key=lambda s: s[1]))
        opening = next((day for open_intake, text in opens if (open_intake or intake) == intake
                        and (day := day_before(text, closes))), None)
        name = plain(label or "") if re.search(r"\b(round|phase|call|cycle)\b", label or "", re.I) else None
        new = Round(closes, min([closes, *(day for _, day in own)]), start, intake, opening, filled, name, own)
        twin = next((r for r in rounds if not name and not r.label and abs((r.closes - closes).days) < 200), None)
        if twin:  # two closing dates for one intake: plan for the earlier one and keep both visible
            rounds.remove(twin)
            first, last = sorted((new, twin), key=lambda r: r.closes)
            extra = () if first.closes == last.closes else (("Earlier closing date", first.closes),)
            deadline = min(first.deadline, last.deadline)
            opening = next((day for day in (first.opens, last.opens) if day and day <= deadline), None)
            new = replace(last, deadline=deadline, start=last.start or first.start, opens=opening,
                          projected=last.projected and first.projected,
                          steps=tuple(sorted({*last.steps, *first.steps, *extra}, key=lambda s: s[1])))
        rounds.append(new)
    return rounds, conflicts


def day_before(value: str, closes: date) -> date | None:
    """The day, if it lies in the 400 days up to closing. A day without a year is placed there."""
    day = to_day(value, closes - timedelta(days=365))[0]
    return day if timedelta(0) <= closes - day < timedelta(days=400) else None


def _start_for(closes: date, intake: int | None, starts: list[tuple]) -> date | None:
    """The first study start after closing. A start known for another year is moved to this one."""
    for start_intake, day, _ in sorted(starts, key=lambda s: s[1]):
        if closes <= day < closes + timedelta(days=560) and (not intake or day.year == intake):
            return day
    for _, day, _ in starts:
        moved = shift_years(day, (intake or closes.year) - day.year)
        if moved < closes:
            moved = shift_years(moved, 1)
        return moved
    return None


# ---------- the verdict ----------

QUIET = {  # Limits that pages mention only when they exist
    "work": "work experience", "age": "an age limit", "residence": "a residence limit",
    "grade": "a minimum grade", "english": "an English score", "other_language": "another language",
    "field": "a limit on study fields"}
HINTS = {  # Words that mean the pages do say something, even if the AI reported nothing
    "work": r"(work|professional|job|employment) experience|years of experience|hours of work",
    "age": r"age limit|years of age|years old|under the age|maximum age|\bborn (on|after|before)|\bage\b.{0,20}\d\d",
    "residence": r"(resided|residing|lived|stayed) in|residence (in|of) .{0,40}(month|year)",
    "grade": r"\bgpa\b|grade point|minimum (grade|average|mark)|top \d+ ?%|percentile|class rank",
    "english": r"\bielts\b|\btoefl\b|english (proficiency|test|certificate)|proficiency in english",
    "other_language": r"language (training|course|year|preparat)|(training|course) in the .{0,15}language|preparatory year",
    "field": r"(eligible|priority|following|specific|designated) (fields|subjects|disciplines|areas|programmes|programs)"}
NO_LIST = "We did not find the official list of requirements, so there may be a rule about "


def silence(rule_id: str, facts: Facts) -> tuple[str, str, list]:
    """Silence only counts when we read the official requirements and no page contains a telltale word."""
    for page in facts.pages:
        for line in page["text"].split("\n"):
            if hit := re.search(HINTS[rule_id], line, re.I):
                quote = line[max(0, hit.start() - 120):hit.end() + 160].strip()
                return UNKNOWN, f"A page seems to say something about {QUIET[rule_id]}. Read this part yourself.", \
                    [{"quote": quote, "url": page["url"], "official": page.get("official", False)}]
    if any(c["official"] for c in facts.all("requirements_list")):
        return PASS, f"The official requirements we read do not mention {QUIET[rule_id]}.", []
    return UNKNOWN, NO_LIST + QUIET[rule_id] + ".", []


def decide(lead: dict, claims: list[dict], profile: Profile, home: dict, today: date,
           cost: dict | None = None, problems: list[dict] = (), pages: list[dict] = (),
           doubts: dict[str, str] | None = None) -> dict:
    facts = Facts(claims, today, pages)
    rules: list[Rule] = []
    conflicts: list[dict] = []
    warnings: list[str] = []

    def rule(rule_id, label, name, judge):
        """judge(value) returns (status, note). Conflicts, silence and unofficial pages are handled here once."""
        found = facts.current(name)
        found = [c for c in found if c["official"]] or found
        judged = [(*judge(c["value"]), c) for c in found]
        statuses = {status for status, _, _ in judged}
        if not found:
            status, note, evidence = silence(rule_id, facts) if rule_id in QUIET else \
                (UNKNOWN, "The pages we read do not say.", [])
        elif {PASS, FAIL} <= statuses:
            status, note, evidence = UNKNOWN, "The pages disagree. Both quotes are shown.", found
            conflicts.append({"label": label, "evidence": found})
        else:
            status = next(s for s in (FAIL, PASS, UNKNOWN) if s in statuses)
            note = next(n for s, n, _ in judged if s == status)
            evidence = [c for s, _, c in judged if s == status]
            if status != UNKNOWN and not evidence[0]["official"]:
                status, note = UNKNOWN, f"{note} But this is not from an official page."
        rules.append(Rule(rule_id, label, status, note, evidence))

    if profile.excluded_countries and lead.get("country"):
        hit = [c for c in profile.excluded_countries if plain(c) in plain(lead["country"])]
        if hit:
            rules.append(Rule("country", "Country", FAIL, f"You excluded {hit[0]}."))
    if profile.masters_only:
        levels = ",".join(c["value"] for c in facts.current("level"))  # one page may list levels in several places
        rule("level", "Master's level", "level", lambda v: (PASS, "It funds master's students.") if "master" in levels
             else (FAIL, f"It is for: {levels}."))
    if profile.full_funding_only:
        rule("tuition", "Tuition paid", "tuition", lambda v: {
            "full": (PASS, "All tuition is paid."), "small_fee": (PASS, "Tuition is paid, except for a small fee."),
            "partial": (FAIL, "Only part of the tuition is paid."),
            "none": (FAIL, "Tuition is not paid.")}[v])
        if any(c["value"] == "small_fee" for c in facts.current("tuition")):
            warnings.append("A small fee is left for you to pay. Read the quote under “Tuition paid”.")
        rules.append(_living(facts, cost, conflicts))
        rule("duration", "Paid for the whole degree", "whole_degree", lambda v: (PASS, "It lasts the whole degree.")
             if v == "yes" else (FAIL, "It does not last the whole degree."))
    if profile.english_only:
        rule("language", "Taught in English", "teaching_language", lambda v: {
            "english": (PASS, "English-taught study is possible."), "other": (FAIL, "It is taught in another language."),
            "choice": (UNKNOWN, "It depends on the programme you choose.")}[v])
        rule("other_language", "No other language needed", "other_language", lambda v: {
            "none": (PASS, "No other language is needed."),
            "required": (FAIL, f"Another language is needed ({v.partition(': ')[2].title()})."),
            "compulsory_year": (FAIL, f"A {v.partition(': ')[2].title()} language year comes first and cannot be skipped."),
        }[v.partition(":")[0]])
    rule("nationality", "Your nationality", "nationality", lambda v: _nationality(v, facts, profile, home))
    rule("field", "Your field of study", "field_limit", lambda v: (PASS, "Your field is allowed.")
         if re.match("all|yes", v.lower()) else (FAIL, f"It is only for: {v.partition(':')[2].strip() or v}."))

    # Dates: find the round first, then judge the rules that depend on it.
    rounds, date_conflicts = find_rounds(facts)
    for pair in date_conflicts:
        conflicts.append({"label": "Deadline", "evidence": pair})
    need, need_evidence, need_state = _need(facts, rounds)
    work_rule, needed, counted = _work(facts, profile, conflicts)
    if "work" in (doubts or {}):  # a second reading says not every applicant needs it, so it must not move the round
        work_rule, needed = Rule("work", work_rule.label, UNKNOWN, TWO_READINGS + doubts["work"], work_rule.evidence), 0
    ready = work_ready(profile.graduation_date, needed, counted) if needed else None
    chosen = first_round(rounds, profile.graduation_date, need, today, ready)
    possible = first_round(rounds, profile.graduation_date, Need("start"), today)
    late = bool(chosen and possible and chosen.deadline > possible.deadline)

    if need_state == "conflict":
        conflicts.append({"label": "When the degree must be finished", "evidence": need_evidence})
    rules.append(_degree(profile, need, need_evidence, need_state, chosen, rounds, facts))
    rules.append(work_rule)
    if work_rule.status == PASS and needed and chosen:
        work_rule.note = f"You would have the {needed:g} hours by {ready}."
    rules += [_age(facts, profile, chosen, rounds, conflicts), _residence(facts, profile, conflicts)]
    rule("grade", "Grade or rank", "grade_rule", lambda v: _grade(v, profile))
    rules.append(_english(facts, profile))
    rules.append(_round_rule(facts, chosen, rounds, date_conflicts))
    for problem in problems:
        conflicts.append({"label": "Second check: " + problem["explanation"], "evidence": [problem]})
        rules.append(Rule("second_check", "Second check", UNKNOWN,
                          "A second reading found words that speak against this.", [problem]))

    if chosen:
        day = need.day(chosen)
        gap = (day - profile.graduation_date).days if day else None
        if gap is not None and 0 <= gap <= config.TIGHT_DAYS:
            after = f"{gap} day{'' if gap == 1 else 's'} after" if gap else "the same day"
            warnings.append(f"Tight: your degree is needed by {day.day} {day:%b %Y}, {after} you graduate.")
        warnings += _near_miss(rounds, profile.graduation_date, need, today, needed, counted, chosen)

    for r in rules:
        if r.status == FAIL and r.id in (doubts or {}):  # a No that a second reading does not confirm stays open
            r.status, r.note = UNKNOWN, TWO_READINGS + doubts[r.id]
    failed = [r for r in rules if r.status == FAIL]
    unknown = [r for r in rules if r.status == UNKNOWN]
    verdict = "No" if failed else "Later" if late else "Check" if unknown else "Match"
    if failed:
        why = failed[0].note
    elif late:
        why = f"You qualify, but only from the round closing {chosen.deadline}, not the first one ({possible.deadline})."
    elif [r.id for r in unknown] == ["round"]:
        why = "Everything checks out so far. " + unknown[0].note
    elif unknown:
        named = [r.label if r.id == "english" else r.label[0].lower() + r.label[1:]
                 for r in unknown if not r.note.startswith(NO_LIST)]
        unlisted = ["the full list of requirements"] if len(named) < len(unknown) else []
        why = "Still unknown: " + ", ".join(named + unlisted) + "."
    else:
        why = "Every rule passes on official pages."
    amount = facts.pick("living_amount")[0]
    result = {
        "verdict": verdict, "why": why, "rules": [asdict(r) for r in rules], "warnings": warnings,
        "conflicts": conflicts, "money": _money(facts, amount), "round": _round_dict(chosen, today),
        "documents": _unique(facts.all("document")), "only_round_unknown": [r.id for r in unknown] == ["round"],
        "old_intake": is_old(max((c["intake"] for c in facts.claims if c["intake"]), default=None), today),
        "rejected": [c for c in claims if c["status"] == "rejected"]}
    result["next"] = _next_step(result, rules, profile)
    return result


def _round_dict(r: Round | None, today: date) -> dict | None:
    return r and {"deadline": r.deadline.isoformat(), "closes": r.closes.isoformat(), "intake": r.intake,
                  "start": r.start and r.start.isoformat(), "opens": r.opens and r.opens.isoformat(),
                  "projected": r.projected, "days_left": (r.deadline - today).days,
                  "steps": [{"name": name, "date": day.isoformat()} for name, day in r.steps]}


def _unique(claims: list[dict]) -> list[dict]:
    return list({plain(c["value"]): c for c in claims}.values())


def _money(facts: Facts, amount: str | None) -> str:
    tuition = {"full": "Tuition paid", "small_fee": "Tuition paid except a small fee", "partial": "Part of tuition",
               "none": "No tuition"}.get(facts.pick("tuition")[0])
    living = {"covered": "living costs covered", "partial": "part of living costs", "none": "no living support"}.get(
        facts.pick("living")[0])
    if amount:
        number, currency, period = amount.split()
        living = f"{currency} {float(number):,.0f} {'in total' if period == 'total' else 'a ' + period}"
    return ", ".join(part for part in (tuition, living) if part) or "Money not confirmed"


def monthly(facts: Facts) -> tuple[float, str] | None:
    """The stipend per month and its currency, if the page gives enough to work it out."""
    value = facts.pick("living_amount")[0]
    if not value:
        return None
    number, currency, period = value.split()
    months = {"month": 1, "semester": 6, "year": 12}.get(period)
    if not months:
        total = re.search(r"\d+", facts.pick("months")[0] or "")
        months = int(total[0]) if total and int(total[0]) else None
    return (float(number) / months, currency) if months else None


def _living(facts: Facts, cost: dict | None, conflicts: list) -> Rule:
    label = "Living costs paid"
    value, evidence, state = facts.pick("living")
    if state == "conflict":
        conflicts.append({"label": label, "evidence": evidence})
        return Rule("living", label, UNKNOWN, "The pages disagree. Both quotes are shown.", evidence)
    amount, stipend = facts.pick("living_amount"), monthly(facts)
    if state == "ok" and (value == "none" or value == "partial" and not stipend):  # a known amount says more than the word
        return Rule("living", label, FAIL, "There is no money to live on." if value == "none"
                    else "The money is only a contribution to living costs.", evidence)
    evidence = evidence + amount[1]
    if amount[2] == "conflict":
        conflicts.append({"label": "Amount of money", "evidence": amount[1]})
    official = "ok" in (state, amount[2])
    if stipend and cost and cost.get("monthly") and cost["currency"] == stipend[1]:
        share = stipend[0] / cost["monthly"]
        note = f"The money is about {share:.0%} of the official monthly living cost ({cost['currency']} {cost['monthly']:,.0f})."
        evidence = evidence + [cost]
        if share < config.STIPEND_FAILS_BELOW and official:
            return Rule("living", label, FAIL, note, evidence)
        if share < config.STIPEND_PASSES_FROM:
            return Rule("living", label, UNKNOWN, note + " It may not be enough.", evidence)
        if official:
            return Rule("living", label, PASS, note, evidence)
    if value == "covered":
        return Rule("living", label, PASS, "Living costs are covered.", evidence) if official else \
            Rule("living", label, UNKNOWN, "It says living costs are covered, but not on an official page.", evidence)
    if amount[0]:
        return Rule("living", label, UNKNOWN, "There is money, but we could not compare it with official living costs.", evidence)
    return Rule("living", label, UNKNOWN, "The pages we read do not say.", evidence)


def _nationality(value: str, facts: Facts, profile: Profile, home: dict) -> tuple[str, str]:
    kind, _, listed = value.partition(":")
    kind = kind.strip().lower()
    if kind == "all":
        return PASS, "It is open to all nationalities."
    if not profile.nationality:
        return UNKNOWN, "Add your nationality to your profile to settle this."

    def mentions(names, text):
        return any(re.search(rf"(?<!\w){re.escape(plain(n))}(?!\w)", plain(text)) for n in names if n.strip())

    mine = [profile.nationality, *home.get("names", [])]
    quotes = " ".join(c["quote"] for c in facts.all("nationality"))
    named = mentions(mine, quotes)
    if kind == "except":
        return (FAIL, "Your nationality is excluded.") if named else (PASS, "Your nationality is not on the excluded list.")
    if named:
        return PASS, "Your nationality is on the list."
    if mentions(home.get("groups", []), quotes):
        return PASS, f"Your country belongs to this group: {listed.strip()}."
    if mentions(home.get("outside_groups", []), quotes):
        return FAIL, f"It is only for: {listed.strip()}."
    if kind == "only" and listed.strip():
        # The quote may be a short piece of a long list, so look for the country on the saved pages too.
        return (UNKNOWN, "Your country is on the page, but not in the quoted list.") if any(mentions(mine, p["text"]) for p in facts.pages) \
            else (FAIL, f"It is only for: {listed.strip()}.")
    return UNKNOWN, f"Check whether your country belongs to: {listed.strip() or value}."


def _need(facts: Facts, rounds: list[Round]) -> tuple[Need, list, str]:
    value, evidence, state = facts.pick("degree_needed_by")
    if value in ("deadline", "start"):
        return Need(value), evidence, state
    if value and rounds:
        year, month, day = parse(value)
        base = max(rounds, key=lambda r: r.closes)
        if intake := next((r for r in rounds if evidence[0]["intake"] and r.intake == evidence[0]["intake"]), None):
            base = intake
        if year:
            offset = year - base.closes.year
        else:
            offset = 0 if (month, day or 28) >= (base.closes.month, base.closes.day) else 1
        return Need("fixed", (month, day or calendar.monthrange(2023, month)[1]), offset), evidence, state
    return Need(), evidence, state


def _degree(profile, need, evidence, state, chosen, rounds, facts) -> Rule:
    label = "Degree finished in time"
    differs = facts.pick("degree_rule_differs")
    day = chosen and need.day(chosen)
    if state == "conflict":
        return Rule("degree", label, UNKNOWN, "The pages disagree about when the degree must be finished.", evidence)
    if not rounds:
        return Rule("degree", label, UNKNOWN, "No deadline was found, so this cannot be checked.", evidence)
    if differs[0] == "yes":
        return Rule("degree", label, UNKNOWN, "The rule is different for some nationalities. Check yours.",
                    evidence + differs[1])
    if need.kind is None or (need.kind == "start" and not day):
        return Rule("degree", label, UNKNOWN, "The pages do not say when your degree must be finished. "
                    "The round shown assumes the study start.", evidence)
    if state != "ok":
        return Rule("degree", label, UNKNOWN, "This is not from an official page.", evidence)
    if not chosen:
        return Rule("degree", label, UNKNOWN, "No round fits yet.", evidence)
    return Rule("degree", label, PASS, f"You graduate {profile.graduation_date}; the degree is needed by {day}.", evidence)


def _work(facts: Facts, profile: Profile, conflicts: list) -> tuple[Rule, float, float]:
    """The rule, the hours needed and the hours that already count."""
    label = "Work experience"
    value, evidence, state = facts.pick("work_hours")
    timing, timing_evidence, _ = facts.pick("work_timing")
    evidence = evidence + timing_evidence
    if state == "conflict":
        conflicts.append({"label": label, "evidence": evidence})
        return Rule("work", label, UNKNOWN, "The pages disagree. Both quotes are shown.", evidence), 0, 0
    number = re.search(r"\d+(?:\.\d+)?", (value or "").replace(",", ""))
    if state == "silent":
        return Rule("work", label, *silence("work", facts)), 0, 0
    if value == "none" or not number or not float(number[0]):
        return Rule("work", label, PASS, "No work experience is needed.", evidence), 0, 0
    needed = float(number[0]) * (12 * config.HOURS_PER_MONTH if "year" in value.lower()
                                 else config.HOURS_PER_MONTH if "month" in value.lower() else 1)
    if state == "unofficial":
        return Rule("work", label, UNKNOWN, "This is not from an official page.", evidence), 0, 0
    if timing == "after_degree":
        return Rule("work", label, PASS, "Only work after your degree counts.", evidence), needed, 0
    if profile.work_hours is None:
        return Rule("work", label, UNKNOWN, "Add your work hours to your profile to settle this.", evidence), needed, 0
    if timing is None and profile.work_hours:
        return Rule("work", label, UNKNOWN, "The pages do not say whether work before your degree counts.",
                    evidence), needed, 0
    return Rule("work", label, PASS, "You can reach the hours in time.", evidence), needed, profile.work_hours


def _age(facts: Facts, profile: Profile, chosen: Round | None, rounds: list[Round], conflicts: list) -> Rule:
    label = "Age"
    value, evidence, state = facts.pick("age_limit")
    if state == "conflict":
        conflicts.append({"label": label, "evidence": evidence})
        return Rule("age", label, UNKNOWN, "The pages disagree. Both quotes are shown.", evidence)
    if state == "silent":
        return Rule("age", label, *silence("age", facts))
    if value == "none":
        return Rule("age", label, PASS, "There is no age limit.", evidence)
    if not profile.birth_date:
        return Rule("age", label, UNKNOWN, "Add your birth date to your profile to settle this. It stays on this computer.",
                    evidence)
    if state == "unofficial" or not chosen:
        return Rule("age", label, UNKNOWN, "This is not from an official page." if state == "unofficial"
                    else "No round was found to check your age against.", evidence)
    born = profile.birth_date
    base = max(rounds, key=lambda r: r.closes)
    if cutoff := re.search(r"\d{4}-\d{2}-\d{2}", value):
        limit = shift_years(date.fromisoformat(cutoff[0]), max(0, chosen.closes.year - base.closes.year))
        return Rule("age", label, PASS if born >= limit else FAIL, f"You must be born on or after {limit}.", evidence)
    maximum = int(re.search(r"\d+", value)[0]) - (1 if re.search("under|below|younger than|less", value.lower()) else 0)
    when, when_evidence, _ = facts.pick("age_date")
    if when and when not in ("deadline", "start"):
        year, month, day = parse(when)
        year = (year or base.closes.year) + chosen.closes.year - base.closes.year
        days = [date(year, month, min(day or 1, calendar.monthrange(year, month)[1]))]
    else:
        days = {"deadline": [chosen.closes], "start": [chosen.start or chosen.closes]}.get(
            when, [chosen.closes, chosen.start or chosen.closes])
    ages = [d.year - born.year - ((d.month, d.day) < (born.month, born.day)) for d in days]
    if min(ages) <= maximum < max(ages):
        return Rule("age", label, UNKNOWN, "It depends on the day your age is checked, which the pages do not give.", evidence)
    return Rule("age", label, PASS if max(ages) <= maximum else FAIL,
                f"You would be {max(ages)}; the limit is {maximum}.", evidence + when_evidence)


def _residence(facts: Facts, profile: Profile, conflicts: list) -> Rule:
    label = "Time lived in a country"
    value, evidence, state = facts.pick("residence_limit")
    if state == "conflict":
        conflicts.append({"label": label, "evidence": evidence})
        return Rule("residence", label, UNKNOWN, "The pages disagree. Both quotes are shown.", evidence)
    if state == "silent":
        return Rule("residence", label, *silence("residence", facts))
    if value == "none":
        return Rule("residence", label, PASS, "There is no residence limit.", evidence)
    if not profile.lived:
        return Rule("residence", label, UNKNOWN, "Add the countries you lived in to your profile to settle this.", evidence)
    match = re.search(r"(\d+(?:\.\d+)?)\s*(month|year)s?\s+in\s+(?:the\s+)?(.+)", value, re.I)
    if not match or state == "unofficial":
        return Rule("residence", label, UNKNOWN, f"Check this limit yourself: {value}.", evidence)
    limit = float(match[1]) * (12 if match[2].lower() == "year" else 1)
    spent = sum(s.months for s in profile.lived if plain(s.country) in plain(match[3]) or plain(match[3]) in plain(s.country))
    return Rule("residence", label, PASS if spent <= limit else FAIL,
                f"You lived there {spent:g} months; the limit is {limit:g}.", evidence)


def _grade(value: str, profile: Profile) -> tuple[str, str]:
    if value.lower() == "none":
        return PASS, "No minimum grade."
    if top := re.search(r"top\s*(\d+(?:\.\d+)?)", value, re.I):
        if profile.class_rank_percent is None:
            return UNKNOWN, "Add your class rank to your profile to settle this."
        return (PASS if profile.class_rank_percent <= float(top[1]) else FAIL), f"It asks for the top {top[1]}%."
    if profile.grade is None or not profile.grade_scale:
        return UNKNOWN, "Add your grade and its scale to your profile to settle this."
    match = re.search(r"(\d+(?:\.\d+)?)\s*(?:of|/|out of)\s*(\d+(?:\.\d+)?)", value) or \
        re.search(r"(\d+(?:\.\d+)?)\s*(%)", value)
    if not match:
        return UNKNOWN, f"Compare your grade yourself: {value}."
    scale = 100 if match[2] == "%" else float(match[2])
    if abs(scale - profile.grade_scale) > 0.01:
        return UNKNOWN, f"It uses another scale ({value}). Check how your grade converts."
    need, have, best = float(match[1]), profile.grade, profile.grade_scale
    if (have - best) * (need - best) < 0:
        return UNKNOWN, f"Your grade and its scale do not fit together with {value}. Check both in your profile."
    good = have <= need if have > best or need > best else have >= need  # on some scales 1 is the best grade
    return (PASS if good else FAIL), f"It asks for {value}; you have {have:g}."


def _english(facts: Facts, profile: Profile) -> Rule:
    label = "English score"
    claims = facts.all("english_score")
    if not claims:
        return Rule("english", label, *silence("english", facts))
    if all(c["value"] == "none" for c in claims):
        return Rule("english", label, PASS, "No English score is needed.", claims)
    if not profile.english_test or profile.english_score is None:
        return Rule("english", label, UNKNOWN, "Add your English test and score to your profile to settle this.", claims[:4])
    same = [c for c in claims if plain(profile.english_test).split()[0] in plain(c["value"]) and c["official"]]
    scores = {float(m[1]) for c in same if (m := re.search(r"(\d+(?:\.\d+)?)\s*$", c["value"]))}
    if len(scores) != 1:
        return Rule("english", label, UNKNOWN, "The pages give no single score for your test.", (same or claims)[:4])
    needed = scores.pop()
    return Rule("english", label, PASS if profile.english_score >= needed else FAIL,
                f"It asks for {profile.english_test} {needed:g}; you have {profile.english_score:g}.", same)


def _round_rule(facts: Facts, chosen: Round | None, rounds: list[Round], conflicts: list) -> Rule:
    """Only a page about the user's own intake can prove that this intake is open and funded."""
    label = "This round is announced and funded"
    dates = facts.all("deadline")
    if not rounds:
        return Rule("round", label, UNKNOWN, "No deadline was found on the pages we read.", facts.all("offers_full"))
    if not chosen:
        return Rule("round", label, UNKNOWN, "No round in the next years fits your dates.", dates)
    offers = [c for c in facts.all("offers_full") if c["official"]]
    mine = [c for c in offers if c["intake"] and c["intake"] == chosen.intake]
    if any(c["value"] == "no" for c in mine):
        return Rule("round", label, FAIL if all(c["value"] == "no" for c in mine) else UNKNOWN,
                    f"The page speaks against a full scholarship for the {chosen.intake} intake.", mine)
    if conflicts:
        return Rule("round", label, UNKNOWN, "The pages give different deadlines. Both are shown.",
                    [c for pair in conflicts for c in pair])
    if chosen.projected:
        extra = " An older or undated page says there was no full scholarship." if any(c["value"] == "no" for c in offers) else ""
        return Rule("round", label, UNKNOWN, f"The {chosen.intake or 'next'} round is not announced yet. The date repeats "
                    f"the last known one.{extra}", dates + offers)
    if not mine:
        return Rule("round", label, UNKNOWN, f"No official words confirm full scholarships for the "
                    f"{chosen.intake or 'next'} intake.", dates + offers)
    if not any(c["official"] for c in dates):
        return Rule("round", label, UNKNOWN, "The deadline is not from an official page.", dates)
    return Rule("round", label, PASS, f"The {chosen.intake} intake is announced with full scholarships.", dates + mine)


def _near_miss(rounds, graduation, need, today, needed, counted, chosen) -> list[str]:
    early = graduation - timedelta(days=config.NEAR_MISS_DAYS)
    better = first_round(rounds, early, need, today, work_ready(early, needed, counted) if needed else None)
    if not better or better.deadline >= chosen.deadline:
        return []
    for days in range(1, config.NEAR_MISS_DAYS + 1):
        day = graduation - timedelta(days=days)
        found = first_round(rounds, day, need, today, work_ready(day, needed, counted) if needed else None)
        if found and found.deadline < chosen.deadline:
            return [f"Near miss: finishing your degree {days} days earlier would open the round closing {found.deadline}."]
    return []


def _next_step(result: dict, rules: list[Rule], profile: Profile) -> str:
    """One thing to do, the most useful first."""
    if result["verdict"] == "No":
        return f"Nothing to do. {result['why']}"
    unknown = {r.id: r for r in rules if r.status == UNKNOWN}
    r = result["round"]
    if "second_check" in unknown or result["conflicts"]:
        return f"Ask the funder which statement is right about: {result['conflicts'][0]['label'].removeprefix('Second check: ')}"
    if gap := next((u for u in unknown.values() if u.note.startswith("Add your") or "to your profile" in u.note), None):
        return f"{gap.label}: {gap.note}"
    if other := next((u for u in unknown.values() if u.id != "round" and not u.note.startswith(NO_LIST)), None):
        return f"Open the official page and check this: {other.label}. {other.note}"
    if any(u.note.startswith(NO_LIST) for u in unknown.values()):
        return "Open the official page and read the full list of requirements. We could not find it."
    if r and r["projected"]:
        opens = f" It opened around {r['opens'][5:]} last time." if r["opens"] else ""
        return f"Track this and look again before {r['deadline']}.{opens}"
    if r:
        first = min(r["steps"], key=lambda s: s["date"], default=None)
        return f"Finish “{first['name']}” by {first['date']}." if first else f"Prepare your documents and apply by {r['deadline']}."
    return "Open the official page and look for the next deadline."
