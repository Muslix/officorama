"""Die Terminals im Hintergrund: welche es gibt, wer Hilfe braucht, zeigen, verstecken (Spec 8)."""

from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import datetime, timedelta

from officorama.sitzungen.domain.session import Session
from officorama.steuerung.domain.background import Launched, Terminal, Terminals, Trouble
from officorama.steuerung.domain.launch import NoWindowError
from officorama.steuerung.domain.post import Mailbox
from officorama.steuerung.ports.terminals import Orders
from officorama.steuerung.ports.terminals import Terminals as Computer

SILENT_AFTER = timedelta(seconds=15)
"""So lange darf eine Sitzung brauchen, bis sie in der Sitzungsliste steht."""
MISSED_FOR = timedelta(minutes=5)
"""So lange sagt das Büro, dass ein Terminal gar nicht erst in Gang kam."""

MARKED_AFTER = timedelta(seconds=5)
"""Wer etwas kopiert, hat es so lange markiert. Das ist noch keine Meldung wert."""

type Process = tuple[int, int | None]


class Backstage:
    """`look` und `reveal_strangers` ruft immer derselbe Thread, alles andere darf aus jedem kommen.

    Versteckt wird nur, was in `Orders.launched` steht, also nie ein fremdes Fenster.
    """

    def __init__(self, orders: Orders, computer: Computer, now: Callable[[], datetime]) -> None:
        self._orders = orders
        self._computer = computer
        self._now = now
        self._processes: dict[str, Process] = {}
        """In welchem Prozess wir die Sitzung eines Terminals zuletzt sahen."""
        self._heard: dict[str, datetime] = {}

    def look(self, running: Sequence[Session], mailboxes: Mapping[int, Mailbox]) -> Terminals:
        """Räumt auch auf, was es nicht mehr gibt."""
        now = self._now()
        present: dict[int, Terminal] = {}
        calling: dict[str, Terminal] = {}
        # Der neueste zuletzt: Nach einem zweiten Versuch zählt der erste nicht mehr.
        for each in sorted(self._orders.launched(), key=lambda launched: launched.begun):
            session = self._session_of(each, running, mailboxes)
            if session:
                self._processes[each.id] = _process(session)
            visible = self._visible(each)
            if not self._is_there(each, visible, session, now):
                self._forget(each.id)
                continue
            if session and not each.failed:
                self._heard[each.id] = now
                present[session.pid] = Terminal(
                    each.id,
                    visible,
                    each.begun,
                    clears=each.clears and each.held,
                    leaves=each.leaves and each.held,
                    marked=_marked(each, mailboxes.get(session.pid), now),
                )
                continue
            since = max(each.begun, self._heard.get(each.id, each.begun))
            if trouble := _trouble(each, since, now):
                calling[each.session] = Terminal(each.id, visible, since, trouble)
        return Terminals(present, calling)

    def reveal_strangers(self, terminals: Terminals, shown: Collection[str]) -> None:
        """Wer in keinem Büro zu sehen ist, etwa weil es geschlossen wurde, bekommt sein Fenster
        zurück. Sonst liefe er unbemerkt."""
        for each in self._orders.launched():
            if each.id in terminals.ids() and each.id not in shown and self._visible(each) is False:
                self._set_visible(each, True)

    def show(self, terminal: str) -> None:
        """Zeigt es und holt es nach vorn. Wirft `NoWindowError`."""
        self._computer.bring_to_front(self._set_visible(self._find(terminal), True))

    def hide(self, terminal: str) -> None:
        """Wirft `NoWindowError`."""
        self._set_visible(self._find(terminal), False)

    def show_all(self) -> int:
        """Wie viele es waren, die niemand sah."""
        return self._turn_all(True)

    def hide_all(self) -> int:
        return self._turn_all(False)

    def hidden(self) -> int:
        """Wie viele Terminals gerade niemand sieht."""
        return sum(self._visible(each) is False for each in self._orders.launched())

    def _turn_all(self, visible: bool) -> int:
        found = [each for each in self._orders.launched() if self._visible(each) is (not visible)]
        for each in found:
            self._set_visible(each, visible)
        return len(found)

    def _find(self, terminal: str) -> Launched:
        found = next((each for each in self._orders.launched() if each.id == terminal), None)
        if found is None or self._visible(found) is None:
            raise NoWindowError
        return found

    def _set_visible(self, each: Launched, visible: bool) -> int:
        window = each.window or 0
        self._computer.set_visible(window, visible)
        return window

    def _visible(self, each: Launched) -> bool | None:
        """Die Nummer eines Fensters vergibt Windows neu. Unseres ist es nur, solange das
        Startskript läuft oder, falls das jemand abschoss, seine Sitzung."""
        if each.window is None or not (each.held or each.id in self._processes):
            return None
        return self._computer.is_visible(each.window)

    def _session_of(
        self, each: Launched, running: Sequence[Session], mailboxes: Mapping[int, Mailbox]
    ) -> Session | None:
        process = self._processes.get(each.id)
        for session in running:
            mailbox = mailboxes.get(session.pid)
            if (
                (mailbox is not None and mailbox.id == each.id)
                # Auch, wenn die Briefkästen gerade nicht lesbar sind.
                or _process(session) == process
                or (mailbox is None and process is None and session.id == each.session)
            ):
                return session
        self._processes.pop(each.id, None)
        return None

    def _is_there(
        self, each: Launched, visible: bool | None, session: Session | None, now: datetime
    ) -> bool:
        if each.window is None:
            return now - each.begun < MISSED_FOR
        return each.held or (session is not None and visible is not None)

    def _forget(self, terminal: str) -> None:
        self._orders.forget(terminal)
        self._processes.pop(terminal, None)
        self._heard.pop(terminal, None)


def _process(session: Session) -> Process:
    return session.pid, session.started


def _marked(each: Launched, mailbox: Mailbox | None, now: datetime) -> str | None:
    """Endet das Startskript, bleibt seine letzte Meldung liegen. Dann gilt sie nicht mehr."""
    marking = mailbox.marking if mailbox and mailbox.id == each.id and each.held else None
    return marking.id if marking and now - marking.since >= MARKED_AFTER else None


def _trouble(each: Launched, since: datetime, now: datetime) -> Trouble | None:
    if each.failed:
        return Trouble.FAILED
    if now - since < SILENT_AFTER:
        return None
    return Trouble.MISSING if each.window is None else Trouble.SILENT
