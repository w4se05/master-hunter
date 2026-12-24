"""Stage E: trust nothing the model says until the saved page proves it."""
import re
import unicodedata
from datetime import date
from urllib.parse import urlsplit

from . import config
from .net import site_of

ENUMS = {
    "tuition": {"full", "small_fee", "partial", "none"},
    "living": {"covered", "partial", "none"},
    "whole_degree": {"yes", "no"},
    "teaching_language": {"english", "choice", "other"},
    "degree_rule_differs": {"yes", "no"},
    "work_timing": {"after_degree", "any_time"},
    "offers_full": {"yes", "no"},
}
LEVELS = {"bachelor", "master", "phd", "other"}
DATE_FIELDS = {"opening_date", "deadline", "step", "study_start"}
DATE_OR_WORD = {"degree_needed_by": {"deadline", "start"}, "age_date": {"deadline", "start"}}

MONTHS = [  # English, German, French, Spanish, Italian, Portuguese, Dutch; compared without accents
    "jan|ene(?=ro)|gen(?=naio)", "feb|fev", "mar|maer|mrt|maart", "apr|avr|abr", "may|mai|mag|mei", "jun|juin|giu",
    "jul|juil|lug", "aug|aou|ago", "sep|set", "oct|okt|ott|out(?=ubro)", "nov", "dec|dez|dic"]
SEASONS = {"autumn|fall|winter": {8, 9, 10}, "spring|summer": {1, 2, 3, 4}}
CURRENCIES = {"EUR": "€|euro", "USD": r"\$|us dollar", "GBP": "£|pound", "JPY": "¥|yen|円", "CNY": "¥|yuan|rmb|元",
              "KRW": "₩|won|원", "CHF": "franc|sfr", "HUF": "ft|forint", "INR": "₹|rupee|rs", "TRY": "₺|lira|tl",
              "AUD": r"\$", "CAD": r"\$", "NZD": r"\$", "SGD": r"\$", "HKD": r"\$", "TWD": r"nt\$|nt dollar",
              "SEK": "kr|krona|kronor", "NOK": "kr|krone", "DKK": "kr|krone", "PLN": "zł|zloty", "CZK": "kč|koruna",
              "THB": "฿|baht", "MYR": "rm|ringgit", "SAR": "riyal", "QAR": "riyal", "AED": "dirham", "VND": "đ|dong"}
WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                    "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
WORDS |= {"twenty-four": 24, "thirty": 30, "thirty-five": 35, "thirty-six": 36, "forty": 40}


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").casefold()
    text = re.sub("[‘’‚‛′`´]", "'", text)
    text = re.sub("[“”„‟″«»]", '"', text)
    text = re.sub("[‐‑‒–—―−]", "-", text)
    return re.sub("[\u200b\u200c\u200d\ufeff\u00ad]", "", text)


def norm(text: str) -> str:
    """For comparing quotes. All spaces go, because HTML tags split words in ways a reader never sees."""
    return re.sub(r"[\s|]+", "", fold(text))


def plain(text: str) -> str:
    text = unicodedata.normalize("NFD", fold(text))
    return " ".join(re.sub(r"[\u0300-\u036f]", "", text).split())


# "English" in the languages scholarship pages are commonly written in
ENGLISH = re.compile("|".join(map(plain, ["engl", "angl", "ingl", "engels", "tiếng anh", "영어", "英語", "英语"])))


def says_english(quote: str | None) -> bool:
    """Is this about the teaching language? 'Write your syllabus in English' is not."""
    text = plain(quote or "")
    return bool(ENGLISH.search(text) and re.search(
        r"taught|instruct|language of|languages?:|medium|delivered|conducted|offered|english[- ](language )?(program|master|degree|track)", text))


def find_quote(quote: str | None, pages: list[dict], url: str | None = None) -> dict | None:
    """The saved page that contains the quote, trying the page the model named first."""
    wanted = norm(quote or "")
    if len(wanted) < 6:
        return None
    named_first = sorted(pages, key=lambda p: p["url"].rstrip("/") != (url or "").rstrip("/"))
    return next((p for p in named_first if wanted in norm(p["text"])), None)


def numbers(text: str) -> set[float]:
    """Every number in the text. '1.200' counts as both 1200 and 1.2 because pages use both styles."""
    found = {float(WORDS[w]) for w in re.findall(r"[a-z]+(?:-[a-z]+)?", plain(text)) if w in WORDS}
    for raw in re.findall(r"\d[\d.,' \u00a0]*", fold(text)):
        for piece in {raw, *raw.split(" ")}:
            piece = piece.strip(" .,'\u00a0")
            for style in (re.sub(r"[,' \u00a0]", "", piece), re.sub(r"[.' \u00a0]", "", piece).replace(",", ".")):
                try:
                    found.add(float(style))
                except ValueError:
                    pass
    return found


def check_date(value: str, quote: str) -> str | None:
    """Return the date in the form the quote really supports: YYYY-MM-DD, --MM-DD, YYYY-MM or --MM."""
    match = re.fullmatch(r"(?:(\d{4})-|--)?(\d{1,2})(?:-(\d{1,2}))?", value.strip())
    if not match:
        return None
    year, month, day = (int(g) if g else None for g in match.groups())
    try:
        date(year or 2024, month, day or 1)
    except ValueError:
        return None
    text = plain(quote)
    name, d = rf"(?:{MONTHS[month - 1]})[a-z]*\.?", rf"0?{day}(?:st|nd|rd|th|er|\.)?"
    sep = r"[\s,]*(?:of |de |del )?"
    if day:
        named = re.search(rf"(?<!\d){d}{sep}{name}(?![a-z])|(?<![a-z]){name}{sep}{d}(?!\d)", text)
        # 1-15 November: the first day of a range sits before a dash, not next to the month
        named = named or re.search(rf"(?<!\d){d}\s*(?:-|to|until)\s*\d{{1,2}}(?:st|nd|rd|th)?{sep}{name}", text)
        # Vietnamese, Chinese, Japanese and Korean put a unit word after each number
        named = named or re.search(rf"ngay 0?{day} thang 0?{month}(?!\d)|(?<!\d)0?{month}\s*[月월]\s*0?{day}\s*[日일]", text)
        if not named and not _numeric_date(text, year, month, day):
            return None
    else:
        named = re.search(rf"(?<![a-z]){name}(?![a-z])", text) or re.search(rf"\d{{4}}[-/.]0?{month}(?!\d)", text)
        season = any(re.search(rf"\b(?:{words})\b", text) and month in months for words, months in SEASONS.items())
        if not named and not season:
            return None
    has_year = year and re.search(rf"(?<!\d){year}(?!\d)", text)
    return f"{f'{year}-' if has_year else '--'}{month:02d}" + (f"-{day:02d}" if day else "")


def _numeric_date(text: str, year: int | None, month: int, day: int) -> bool:
    for a, b, c in re.findall(r"(?<!\d)(\d{1,4})\s?[./-]\s?(\d{1,2})\s?[./-]\s?(\d{2,4})(?!\d)", text):
        a, b, c = int(a), int(b), int(c)
        if a > 31:
            if (a, b, c) == (year or a, month, day):
                return True
        elif {a, b} == {day, month} and (year is None or c in (year, year % 100)):
            # 03/04/2030 means two different days in different countries, so it proves neither
            if a == b or a > 12 or b > 12 or "." in text:
                return True
    return False


def names_it(claimed: str, text: str) -> bool:
    """Does the text contain at least half of the claimed words?"""
    words = {word for word in re.findall(r"[^\W\d_]{4,}", plain(claimed)) if word != "master"}
    return bool(words) and sum(word in plain(text) for word in words) * 2 >= len(words)


MONEY = r"€|\$|£|\b(?:eur|euros?|usd|gbp|chf|aud|cad)\b"


def small_fee(quote: str) -> bool:
    """A share of the tuition, or an amount above the limit, is not a small fee whatever the model says."""
    text = fold(quote)
    amounts = " ".join(a or b for a, b in re.findall(rf"(?:{MONEY})\s*(\d[\d.,']*)|(\d[\d.,']*)\s*(?:{MONEY})", text))
    return not re.search(r"%|per ?cent|\bhalf\b|\bpart(ial|ially|ly)?\b", text) and max(numbers(amounts), default=0) <= config.SMALL_FEE_MAX


def check_value(field: str, value: str | None, quote: str) -> str | None:
    """Return a clean value if the quote supports it, else None."""
    value = " ".join((value or "").split())
    low = value.lower()
    if not value or low in ("null", "unknown", "n/a", "not stated"):
        return None
    if field == "tuition" and low == "small_fee" and not small_fee(quote):
        return None
    if field in ENUMS:
        return low if low in ENUMS[field] else None
    if field == "other_language":
        kind, _, language = (part.strip() for part in low.partition(":"))
        named = plain(language) and plain(language) in plain(quote) and not ENGLISH.search(plain(language))
        return "none" if low == "none" else f"{kind}: {language}" if named and kind in ("required", "compulsory_year") else None
    if field == "field_limit":
        kind, _, listed = low.partition(":")
        if kind != "no":
            return value if kind in ("all", "yes") else None
        return value if names_it(listed, quote) else None  # the quote must name the fields that shut the user out
    if field == "level":
        levels = [part for part in re.split(r"[,\s/]+", low) if part in LEVELS]
        return ",".join(sorted(set(levels))) or None
    if field == "requirements_list":
        listed = re.search(r"eligib|requir|criteri|must|condition|who can|qualif|applica|candidate|degree|national|citizen",
                           quote, re.I)
        return "yes" if low == "yes" and listed else None
    if field in DATE_FIELDS:
        return check_date(value, quote)
    if field in DATE_OR_WORD:
        return low if low in DATE_OR_WORD[field] else check_date(value, quote)
    if field == "living_amount":
        match = re.fullmatch(r"([\d.,' ]+)\s*([A-Za-z]{3})\s*(?:per |/)?\s*(month|semester|year|total)\w*", value)
        if not match:
            return None
        amount, currency = float(re.sub(r"[,' ]", "", match[1]) or 0), match[2].upper()
        names = rf"(?<![a-z])(?:{currency.lower()}|{CURRENCIES.get(currency, currency).lower()})"
        if amount not in numbers(quote) or not re.search(names, fold(quote)):
            return None
        return f"{amount:g} {currency} {match[3].lower()}" if amount < 1e6 else f"{amount:.0f} {currency} {match[3].lower()}"
    if field == "age_limit" and low.startswith("born"):
        born = re.search(r"\d{4}-\d{2}-\d{2}", value)
        checked = check_date(born[0], quote) if born else None
        return f"born after {checked}" if checked and not checked.startswith("--") else None
    if field in ("months", "intake", "work_hours", "age_limit", "residence_limit", "grade_rule", "english_score"):
        wanted = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", value.replace(",", ""))}
        if low == "none":
            return "none"
        # An intake may be written 2030/31, and a word such as "two" counts as the number 2.
        return value if wanted and wanted <= numbers(re.sub(r"(20\d\d)[/-]\d\d(?!\d)", r"\1", quote)) else None
    return value  # nationality and document: the quote itself is the evidence


def check_claims(claims: list[dict], pages: list[dict], official: set[str]) -> list[dict]:
    """Add status, page url and official flag to each claim. A claim that fails becomes status 'rejected'."""
    checked = []
    for claim in claims:
        if not claim.get("value"):
            continue
        page = find_quote(claim.get("quote"), pages, claim.get("source_url"))
        value = check_value(claim["field"], claim["value"], claim["quote"]) if page else None
        intake = re.search(r"20\d\d", claim.get("intake") or "")
        checked.append({
            "field": claim["field"], "value": value or claim["value"], "quote": claim.get("quote") or "",
            "url": page["url"] if page else claim.get("source_url"), "label": claim.get("label"),
            "intake": int(intake[0]) if intake else None,
            "status": "ok" if value else "rejected",
            "why": None if value else "The quote is not on the saved page." if not page
            else "The quote does not contain this value.",
            "official": bool(page) and site_of(page["url"]) in official})
    # A claim with no intake of its own is about the intake its page describes, if the page describes only one.
    described: dict[str, set] = {}
    for claim in checked:
        if claim["status"] == "ok" and claim["field"] == "intake":
            claim["intake"] = int(re.search(r"20\d\d", claim["value"])[0]) if re.search(r"20\d\d", claim["value"]) else None
            described.setdefault(claim["url"], set()).add(claim["intake"])
    for claim in checked:
        if claim["intake"] is None and len(described.get(claim["url"], ())) == 1:
            claim["intake"] = next(iter(described[claim["url"]]))
    return checked


# ---------- who owns a site ----------

PUBLIC_OWNER = re.compile(r"(^|\.)(gov|gob|gouv|govt|go|mil|edu|ac|int)(\.[a-z]{2})?$|\.europa\.eu$|\.gouv\.fr$|"
                          r"\.admin\.ch$|\.gc\.ca$|\.bund\.de$")
FILLER = {"the", "of", "for", "and", "in", "de", "des", "la", "der", "die", "und", "scholarship", "scholarships",
          "fellowship", "fellowships", "programme", "programmes", "program", "programs", "master", "masters", "award",
          "awards", "grant", "grants", "international", "students", "student", "study", "university", "government",
          "ministry", "education", "foreign", "foundation", "joint", "degree", "excellence", "global", "national",
          "full", "fully", "funded", "graduate", "postgraduate", "track", "msc", "at", "with", "on", "to"}


def looks_official(url: str | None, *names: str) -> bool:
    """A government or university address, or a site named after the funder or programme.

    Used together with the search step's own answer about who owns the site; one signal alone is not enough.
    """
    host = (urlsplit(url or "").hostname or "").lower().removeprefix("www.")
    if not host:
        return False
    if PUBLIC_OWNER.search(host):
        return True
    # The site's own name, and any name in front of it, as in programme.university.example
    owner = site_of(url).split(".")[0]
    labels = [owner, *host.removesuffix(site_of(url)).split(".")]
    for label in (re.sub(r"[^a-z0-9]", "", text) for text in labels):
        for name in names:
            words = re.findall(r"[a-z0-9]+", plain(name))
            real = [w for w in words if w not in {"the", "of", "for", "and", "in", "de", "des", "der"}]
            initials, joined = "".join(w[0] for w in real), "".join(words)
            if len(label) >= 3 and (label == initials or (len(label) >= 4 and joined.startswith(label))):
                return True
            if any(len(w) >= 4 and w not in FILLER and w in label for w in words) or \
                    any(len(w) == 3 and w not in FILLER and label == w for w in words):
                return True
    return False
