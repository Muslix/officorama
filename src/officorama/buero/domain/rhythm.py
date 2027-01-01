"""Wann das Büro zum Feierabend ein Meeting vorschlägt (Spec 8).

Es beginnt nie von selbst: Der Nutzer sieht den Vorschlag, bevor er „Feierabend“ drückt.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from officorama.shared.language import Sentence, sentence
from officorama.team.domain.team import Team

WORTH_IT = 3
"""Ist seit dem letzten Meeting weniger fertig, gibt es kaum etwas zu besprechen."""
DAYS_OF_A_WEEK = 7
MEETING_AFTER = 5
"""Nach so vielen fertigen Aufgaben, solange der Nutzer nichts anderes einstellt."""
MOST_BETWEEN = 1000


class Rhythm(StrEnum):
    """Die Werte stehen so in `einstellungen.json` und in der Schnittstelle."""

    EVENING = "feierabend"
    TASKS = "aufgaben"
    """Wie viele, steht in den Einstellungen des Büros."""
    WEEK = "woche"
    BUTTON = "knopf"


@dataclass(frozen=True, slots=True)
class Advice:
    hold: bool
    why: Sentence


def advice(rhythm: Rhythm, after: int, team: Team, at: datetime) -> Advice:
    """`after`: nach so vielen fertigen Aufgaben, wenn der Nutzer sie zählen lässt."""
    done = team.done_since_review
    if rhythm is Rhythm.BUTTON:
        return Advice(hold=False, why=sentence("meeting.only_by_hand"))
    if rhythm is Rhythm.WEEK and team.review and _days(team.review.held, at) < DAYS_OF_A_WEEK:
        return Advice(hold=False, why=sentence("meeting.this_week"))
    if rhythm is Rhythm.TASKS and done < after:
        words = sentence("meeting.not_enough", count=done, due=after)
        return Advice(hold=False, why=words)
    if not done:
        return Advice(hold=False, why=sentence("meeting.nothing_done"))
    if done < WORTH_IT:
        return Advice(hold=False, why=sentence("meeting.hardly_worth_it", count=done))
    return Advice(hold=True, why=sentence("meeting.worth_it", count=done))


def rarer(rhythm: Rhythm, apart: timedelta) -> Rhythm | None:
    """Der nächstseltenere, wenn sich die Meetings nicht lohnen. Lagen sie ohnehin so weit
    auseinander (`apart`), wäre einmal die Woche nicht seltener."""
    if rhythm is Rhythm.BUTTON:
        return None
    is_weekly = rhythm is Rhythm.WEEK or apart >= timedelta(days=DAYS_OF_A_WEEK)
    return Rhythm.BUTTON if is_weekly else Rhythm.WEEK


def _days(since: datetime, at: datetime) -> int:
    """Ganze Tage: Sonst wäre es jede Woche etwas später so weit."""
    return (at.date() - since.astimezone(at.tzinfo).date()).days
