"""The user's profile. There is no name field, and the birth date never leaves this computer."""
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from . import config, db

Text = Field(default="", max_length=200)


class Stay(BaseModel):
    country: str = Field(min_length=1, max_length=80)
    months: float = Field(ge=0, le=1200)


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    graduation_date: date
    fields: list[str] = Field(min_length=1, max_length=12)
    nationality: str = Text
    birth_date: date | None = None
    degree: str = Text
    university: str = Text
    degree_country: str = Text
    grade: float | None = Field(default=None, ge=0, le=1000)
    grade_scale: float | None = Field(default=None, gt=0, le=1000)
    class_rank_percent: float | None = Field(default=None, gt=0, le=100)
    english_test: str = Text
    english_score: float | None = Field(default=None, ge=0, le=1000)
    work_hours: float | None = Field(default=None, ge=0, le=200_000)
    background: str = Field(default="", max_length=config.BACKGROUND_MAX_CHARS)  # skills, projects, interests
    lived: list[Stay] = Field(default=[], max_length=30)
    preferred_countries: list[str] = Field(default=[], max_length=60)
    excluded_countries: list[str] = Field(default=[], max_length=60)
    masters_only: bool = True
    full_funding_only: bool = True
    english_only: bool = True

    def for_search(self) -> dict:
        """The only profile fields that planning and discovery may send to the model."""
        return {
            "nationality": self.nationality or "not given",
            "fields of interest": self.fields,
            "current degree": self.degree or "not given",
            "country of current degree": self.degree_country or "not given",
            "graduation year": self.graduation_date.year,
            "background": self.background or "not given",
            "preferred countries": self.preferred_countries or "any",
            "excluded countries": self.excluded_countries or "none",
            "wants": ", ".join(text for on, text in [
                (self.masters_only, "master's level only"),
                (self.full_funding_only, "tuition and living costs paid for the whole degree; a small or symbolic fee is fine"),
                (self.english_only, "taught in English")] if on) or "any level or funding",
        }


def load() -> Profile | None:
    saved = db.row("SELECT data FROM profile WHERE id = 1")
    return Profile.model_validate_json(saved["data"]) if saved else None


def save(profile: Profile) -> None:
    db.execute("INSERT OR REPLACE INTO profile (id, data) VALUES (1, ?)", profile.model_dump_json())
