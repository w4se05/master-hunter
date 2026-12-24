"""Turn a CV into suggestions for the profile form. Nothing here is saved, and the user sees the text before it is sent."""
import re
import unicodedata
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
                        r"education|summary|about|contact|bachelor|master|experience|skills|school|college|institute|company|information|"
                        r"details|manager|director|analyst|designer|assistant|teacher|accountant|consultant|specialist|intern|"
                        r"marketing|sales|software|business|address|phone|email|nationality|gender|"
                        r"kỹ sư|nhân viên|chuyên viên|giáo viên|sinh viên|cử nhân|thạc sĩ|kế toán|lập trình|thực tập|quản lý|"
                        r"giám đốc|trưởng phòng|kinh doanh|đại học|cao đẳng|học viện|công ty|vị trí|ứng tuyển|ứng viên|thông tin|"
                        r"địa chỉ|điện thoại|giới tính|quốc tịch|việt nam|hà nội|hồ chí minh|đà nẵng)\b|^trường\b", re.I)

# The patterns below are matched against _plain() text, so they are written without accents.
START = r"^[^a-z\n]*(?:[ivx]+[.)/-] *)?"  # a bullet, an icon or a number such as "2." or "IV."
HEADING = re.compile(START + r"(?:(?:curriculum(?: vitae)?|cv|resume|contact(?: details| information| info)?|"
                     r"personal (?:information|info|details|data|profile)|(?:full )?name|ho (?:va )?ten|"
                     r"(?:ban )?(?:so yeu )?ly lich(?: tu thuat| khoa hoc| ca nhan)*|thong tin(?: ca nhan| ung vien| lien he| chung)|"
                     r"ho so(?: ca nhan| xin viec| ung vien| ung tuyen)?|lien he|"
                     r"cong hoa xa hoi chu nghia.*|doc lap\W+tu do.*)\b[^a-z\n]*(?:(?:of|for|cua)\b *)?)+", re.I)
SECTION = re.compile(START + r"(?:(?:education|academic|qualifications?|background|professional|work|working|experiences?|employment|"
                     r"history|career|technical|soft|skills?|languages?|projects?|publications?|awards?|honou?rs|achievements?|"
                     r"certificat(?:es?|ions?)|activities|extracurricular|volunteer(?:ing)?|interests|hobbies|summary|objectives?|"
                     r"profile|about me|training|courses|research|internships?|leadership|memberships?|additional information|"
                     r"hoc van|trinh do|chuyen mon|qua trinh|hoc tap|lam viec|cong tac|kinh nghiem|ky nang|mem|ngoai ngu|ngon ngu|"
                     r"tin hoc|du an|giai thuong|thanh tich|khen thuong|chung chi|chung nhan|bang cap|hoat dong|ngoai khoa|xa hoi|"
                     r"tinh nguyen|so thich|muc tieu|nghe nghiep|dao tao|tom tat|gioi thieu ban than|nghien cuu|loi cam doan|"
                     r"thong tin (?:them|khac|bo sung))\b[ ,&/-]*(?:(?:and|va) )?)+(?::|$)", re.I)
YEAR = r"(?:19|20)\d\d"
MONTH = r"(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|thang)[a-z]*\.? ?)?(?:\d\d?[./-])?"
JOB_DATE = re.compile(rf"\(?(?<!\d)(?:{MONTH}{YEAR} ?(?:[-–—]|to|den|until) ?(?:{MONTH}{YEAR}|present|now|current|today|nay|hien)\b|"
                      rf"\d\d?[./-]{YEAR}(?!\d| ?[a-z]))", re.I)
REFEREES = re.compile(rf"(?:{START}|[|;][^a-z|;]*)"
                      r"(?:(?:(?:(?:professional|academic|personal|character) )?(?:references?|referees?)(?: details| contacts?)?|"
                      r"(?:(?:thong tin|danh sach) )?(?:nguoi )?tham chieu|(?:thong tin|nguoi)(?: lien he)? tham khao|nguoi gioi thieu)"
                      r"[ /&]*)+\d*(?: ?\([^)]*\))? ?(?:$|[:–—-](?! ?(?:available|provided|cung cap|se cung cap)\b.*(?:request|yeu cau)))", re.I)
_LABEL = (r"(?:dia chi|noi o|cho o|(?:noi )?(?:dang ky )?ho khau|thuong tru|tam tru|(?:place of )?residence|"
          r"(?:(?:home|permanent|current|mailing|postal|residential|present|contact|street) )?address)"
          r"(?: (?:thuong tru|tam tru|hien tai|hien nay|lien he|lien lac|nha rieng|nha|tai|line))*(?: ?\([^)\n]*\))?(?: \d(?= ?:))? ?")
_REST = rf"(?:(?!{JOB_DATE.pattern}|;[^\n:;|]*:)[^\n|])*"  # to the end of the line, but not into the next field or a job date
_NEXT = rf"\n(?!{SECTION.pattern})"
ADDRESS = rf"(?:\b{_LABEL}:|{START}{_LABEL}(?=\d|$|[–—-])) ?(?:(?<![^:\w)]){_NEXT}(?=.))?{_REST}(?:(?<=,){_NEXT}{_REST})*"


def text_of(body: bytes) -> str:
    """The text of a PDF or of pasted text, without the details that point to one person."""
    text = net.pdf_text(body) if body[:5] == b"%PDF-" else body.decode("utf-8")  # a Word file or image fails here
    return clean(text)


def _plain(text: str) -> str:
    """The same text without accents. Every character keeps its position."""
    return "".join(unicodedata.normalize("NFD", c)[0] for c in text).translate({ord("đ"): "d", ord("Đ"): "D"})


def _cut(text: str, pattern: str) -> str:
    kept, end = "", 0
    for found in re.finditer(pattern, _plain(text), re.I | re.M):
        kept, end = kept + text[end:found.start()] + GONE, found.start() + len(found[0].rstrip())
    return kept + text[end:]


def _is_name(text: str) -> bool:
    return bool(re.fullmatch(r"[^\W\d_][^\W\d_.'-]*([ .'-]+[^\W\d_]+){1,5}", text)) and not NOT_A_NAME.search(text)


def _find_name(text: str) -> str:
    """The first line, or the first name in the top lines from a heading such as "CURRICULUM VITAE" on."""
    lines, below = text.split("\n")[:10], False
    if _is_name(lines[0]) and not HEADING.match(_plain(lines[0])):
        return lines[0]
    for line in lines:
        heading = HEADING.match(_plain(line))
        if GONE in line or not heading and SECTION.match(_plain(line)):
            return ""  # already cleaned, or past the top: a school or a company could look like a name
        below = below or heading
        for part in re.split(r"[|–—]| - |\b(?=(?:giới tính|ngày sinh|sinh ngày|gender|date of birth)\b)",
                             line[heading.end() if heading else 0:], flags=re.I) if below else []:
            part = part.strip(" .,:;-•*")
            if _is_name(part) and all(word[0].isupper() or len(word) < 4 for word in part.split()):  # "van", "de"
                return part
    return ""


def _without_name(text: str, name: str) -> str:
    words = re.findall(r"[^\W\d_]+", name)
    if not words:
        return text
    pattern = r"(?<![^\W\d_])(?:" + "|".join(r"[\W_]*".join(form) for form in (words, map(_plain, words))) + r")(?![^\W\d_])"
    # Two words without accents can be ordinary words ("Do An" is also "đồ án", a project), so those must match as written.
    return _cut(text, pattern) if len(words) > 2 else re.sub(pattern, GONE, text, flags=re.I)


def _without_referees(text: str) -> str:
    """From the label to the next section or the next line with job dates."""
    kept, inside = [], False
    for line in text.split("\n"):
        plain = _plain(line)
        if inside and not SECTION.match(plain) and not JOB_DATE.search(plain):
            continue
        inside = False
        if found := REFEREES.search(plain):
            line, inside = line[:found.start()] + GONE, found.start() == 0
        kept.append(line)
    return "\n".join(kept)


def clean(text: str) -> str:
    """Best effort. A name far from the top, or an address or referee without a label, stays in; the user checks the rest."""
    text = net.tidy(unicodedata.normalize("NFC", text))[:config.CV_MAX_CHARS]  # some PDFs store accents separately
    text = _without_referees(_without_name(text, _find_name(text)))
    text = _cut(text, ADDRESS)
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
