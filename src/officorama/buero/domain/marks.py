"""Was im Stand als Marke in den Verlauf gehört: Commits, Aufgaben, Fragen, Warnungen, Meetings."""

from collections.abc import Iterable, Iterator, Mapping, Sequence

from officorama.board.domain.tally import Tally
from officorama.buero.domain.events import Event, MeetingBegins, TaskDone
from officorama.buero.domain.state import Notice, NoticeKind, OfficeState, State
from officorama.shared.language import Say, in_words
from officorama.verlauf.domain.recording import Mark, MarkKind

WHOLE_PC = ""
"""Statt eines Projekts: Eine Warnung kann den ganzen PC betreffen."""


def marks(state: State, events: Sequence[Event], say: Say) -> Iterator[Mark]:
    """Alles, was gerade gilt, mit jedem Blick wieder. Wer mitschreibt, erkennt es am Schlüssel.

    Eine Warnung steht so da, wie der Nutzer sie las: in der Sprache, die gerade gilt.
    """
    folders = {each.office.id: each.office.folder for each in state.offices}
    for office in state.offices:
        yield from commits_of(office)
        if office.board:
            yield from _cards(office, office.board, state, events)
    for notice in state.for_you:
        if notice.kind is NoticeKind.WARNING:
            project = folders[notice.office] if notice.office else WHOLE_PC
            text = in_words(notice.text, say)
            yield Mark(state.at, project, MarkKind.WARNING, notice.id, notice.person, text)
    for event in events:
        if isinstance(event, MeetingBegins) and event.office in folders:
            key = event.at.isoformat()
            yield Mark(event.at, folders[event.office], MarkKind.MEETING, key, None, "Meeting")


def question_key(notice: Notice) -> str:
    """Unter diesem Schlüssel steht eine Frage im Verlauf. Eine Marke aus `AUFGABEN.md` von früher
    heißt nie so."""
    return str(notice.text) if notice.number is None else _on_board(notice.number)


def _on_board(number: int) -> str:
    return f"board {number}"


def _just_done(office: OfficeState, events: Iterable[Event]) -> Mapping[str, TaskDone]:
    return {
        event.title: event
        for event in events
        if isinstance(event, TaskDone) and event.office == office.office.id
    }


def _cards(
    office: OfficeState, board: Tally, state: State, events: Iterable[Event]
) -> Iterator[Mark]:
    """Jede Karte und jede Frage gilt einmal als neu, eine wieder geöffnete Karte danach noch
    einmal."""
    folder, just_now = office.office.folder, _just_done(office, events)
    for card in board.done:
        key, event = f"{_on_board(card.number)} {card.reopened}", just_now.get(card.title)
        at = event.at if event else state.at
        yield Mark(at, folder, MarkKind.DONE, key, card.person, card.title, again=event is not None)
    for question in board.asked:
        key = _on_board(question.number)
        yield Mark(question.since, folder, MarkKind.QUESTION, key, None, question.text)


def commits_of(office: OfficeState) -> Iterator[Mark]:
    """Die von heute, auch was der Verlauf noch nicht mitgeschrieben hat."""
    rows = [(member.person.id, member.commits or ()) for member in office.members]
    for person, commits in (*rows, (None, office.team_commits or ())):
        for commit in commits:
            # Nicht die Kennung: Ein übernommener Commit steht in zwei Branches.
            key = f"{commit.at.timestamp():.0f} {commit.title}"
            folder = office.office.folder
            yield Mark(commit.at, folder, MarkKind.COMMIT, key, person, commit.title)
