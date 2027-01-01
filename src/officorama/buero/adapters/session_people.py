"""Die Quelle „Personen“ am echten PC: wer gerade läuft und was in den Protokollen steht."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime

from officorama.buero.application.staff import Staff
from officorama.buero.domain.offers import crews_of
from officorama.buero.domain.offices import office_of
from officorama.buero.domain.readings import Offices, People, Teams
from officorama.buero.ports.sources import Reading
from officorama.shared.language import Sentence, sentence, together
from officorama.sitzungen.application.following import Follower
from officorama.sitzungen.application.running import Running, RunningSessions
from officorama.sitzungen.domain.session import Session
from officorama.steuerung.application.backstage import Backstage
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.post import Mailbox


@dataclass(frozen=True, slots=True)
class Seen:
    """Was die letzte Runde fand, bevor daraus Personen wurden."""

    sessions: tuple[Session, ...] = ()
    inside: Mapping[str, str] = field(default_factory=dict[str, str])
    """Wer in einem Büro sitzt, mit dessen Kennung."""
    complete: bool = True
    mailboxes: Mapping[int, Mailbox] = field(default_factory=dict[int, Mailbox])
    unheard: tuple[datetime, ...] = ()
    """Siehe `Steering.unheard`."""


class SessionPeople:
    name = "Personen"  # kein Text: So heißt die Quelle.
    interval = 1.0

    def __init__(
        self,
        running: RunningSessions,
        follower: Follower,
        staff: Staff,
        offices: Callable[[], Offices],
        steering: Steering,
        teams: Callable[[], Teams],
        backstage: Backstage,
    ) -> None:
        self._running = running
        self._follower = follower
        self._staff = staff
        self._offices = offices
        self._steering = steering
        self._teams = teams
        self._backstage = backstage
        self._seen = Seen()
        self._began: Mapping[str, datetime | None] = {}

    def seen(self) -> Seen:
        """Für die Prüfung, ob wir Claude Code noch verstehen. Aus jedem Thread."""
        return self._seen

    def began(self) -> Mapping[str, datetime | None]:
        """Zu jeder laufenden Sitzung der Beginn ihres Prozesses, nach der letzten Lesung."""
        return self._began

    def read(self) -> Reading[People]:
        offices = self._offices()
        # Protokolle anderer Projekte gehen uns nichts an.
        running = self._running.read()
        self._began = {each.id: each.began for each in running.sessions}
        places = {each.id: office_of(each.folder, offices) for each in running.sessions}
        inside = [each for each in running.sessions if places[each.id]]
        mailboxes, post_hint = self._post(running)
        self._seen = Seen(
            running.sessions,
            {session: office.id for session, office in places.items() if office},
            running.complete,
            mailboxes,
            self._steering.unheard(),
        )
        round_ = self._follower.read(inside)
        crews = crews_of(offices, self._teams())
        terminals = self._backstage.look(running.sessions, mailboxes)
        look = self._staff.look(offices, inside, round_, mailboxes, crews, terminals)
        shown = {each.terminal.id for each in look.people if each.terminal}
        self._backstage.reveal_strangers(terminals, shown)
        found = (running.hint, round_.hint, look.hint, post_hint)
        return Reading(look.people, look.events, together(filter(None, found)))

    def _post(self, running: Running) -> tuple[Mapping[int, Mailbox], Sentence | None]:
        """Auch Sitzungen ohne Büro zählen: Wer noch läuft, behält seinen Briefkasten."""
        try:
            return self._steering.look(running.sessions, complete=running.complete), None
        except OSError as error:
            return {}, sentence("source.mailboxes", error=type(error).__name__)
