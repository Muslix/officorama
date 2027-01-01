"""Das letzte Meeting, so wie es der Raum vorspielt (Spec 6). Steht am Board noch keines, ist es das
letzte aus `RUECKBLICK.md`, bis der Nutzer die von dort übernimmt."""

from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime

from officorama.board.domain.former import is_filed
from officorama.board.domain.meetings import Meeting
from officorama.board.domain.rule import Standing
from officorama.board.domain.tally import Tally
from officorama.buero.domain.former import in_short
from officorama.buero.domain.readings import Boards, Teams
from officorama.shared.language import Language
from officorama.shared.roles import EXAMINER, Part, is_lead
from officorama.team.domain.team import Review, Round, Speech, SpeechKind, Team


def with_last_meetings(teams: Teams, boards: Boards) -> Teams:
    return {office: with_last_meeting(team, boards.get(office)) for office, team in teams.items()}


def with_last_meeting(team: Team, board: Tally | None) -> Team:
    if board and board.held_meeting:
        return replace(team, review=_review_of(board.held_meeting, board, _lead(team)))
    if team.review is None and team.former.rounds:
        return replace(team, review=_from_file(team.former.rounds[-1], _lead(team)))
    return team


def _lead(team: Team) -> str:
    """Wie die Leitung hier heißt, denn an ihrem Namen findet die Seite sie. Nennt niemand eine,
    gilt die Sprache der Datei."""
    here = next((each.name for each in team.roles if is_lead(each.name)), None)
    language = team.former.rounds[-1].language if team.former.rounds else Language.GERMAN
    return here or Part.LEAD.named(language)


def _from_file(last: Round, lead: str) -> Review:
    return Review(
        number=last.number,
        date=_day(last.held),
        change=last.change,
        speeches=tuple(_told(in_short(last), last.change, lead)),
        held=last.held,
    )


def _review_of(meeting: Meeting, board: Tally, lead: str) -> Review:
    held = meeting.ended or meeting.begun
    if is_filed(meeting):
        change = board.filed_change
        return Review(
            number=meeting.number,
            date=_day(held),
            change=change,
            speeches=tuple(_told(meeting.summary, change, lead)),
            held=held,
        )
    reform = next((each for each in board.rules if each.number == meeting.reform), None)
    rule = reform.rule if reform else None
    change = reform.change if reform else ""
    return Review(
        number=meeting.number,
        date=_day(held),
        change=change if rule and rule.is_valid else "",
        speeches=tuple(_speeches(meeting, change)),
        held=held,
        proposal=change if rule and rule.standing is Standing.PROPOSED else "",
        conflicts=meeting.conflicts,
    )


def _told(summary: str, change: str, lead: str) -> Iterator[Speech]:
    """Wer damals was sagte, weiß niemand mehr. Vorgelesen hat es die Leitung."""
    if summary:
        yield Speech(lead, SpeechKind.SUMMARY, summary)
    if change:
        yield Speech(lead, SpeechKind.CHANGE, change)


def _speeches(meeting: Meeting, change: str) -> Iterator[Speech]:
    """Wer leitet, spricht zuerst und zuletzt."""
    chair = (meeting.moderator.role if meeting.moderator else None) or EXAMINER
    if meeting.verdict:
        yield Speech(chair, SpeechKind.VERDICT, meeting.verdict)
    for each in meeting.said:
        yield Speech(each.role, SpeechKind.REVIEW, each.text)
    yield Speech(chair, SpeechKind.SUMMARY, meeting.summary)
    if change:
        yield Speech(chair, SpeechKind.CHANGE, change)


def _day(at: datetime) -> str:
    return f"{at.astimezone():%d.%m.%Y}"
