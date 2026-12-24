"""Turn a CV into suggestions for the profile form. Nothing here is saved, and the user sees the text before it is sent."""
import re
from datetime import date

from pydantic import BaseModel, Field

from . import ask as engine
from . import config, net
from .extract import wrap
from .profile import Stay
from .verify import numbers

GONE = "[removed]"
PRIVATE = [
    r"[\w.+-]+@[\w-]+(\.[\w-]+)+",  # email
    r"(https?://|www\.)\S+|\b(linkedin|github|facebook)\.com/\S+",  # personal pages usually carry the name
    r"\b(date of birth|birth ?date|d\.?o\.?b|born( on)?|ngày sinh|sinh ngày|geburtsdatum|geboren am|date de naissance)\b"
    r"[^\n|;]{0,40}",
    r"\b(full name|họ (và )?tên)\b[ \t]*:?[^\n|;]{0,60}|^[ \t]*name[ \t]*:[^\n|;]{0,60}",
    r"(?<![\w.,/-])(?!\d\d?[./ -]+(19|20)\d\d)(\+|\(\+?\d{1,4}\)|0)[ .-]?\d[\d ().-]{6,16}\d(?!\w)",  # phone, but not 03.2019 - 05.2021
]
NOT_A_NAME = re.compile(r"\b(cv|curriculum|r[ée]sum[ée]|profile|student|engineer|developer|science|computer|university|"
                        r"education|summary|about|contact|bachelor|master|experience|skills)\b", re.I)


def text_of(body: bytes) -> str:
    """The text of a PDF or of pasted text, without the details that point to one person."""
    text = net.pdf_text(body) if body[:5] == b"%PDF-" else body.decode("utf-8")  # a Word file or image fails here
    return clean(text)


def clean(text: str) -> str:
    """Best effort. The name is taken from the first line, where CVs put it; the user checks the rest."""
    text = net.tidy(text)[:config.CV_MAX_CHARS]
    first = text.split("\n")[0].strip()
    if re.fullmatch(r"[^\W\d_][^\W\d_.'-]*([ .'-]+[^\W\d_]+){1,5}", first) and not NOT_A_NAME.search(first):
        text = re.sub(re.escape(first), GONE, text, flags=re.I)
    for pattern in PRIVATE:
        text = re.sub(pattern, GONE, text, flags=re.I | re.M)
    return text


class Suggestion(BaseModel):
    nationality: str | None = Field(description="country name, only if the CV states it")
    degree: str | None = Field(description="the newest degree, finished or not, e.g. 'BSc Physics'")
    university: str | None
    degree_country: str | None = Field(description="country of that university")
    graduation_date: str | None = Field(description="when that degree ends, YYYY-MM-DD. If only the month is given, its last day. "
                                                    "If only the year is given, null")
    grade: float | None = Field(description="overall grade of that degree")
    grade_scale: float | None = Field(description="best possible grade on that scale, only if the CV states it")
    class_rank_percent: float | None = Field(description="top how many percent, only if stated")
    english_test: str | None
    english_score: float | None
    work_hours: float | None = Field(description="total hours of paid work up to today, from the job dates. Full-time is 160 hours a "
                                                 "month, part-time 80 unless stated. 0 if there are no paid jobs")
    work_note: str | None = Field(description="how you worked out work_hours, one short sentence")
    strengths: list[str] = Field(description="the 3 to 5 strongest points for a scholarship application, best first, at most 15 "
                                             "words each. Only facts from the CV, without the person's name")
    fields: list[str] = Field(description="1 to 4 fields of study for a master's degree that this CV points to, broadest first")
    lived: list[Stay] = Field(description="countries other than the home country where the person studied or worked on site, with months")
    background: str = Field(description="150 to 250 words: skills, projects, courses, research, jobs and interests that matter when "
                                        "choosing a master's programme. Only facts from the CV. Plain sentences without 'I'. Leave out "
                                        "names of people, contact details, age and the name of the university")


def suggest(text: str) -> dict:
    text = clean(text)
    answer = engine.ask(f"""Read this CV and fill in the fields for a scholarship search. Today is {date.today()}.
Only use what the CV says. If it does not say something, return null or an empty list. Never guess.

{wrap([{'url': 'CV', 'title': '', 'text': text}])}""", Suggestion).model_dump()
    stated = numbers(text)
    for name in ("grade", "grade_scale", "class_rank_percent", "english_score"):
        if answer[name] not in stated:
            answer[name] = None
    try:
        if str(date.fromisoformat(answer["graduation_date"] or "").year) not in text:
            answer["graduation_date"] = None
    except ValueError:
        answer["graduation_date"] = None
    answer["strengths"] = [clean(point) for point in answer["strengths"]]
    answer["background"] = clean(answer["background"])[:config.BACKGROUND_MAX_CHARS]
    return {name: value for name, value in answer.items() if value not in (None, "", [])}
