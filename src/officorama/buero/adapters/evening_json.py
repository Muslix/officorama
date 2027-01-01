"""Der Feierabend eines Büros in `einstellungen.json`: So geht er nach einem Neustart weiter."""

from typing import Annotated

from pydantic import AwareDatetime, BaseModel, BeforeValidator, Field, ValidationError

from officorama.buero.domain.evening import Evening, Meeting, MeetingStage, Told


class _Told(BaseModel):
    asked: AwareDatetime = Field(alias="ab")
    until: AwareDatetime = Field(alias="bis")
    text: str = ""
    said: AwareDatetime | None = Field(alias="gesagt", default=None)
    letter: str | None = Field(alias="nachricht", default=None)
    hurried: bool = Field(alias="nur_sichern", default=False)
    without: bool = Field(alias="ohne", default=False)
    gone: bool = Field(alias="weg", default=False)
    heard: bool = Field(alias="gelesen", default=False)
    for_meeting: bool = Field(alias="zum_meeting", default=False)


def _known(stage: object) -> object:
    """Bis Dezember 2026 schrieb danach noch die Leitung den Rückblick. Diese Stufe gibt es nicht
    mehr."""
    return MeetingStage.CHECKING if stage == "rueckblick" else stage


class _Meeting(BaseModel):
    since: AwareDatetime = Field(alias="seit")
    stage: Annotated[MeetingStage, BeforeValidator(_known)] = Field(
        alias="stufe", default=MeetingStage.WAITING
    )
    round: int = Field(alias="nach_rueckblick", default=0)
    examiner: str | None = Field(alias="pruefer", default=None)
    hired: bool = Field(alias="eigens_gestartet", default=False)
    why: str = Field(alias="warum", default="")


class _Evening(BaseModel):
    begun: AwareDatetime = Field(alias="seit")
    home: bool = Field(alias="nach_hause")
    told: dict[str, _Told] = Field(alias="personen")
    over: AwareDatetime | None = Field(alias="vorbei", default=None)
    stays: tuple[str, ...] = Field(alias="bleiben", default=())
    meeting: _Meeting | None = None


def evening_as_json(evening: Evening | None) -> dict[str, object]:
    if evening is None:
        return {}
    kept = _Evening.model_validate(evening, from_attributes=True, by_name=True, by_alias=False)
    return {"feierabend": kept.model_dump(mode="json", by_alias=True, exclude_defaults=True)}


def evening_from(raw: object) -> Evening | None:
    """Was nicht zu verstehen ist, schickt niemanden nach Hause."""
    if raw is None:
        return None
    try:
        kept = _Evening.model_validate(raw)
    except ValidationError:
        return None
    told = {
        person: Told(
            each.asked,
            each.until,
            each.text,
            each.said,
            each.letter,
            each.hurried,
            each.without,
            each.gone,
            each.heard,
            each.for_meeting,
        )
        for person, each in kept.told.items()
    }
    held = kept.meeting
    meeting = held and Meeting(
        held.since, held.stage, held.round, held.examiner, held.hired, held.why
    )
    return Evening(kept.begun, kept.home, told, kept.over, kept.stays, meeting)
