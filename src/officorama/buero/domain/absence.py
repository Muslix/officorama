"""„Während du weg warst“: was seitdem geschah, nur aus Zahlen und Titeln."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from officorama.buero.domain.marks import question_key
from officorama.buero.domain.spending import Consumption
from officorama.buero.domain.state import Notice, NoticeKind, State
from officorama.verlauf.domain.days import News
from officorama.verlauf.domain.recording import Mark, MarkKind

_NO_QUESTION = (NoticeKind.IDEAS, NoticeKind.MEDIA, NoticeKind.WARNING)


@dataclass(frozen=True, slots=True)
class PastMark:
    office: str | None
    mark: Mark


@dataclass(frozen=True, slots=True)
class PastWarning:
    office: str | None
    mark: Mark
    over: bool
    """Sie steht nicht mehr in „Für dich“: Ihr Anlass ist vorbei, oder der Nutzer hat sie
    verstanden."""


@dataclass(frozen=True, slots=True)
class Absence:
    since: datetime
    until: datetime
    done: tuple[PastMark, ...]
    questions: tuple[Notice, ...]
    """Nur, was noch offen ist: Rückfragen, Freigaben und Fragen des Teams."""
    warnings: tuple[PastWarning, ...]
    """Auch erledigte."""
    spent: Consumption | None
    """`None`, solange der Verbrauch eines Büros unbekannt ist."""
    names: Mapping[str, str]
    """Auch, wer inzwischen gegangen ist."""


def absence(state: State, news: News, spent: Consumption | None, since: datetime) -> Absence:
    """`news` kommt aus allen Büros."""
    offices = {each.office.folder: each.office.id for each in state.offices}

    def of(kind: MarkKind) -> list[Mark]:
        return sorted((mark for mark in news.marks if mark.kind is kind), key=lambda mark: mark.at)

    asked = {(offices.get(mark.project), mark.key) for mark in of(MarkKind.QUESTION)}
    current = {notice.id for notice in state.for_you}
    return Absence(
        since=since,
        until=state.at,
        done=tuple(PastMark(offices.get(mark.project), mark) for mark in of(MarkKind.DONE)),
        questions=tuple(
            notice
            for notice in state.for_you
            if (
                (notice.office, question_key(notice)) in asked
                if notice.kind is NoticeKind.TASK
                # Wann eine Sitzung fragte, steht in ihrem Protokoll, auch wenn das Büro zu war.
                else notice.kind not in _NO_QUESTION and notice.since > since
            )
        ),
        warnings=tuple(
            PastWarning(offices.get(mark.project), mark, mark.key not in current)
            for mark in of(MarkKind.WARNING)
        ),
        spent=spent,
        names=news.names,
    )
