"""Startet echte Sitzungen und weiß, welche früheren es gibt."""

from collections.abc import (
    Callable,
    Collection,
    Generator,
    Iterable,
    Iterator,
    Mapping,
    Sequence,
)
from contextlib import AbstractContextManager, contextmanager, suppress
from datetime import datetime
from pathlib import Path
from typing import Protocol

from officorama.board.domain.actors import Actor
from officorama.board.domain.refusals import BoardError
from officorama.buero.adapters.folders import Folders
from officorama.buero.application.staff import Staff
from officorama.buero.domain.starting import Earlier, as_choice, task_to_come
from officorama.buero.ports.slimming import Shelf
from officorama.buero.ports.starts import Starts
from officorama.shared.language import Language
from officorama.sitzungen.domain.earlier import EarlierSession
from officorama.steuerung.application.launching import Launcher
from officorama.steuerung.domain.launch import board_command
from officorama.steuerung.domain.models import ModelChoice
from officorama.steuerung.domain.slim import Extra, slim_settings


class Access(Protocol):
    def write(
        self, office: str, person: str, role: str = "", does: str = "", language: Language = ...
    ) -> Path:
        """Die Datei, mit der diese Person an das Board dieses Büros kommt. Wirft `OSError`."""
        ...

    def entry(self, office: str, person: str) -> Sequence[str]:
        """Der Befehl, der ihren Einstieg ausgibt."""
        ...


class PassOn(Protocol):
    def __call__(
        self, office: str, person: str, to: Actor, only: Collection[int] | None = None
    ) -> Collection[int]: ...


class SessionStarts(Starts):
    def __init__(
        self,
        launcher: Launcher,
        earlier: Callable[[str], Iterable[EarlierSession]],
        staff: Staff,
        folders: Folders,
        access: Access,
        new_session: Callable[[], str],
        answers: Callable[[str, Actor], AbstractContextManager[Sequence[str]]],
        shelf: Shelf,
        farewell: Callable[[], str | None],
        does: Callable[[str, str], str],
        pass_on: PassOn,
        speaks: Callable[[str], Language] = lambda _: Language.GERMAN,
    ) -> None:
        """`new_session` liefert die Kennung für ein neues Gespräch, wie Claude Code sie will.
        `answers`: die Antworten des Nutzers, die in diesem Büro auf diese Person warten. Startet
        sie nicht, warten sie weiter.
        `farewell`: was nach einem Fehler im versteckten Fenster steht; `None`, wenn der Nutzer
        gewöhnliche Fenster will.
        `does`: was in diesem Büro diese Rolle macht. `pass_on` gibt in einem Büro die Karten einer
        Person an die andere, siehe `Board.pass_on`; wirft `BoardError`, wenn das Board gerade
        nicht will.
        `speaks`: in welcher Sprache dieses Büro an seine Sitzungen schreibt."""
        self._launcher = launcher
        self._earlier = earlier
        self._staff = staff
        self._folders = folders
        self._access = access
        self._new_session = new_session
        self._answers = answers
        self._shelf = shelf
        self._farewell = farewell
        self._does = does
        self._pass_on = pass_on
        self._speaks = speaks

    def running(self) -> Collection[str]:
        return self._launcher.running()

    def earlier(self, folder: str, team: Collection[str] = ()) -> Iterator[Earlier]:
        known = self._staff.known()
        there: dict[str, bool] = {}
        for session in self._earlier(folder):
            if session.folder not in there:
                there[session.folder] = bool(self._folders.there([session.folder]))
            if there[session.folder]:
                yield as_choice(session, known, team)

    def start(
        self,
        office: str,
        folder: str,
        model: ModelChoice,
        name: str | None = None,
        resume: str | None = None,
        role: str | None = None,
        task: str | None = None,
        assignment: str = "",
        relieves: Sequence[Actor] = (),
        kept: Collection[Extra] | None = None,
        foresee: Callable[[str], None] = lambda _: None,
    ) -> None:
        """Wer kommt, steht schon vorher fest. Am Board ist er so vom ersten Schritt an derselbe,
        auch wenn das Büro ihn noch nicht gesehen hat."""
        session = None if resume else self._new_session()
        person = self._staff.expect(resume or session or "", office, name or "", role, folder)
        try:
            board = self._access_of(office, person, role)
            entry = self._access.entry(office, person)
            slim = None if kept is None else slim_settings(self._shelf.look(folder).extras, kept)
            foresee(person)
            me = Actor(person, name or "", role)
            with self._answers(office, me) as answers, self._cards_of(relieves, office, me):
                letters = [*answers, *([assignment] if assignment else [])]
                # Ohne Eingabe bekäme sie die Nachricht erst, wenn der Nutzer etwas tippt. Wer ein
                # altes Gespräch fortsetzt, tut das ohnehin.
                if assignment or (answers and not resume):
                    task = task or task_to_come(role, self._speaks(office))
                self._launcher.start(
                    folder,
                    model,
                    name,
                    resume,
                    session,
                    board,
                    letters,
                    task,
                    slim,
                    self._farewell(),
                    entry,
                    self._speaks(office),
                )
        except Exception:
            self._staff.expect_no_more(person)
            raise

    def expected(self, office: str, role: str) -> datetime | None:
        return self._staff.expected(office, role)

    def waiting(self, before: datetime) -> Mapping[str, str]:
        return {
            person.id: person.begins_in
            for person in self._staff.unseen()
            if person.expected
            and person.expected <= before
            and any(self._launcher.is_open(session) for session in person.sessions)
        }

    @contextmanager
    def _cards_of(self, relieved: Sequence[Actor], office: str, fresh: Actor) -> Generator[None]:
        """Sie bekommt die Karten vor dem Start, denn gleich danach liest sie, welche sie hat.
        Startet sie nicht, geht jede zurück zu dem, der sie hatte."""
        moved: list[tuple[Actor, Collection[int]]] = []
        try:
            for each in relieved:
                moved.append((each, self._pass_on(office, each.id, fresh)))
            yield
        except Exception:
            for each, cards in moved:
                with suppress(BoardError):  # Dann stehen sie als verwaist am Board.
                    self._pass_on(office, fresh.id, each, cards)
            raise

    def board_command(self, office: str, person: str, session: str, role: str | None) -> str:
        return board_command(session, self._access_of(office, person, role))

    def _access_of(self, office: str, person: str, role: str | None) -> Path:
        """Ihr Einstieg nennt auch, was ihre Rolle macht."""
        does = self._does(office, role) if role else ""
        return self._access.write(office, person, role or "", does, self._speaks(office))

    def show(self, session: str) -> bool:
        return self._launcher.show(session)
