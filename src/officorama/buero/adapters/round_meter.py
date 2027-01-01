"""Hält einmal fest, was ein Meeting kostete, denn das Kassenbuch vergisst es nach 30 Tagen
(docs/adr/0077-meeting-mit-moderator.md). Was es nicht sicher weiß, ist nicht messbar und nie 0."""

from collections.abc import Callable, Mapping
from datetime import datetime

from officorama.board.application.meeting import Meetings
from officorama.board.domain.meetings import Meeting
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.stints import Stint
from officorama.buero.adapters.card_meter import SETTLES, Ledger
from officorama.buero.domain.readings import Boards, Office
from officorama.sitzungen.domain.fit import Doubt


class RoundMeter:
    def __init__(
        self,
        meetings: Meetings,
        doubts: Callable[[], Mapping[str, Doubt]],
        now: Callable[[], datetime],
    ) -> None:
        self._meetings = meetings
        self._doubts = doubts
        self._now = now
        self._seen: dict[str, int] = {}
        """Je Büro, bis zu welcher Änderung am Board alles gemessen ist."""

    def measure(self, office: Office, boards: Boards, ledger: Ledger) -> None:
        board = boards.get(office.id)
        if board is None or self._seen.get(office.id) == board.change:
            return
        try:
            waiting = self._meetings.unmeasured(office.id)
            ready = [each for each in waiting if self._is_ready(each, ledger)]
            for each in ready:
                self._meetings.record(office.id, each.number, self._spent(office, each, ledger))
        except BoardError:
            return  # Das sagt schon die Quelle „Board“. Beim nächsten Mal wieder.
        if len(ready) == len(waiting):
            self._seen[office.id] = board.change

    def _is_ready(self, meeting: Meeting, ledger: Ledger) -> bool:
        """Was jetzt dasteht, gilt für immer. Darum wartet es, solange niemand weiß, welche
        Sitzungen der Person gehören, oder ein Protokoll von ihr fehlt. Reicht das Kassenbuch nicht
        mehr so weit zurück, hilft auch Warten nicht."""
        chair = meeting.moderator
        if chair is None or meeting.begun < ledger.reach:
            return True
        settled = self._now() - _end(meeting) >= SETTLES
        return settled and ledger.has_read([chair.id])

    def _spent(self, office: Office, meeting: Meeting, ledger: Ledger) -> int | None:
        """Vom Auftrag bis zum Ergebnis, alles, was die Person in dieser Zeit verbrauchte."""
        chair = meeting.moderator
        if chair is None or meeting.begun < ledger.reach:
            return None
        stints = [Stint(chair.id, meeting.begun, _end(meeting))]
        if not ledger.is_whole(office, stints, self._doubts()):
            return None
        return ledger.spent(stints).weighted or None


def _end(meeting: Meeting) -> datetime:
    return meeting.ended or meeting.begun
