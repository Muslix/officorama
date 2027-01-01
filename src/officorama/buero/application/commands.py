"""Was der Nutzer einer Person, einem Büro oder allen sagt (docs/spec.md, Abschnitt 8)."""

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.readings import Offices, People, Person
from officorama.buero.ports.controls import Controls
from officorama.buero.ports.roles import UnknownPersonError
from officorama.steuerung.domain.inquiry import Reply
from officorama.steuerung.domain.post import NotSteerableError, Post


@dataclass(frozen=True, slots=True)
class Reached:
    """Wer erreicht wurde und wer nicht: Bei mehreren hält einer die anderen nie auf."""

    people: Mapping[str, str]
    """Je Person, was dabei herauskam, bei einer Nachricht deren Kennung."""
    missed: tuple[str, ...]


class Commands:
    def __init__(
        self,
        controls: Controls | None,
        offices: Callable[[], Offices],
        people: Callable[[], People],
        mute: Callable[[], Collection[str]] = frozenset,
    ) -> None:
        """`mute`: Die Hooks dieser Personen melden sich nicht mehr, also käme nichts an. Wer auf
        „Hold“ steht, ist nie dabei."""
        self._controls = controls
        self._offices = offices
        self._people = people
        self._mute = mute

    def enclose(self, file: str, data: bytes) -> str:
        """Für `enclosures` in der nächsten Nachricht, an wen auch immer sie geht."""
        if self._controls is None:
            raise NotSteerableError
        return self._controls.enclose(file, data)

    def write(self, person: str, text: str, enclosures: Sequence[str] = ()) -> str:
        controls, mailbox = self._listening(person)
        return controls.write(mailbox, text, enclosures)

    def hint(self, person: str, text: str) -> str:
        """Von anderen, nicht vom Nutzer. Er kommt mit, sobald sie ohnehin arbeitet."""
        controls, mailbox = self._listening(person)
        return controls.hint(mailbox, text)

    def is_delivered(self, mailbox: str, letter: str) -> bool:
        return self._controls is not None and self._controls.is_delivered(mailbox, letter)

    def retract(self, mailbox: str, letter: str) -> None:
        """Einen Hinweis des Büros, auch wenn seine Sitzung eben gegangen ist. Siehe `Controls`."""
        if self._controls is None:
            raise NotSteerableError
        self._controls.withdraw(mailbox, letter)

    def post(self) -> Post | None:
        """Siehe `Controls`."""
        return self._controls.post() if self._controls else None

    def withdraw(self, person: str, letter: str) -> str:
        """Liefert den Briefkasten, in dem sie lag."""
        controls, mailbox = self._mailbox(person)
        controls.withdraw(mailbox, letter)
        return mailbox

    def clear(self, person: str, afterwards: str | None = None) -> str:
        """Bittet darum, den Kontext ihres Gesprächs zu leeren. `afterwards` weckt sie danach.
        Liefert die Kennung der Bitte."""
        controls, mailbox = self._listening(person)
        session, looked = self._seen(person)
        return controls.clear(mailbox, session, looked, afterwards)

    def leave(self, person: str) -> str:
        """Bittet darum, ihre Sitzung zu beenden. Liefert die Kennung der Bitte."""
        controls, mailbox = self._listening(person)
        return controls.leave(mailbox, *self._seen(person))

    def stay(self, person: str) -> None:
        """Nimmt die Bitte zurück, ihre Sitzung zu beenden, wenn es eine gibt."""
        controls, mailbox = self._mailbox(person)
        controls.stay(mailbox)

    def answer(self, person: str, inquiry: str, replies: Sequence[Reply]) -> None:
        controls, mailbox = self._listening(person)
        controls.answer(mailbox, inquiry, replies)

    def hold(self, person: str) -> None:
        controls, mailbox = self._listening(person)
        controls.hold(mailbox)

    def release(self, person: str) -> None:
        controls, mailbox = self._mailbox(person)
        controls.release(mailbox)

    def unmark(self, person: str) -> None:
        """Hebt auf, was in ihrem Terminal markiert ist. Ist nichts mehr markiert, geschieht
        nichts."""
        controls, mailbox = self._mailbox(person)
        terminal = self._person(person).terminal
        if terminal and terminal.marked:
            controls.unmark(mailbox, terminal.marked)

    def write_to_office(self, office: str, text: str, enclosures: Sequence[str] = ()) -> Reached:
        return self._each(
            office, lambda controls, mailbox: controls.write(mailbox, text, enclosures)
        )

    def hold_all(self, office: str | None = None) -> Reached:
        """Ohne `office` jede Sitzung, die das Büro gestartet hat."""
        return self._each(office, lambda controls, mailbox: controls.hold(mailbox))

    def release_all(self, office: str | None = None) -> Reached:
        return self._each(office, lambda controls, mailbox: controls.release(mailbox), always=True)

    def _listening(self, person: str) -> tuple[Controls, str]:
        if person in self._mute():
            raise NotSteerableError
        return self._mailbox(person)

    def _seen(self, person: str) -> tuple[str, datetime]:
        """Ihr Gespräch und wann das Büro es zuletzt ansah."""
        found = self._person(person)
        looked = found.signals.looked if found.signals else found.since
        return found.all_sessions[-1], looked

    def _mailbox(self, person: str) -> tuple[Controls, str]:
        found = self._person(person)
        if self._controls is None or found.mailbox is None:
            raise NotSteerableError
        return self._controls, found.mailbox

    def _person(self, person: str) -> Person:
        found = next((each for each in self._people() if each.id == person), None)
        if found is None:
            raise UnknownPersonError
        return found

    def _each(
        self,
        office: str | None,
        command: Callable[[Controls, str], str | None],
        always: bool = False,
    ) -> Reached:
        """`always`: auch an wen, dessen Hooks sich nicht melden."""
        if office is not None and all(each.id != office for each in self._offices()):
            raise UnknownOfficeError
        if self._controls is None:
            return Reached({}, ())
        owners = {
            person.mailbox: person.id
            for person in self._people()
            if person.mailbox and office in (None, person.office)
        }
        mute = () if always else self._mute()
        everyone = self._controls.everyone() if office is None else ()
        reached: dict[str, str] = {}
        missed: list[str] = []
        for mailbox in dict.fromkeys((*owners, *everyone)):
            # Eine Sitzung aus einem geschlossenen Büro hat dort niemanden, der für sie steht.
            name = owners.get(mailbox, mailbox)
            if name in mute:
                missed.append(name)
                continue
            try:
                reached[name] = command(self._controls, mailbox) or ""
            except NotSteerableError, OSError:
                missed.append(name)
        return Reached(reached, tuple(missed))
