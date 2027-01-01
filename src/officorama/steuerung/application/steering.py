"""Schreibt den Sitzungen, die das Büro gestartet hat, und hält sie an."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from officorama.shared.language import Language
from officorama.sitzungen.domain.session import Session
from officorama.steuerung.domain.clearing import Clearing
from officorama.steuerung.domain.enclosures import name_of, superfluous, with_enclosures
from officorama.steuerung.domain.inquiry import AnsweredError, Reply, answers
from officorama.steuerung.domain.post import Letter, Mailbox, Post, introduction, without_password
from officorama.steuerung.ports.enclosures import Enclosures
from officorama.steuerung.ports.mailboxes import Mailboxes

GONE_AFTER = timedelta(minutes=1)
"""So lange muss eine Sitzung fehlen, bis ihr Briefkasten verschwindet: Eine Liste, die sich einmal
nicht lesen ließ, nimmt niemandem die Post weg."""
NEVER_CAME_AFTER = timedelta(days=1)
"""So lange darf ein Start dauern, etwa weil im Terminal noch eine Frage offen ist."""
TIDY_EVERY = timedelta(hours=1)
"""So oft sehen wir nach, welche Anhänge zu alt sind."""

type Process = tuple[int, int | None]


@dataclass(frozen=True, slots=True)
class Start:
    """Was `claude` beim Start mitbekommt, damit das Büro ihm schreiben kann."""

    mailbox: str
    settings: Path
    """Für `--settings`."""
    introduction: str
    """Für `--append-system-prompt`."""


class Steering:
    """`look` ruft immer derselbe Thread, alles andere darf aus jedem kommen."""

    def __init__(
        self,
        mailboxes: Mailboxes,
        enclosures: Enclosures,
        now: Callable[[], datetime],
        new_secret: Callable[[], str],
    ) -> None:
        """`new_secret` liefert Ziffern in Hex."""
        self._mailboxes = mailboxes
        self._enclosures = enclosures
        self._now = now
        self._new_secret = new_secret
        self._processes: dict[str, Process] = {}
        """Zu welchem Prozess ein Briefkasten gehört, sobald wir es einmal gesehen haben."""
        self._missed: dict[str, datetime] = {}
        self._living: tuple[str, ...] = ()
        self._unheard: tuple[datetime, ...] = ()
        self._post: Post | None = None
        self._tidied: datetime | None = None

    def prepare(
        self,
        slim: Mapping[str, object],
        entry: Sequence[str] = (),
        language: Language = Language.GERMAN,
    ) -> Start:
        """Für jeden Start ein eigener Briefkasten mit eigenem Kennwort. `slim` und `entry`: siehe
        `Mailboxes.create`."""
        mailbox, password = self._new_secret(), self._new_secret()
        settings = self._mailboxes.create(mailbox, password, slim, entry, language)
        return Start(mailbox, settings, introduction(password, language))

    def discard(self, mailbox: str) -> None:
        """Aus dem Start wurde nichts."""
        self._mailboxes.remove(mailbox)

    def look(self, running: Sequence[Session], *, complete: bool = True) -> Mapping[int, Mailbox]:
        """Je Prozess einer laufenden Sitzung ihr Briefkasten. Räumt auf, was niemand mehr braucht.

        `complete` ist falsch, wenn die Sitzungsliste nicht ganz zu lesen war. Wirft `OSError`,
        wenn der Ordner mit den Briefkästen gerade nicht zu lesen ist.
        """
        now = self._now()
        found: dict[int, Mailbox] = {}
        post: dict[str, tuple[Letter, ...]] = {}
        unheard: list[datetime] = []
        try:
            mailboxes = self._mailboxes.all()
        except OSError:
            self._post = None
            raise
        for mailbox in mailboxes:
            session = self._owner(mailbox, running)
            if session:
                self._processes[mailbox.id] = _process(session)
                self._missed.pop(mailbox.id, None)
                found[session.pid] = mailbox
            elif complete and self._is_over(mailbox, now):
                self._mailboxes.remove(mailbox.id)
                continue
            elif mailbox.session is None:
                unheard.append(mailbox.changed)
            post[mailbox.id] = mailbox.letters
        self._post, self._unheard = post, tuple(unheard)
        self._living = tuple(mailbox.id for mailbox in found.values())
        if self._tidied is None or now - self._tidied >= TIDY_EVERY:
            self._tidy(now)
        return found

    def everyone(self) -> tuple[str, ...]:
        """Alle Briefkästen, deren Sitzung zuletzt lief."""
        return self._living

    def unheard(self) -> tuple[datetime, ...]:
        """Wann das Büro die startete, deren Hooks sich bis zum letzten `look` nie meldeten."""
        return self._unheard

    def post(self) -> Post | None:
        """Was zuletzt in jedem Briefkasten lag, den es noch gibt. Aus anderen kommt nichts mehr an.

        `None`, solange wir es nicht wissen: noch nicht gelesen oder zuletzt nicht zu lesen.
        """
        return self._post

    def enclose(self, file: str, data: bytes) -> str:
        """Legt ab, was gleich an eine Nachricht kommt, und liefert seinen Namen.

        Der Name der Datei, `file`, sagt nur, was es ist.
        """
        now = self._now()
        name = name_of(file, data, now, self._new_secret())
        self._enclosures.keep(name, data)
        self._tidy(now)
        return name

    def write(self, mailbox: str, text: str, enclosures: Sequence[str] = ()) -> str:
        """Wirft `UnknownEnclosureError`, wenn einer der Anhänge fehlt. Dann geht nichts hinaus."""
        paths = [self._enclosures.path(name) for name in dict.fromkeys(enclosures)]
        language = self._mailboxes.language(mailbox) if paths else Language.GERMAN
        return self._mailboxes.write(mailbox, with_enclosures(text, paths, language), self._now())

    def hint(self, mailbox: str, text: str) -> str:
        """Was andere Sitzungen schrieben. Es darf nie aussehen wie ein Wort des Nutzers."""
        return self._mailboxes.write(mailbox, without_password(text), self._now(), quiet=True)

    def is_delivered(self, mailbox: str, letter: str) -> bool:
        return self._mailboxes.is_delivered(mailbox, letter)

    def withdraw(self, mailbox: str, letter: str) -> None:
        for enclosure in self._mailboxes.withdraw(mailbox, letter):
            self._enclosures.remove(enclosure)

    def answer(self, mailbox: str, inquiry: str, replies: Sequence[Reply]) -> None:
        """Wirft `AnsweredError`, wenn es zu spät ist, und `UnfitReplyError`."""
        asked = self._mailboxes.inquiry(mailbox)
        if asked is None or asked.id != inquiry:
            raise AnsweredError
        self._mailboxes.answer(mailbox, inquiry, answers(asked.questions, replies))

    def clear(
        self, mailbox: str, session: str, looked: datetime, afterwards: str | None = None
    ) -> str:
        """Bittet darum, den Kontext dieses Gesprächs zu leeren. Liefert die Kennung der Bitte.
        `looked` und `afterwards`: siehe `Clearing`."""
        wanted = Clearing(self._new_secret(), session, looked, afterwards)
        self._mailboxes.clear(mailbox, wanted, self._now())
        return wanted.id

    def leave(self, mailbox: str, session: str, looked: datetime) -> str:
        """Bittet darum, dieses Gespräch zu beenden. Liefert die Kennung der Bitte."""
        wanted = Clearing(self._new_secret(), session, looked)
        self._mailboxes.leave(mailbox, wanted)
        return wanted.id

    def stay(self, mailbox: str) -> None:
        self._mailboxes.stay(mailbox)

    def unmark(self, mailbox: str, marking: str) -> None:
        self._mailboxes.unmark(mailbox, marking)

    def hold(self, mailbox: str) -> None:
        self._mailboxes.hold(mailbox)

    def release(self, mailbox: str) -> None:
        self._mailboxes.release(mailbox)

    def _tidy(self, now: datetime) -> None:
        self._tidied = now
        for name in superfluous(self._enclosures.all(), now):
            self._enclosures.remove(name)

    def _owner(self, mailbox: Mailbox, running: Sequence[Session]) -> Session | None:
        process = self._processes.get(mailbox.id)
        for session in running:
            if process is None:
                if session.id == mailbox.session and _was_there(session, mailbox):
                    return session
            elif _process(session) == process:  # Auch gleich nach `/clear`.
                return session
        return None

    def _is_over(self, mailbox: Mailbox, now: datetime) -> bool:
        if mailbox.session is None:
            return now - mailbox.changed > NEVER_CAME_AFTER
        return now - self._missed.setdefault(mailbox.id, now) > GONE_AFTER


def _process(session: Session) -> Process:
    return session.pid, session.started


def _was_there(session: Session, mailbox: Mailbox) -> bool:
    """Von Hand fortgesetzt trägt sie dieselbe Kennung, hat aber keine Hooks mehr.

    Dann begann ihr Prozess erst, nachdem sich die alte zuletzt gemeldet hatte.
    """
    began = session.began
    return began is None or mailbox.reported is None or began <= mailbox.reported


@dataclass(frozen=True, slots=True)
class Released:
    released: int = 0
    failed: int = 0
    """Diese sind noch angehalten."""


def release_all(mailboxes: Mailboxes) -> Released:
    """Löst jedes „Hold“, auch ohne laufendes Büro. Klemmt eines, gehen die anderen trotzdem."""
    held = [mailbox.id for mailbox in mailboxes.all() if mailbox.hold]
    failed = 0
    for mailbox in held:
        try:
            mailboxes.release(mailbox)
        except OSError:
            failed += 1
    return Released(len(held) - failed, failed)
