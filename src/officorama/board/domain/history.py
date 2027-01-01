"""Der Verlauf einer Karte, einer Frage oder eines Eintrags im Wissen: wer, wann, was."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from officorama.board.domain.actors import Actor


class What(StrEnum):
    """Die deutschen Werte stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5)."""

    CREATED = "angelegt"
    EDITED = "geaendert"
    PLANNED = "eingeplant"
    SHELVED = "zurueckgestellt"
    LATER = "spaeter"
    """Der Nutzer lässt die Idee liegen."""
    DECLINED = "abgelehnt"
    """Der Nutzer will die Idee nicht. `text` ist der Grund, wenn er einen nannte."""
    UNDECIDED = "zurueckgenommen"
    """Der Nutzer nahm seine Entscheidung über die Idee zurück."""
    ORDERED = "geordnet"
    PRIORITISED = "priorisiert"
    ASSIGNED = "verteilt"
    TAKEN = "genommen"
    GIVEN_BACK = "zurueckgegeben"
    SUBMITTED = "zum_pruefen"
    APPROVED = "gut"
    REOPENED = "wieder_offen"
    MERGED = "zusammengefuehrt"
    """Das Büro hat ihren Branch in den Hauptbranch gebracht. `text` ist der Commit."""
    BOUNCED = "nicht_zusammengefuehrt"
    """Ihr Branch ließ sich nicht zusammenführen, und das Büro gab sie zurück. `text` sagt, woran
    es liegt und was zu tun ist."""
    REACHED = "hauptbranch"
    """Git sagt etwas Neues über den abgegebenen Stand. `text` ist einer aus `Reach`."""
    CHECK_AGAIN = "erneut_pruefen"
    """In ihrem Branch kam nach dem „gut“ etwas dazu, und das Büro legte sie zurück zum Prüfen."""
    HIDDEN = "ausgeblendet"
    SHOWN = "eingeblendet"
    COMMENTED = "kommentar"
    HANDED_OVER = "uebergabe"
    """Für die nächste Sitzung. Die neueste an einer Karte gilt."""
    PASSED_ON = "weitergegeben"
    """Der Nutzer hat ihre Sitzung abgelöst. `text` nennt, wer weitermacht, `before` unter
    `RECEIVER` seine Kennung. Älteren Einträgen fehlt sie."""
    ASKED = "gefragt"
    ANSWERED = "beantwortet"
    REPLIED = "antwort_zugestellt"
    """Mit der Antwort des Nutzers geschah etwas. `text` ist, wo sie jetzt ist (`delivery.py`),
    `who`, wer sie hat oder haben soll."""
    DELIVERED = "zugestellt"
    """Vom Büro. `who` ist, wer sie bekam."""
    LEFT = "liegen_geblieben"
    """`who` bekam sie zugestellt und hat nichts mit ihr getan."""
    WITHDRAWN = "zustellung_zurueckgenommen"
    """Bevor `who` sie gelesen hat."""
    SPARED = "pruefung_erledigt"
    """`who` hatte sie zum Prüfen und erfuhr vom Büro, dass schon jemand anderes geurteilt hat."""
    TO_LEAD = "an_leitung"
    """Sie blieb zu oft liegen oder kam zu oft zurück. Mit `text` wartete sie zu lange auf diese
    Dateien."""
    HELD_BACK = "dateien_belegt"
    """Sie wäre hinausgegangen, aber jemand ändert gerade dieselben Dateien. `text` nennt sie."""
    LET_GO = "dateien_frei"
    """Darauf wartet sie nicht mehr."""
    FREED = "frei_geworden"
    """Sie wartet auf nichts mehr. `text` nennt die Nummer, die zuletzt fertig wurde."""
    REVOKED = "freigabe_weg"
    """`who` arbeitet daran und erfuhr vom Büro, dass die Antwort des Nutzers sie nicht mehr
    freigibt. `text` ist die Nummer der Frage."""
    GRANTED = "freigabe_da"
    """Danach: Die Karte wartet auf nichts mehr. Es gilt für alle Fragen, darum ohne `text`."""
    OUTDATED = "ueberholt"
    REPLACED = "ersetzt"
    """`text` ist die Nummer des Eintrags, der jetzt gilt."""
    CONFIRMED = "gilt"
    RESTORED = "wiederhergestellt"
    """Aus einer Sicherung. `text` sagt, von wann sie ist."""
    ARRIVED = "umgezogen"
    """Aus `AUFGABEN.md`."""
    MOVED_IN = "aufs_board"
    """Ab hier gilt das Board und nicht mehr `AUFGABEN.md`. Steht wie das nächste unter Nummer 0,
    denn es betrifft das ganze Büro. `before` ist die Datei, wie sie war."""
    MOVED_OUT = "in_die_datei"
    """In einer älteren Version galt ab hier wieder `AUFGABEN.md`, oder eine Sicherung aus dieser
    Zeit kam zurück. Was davor am Board hing, ist seitdem ausgeblendet (`Sheet.laid_aside`)."""
    REFORMED = "ablauf"
    """An einer Änderung am Ablauf hat sich etwas getan. `text` ist ihre Nummer, sie selbst steht
    nicht im Verlauf (`reforms.py`)."""

    OBSERVED = "beitrag"
    """An einem Beitrag hat sich etwas getan. `text` ist seine Nummer, er selbst steht nicht im
    Verlauf (`observations.py`)."""
    COMMISSIONED = "auftrag"
    """Unter `OFFICE`: An einem Auftrag hat sich etwas getan. An einer Karte: Sie gehört jetzt zu
    ihm. `text` ist seine Nummer (`commission.py`)."""
    MEETING = "meeting"
    """An einem Meeting hat sich etwas getan. `text` ist seine Nummer (`meetings.py`)."""
    ROLE_ADDED = "rolle_neu"
    """`text` ist ihr Name. Steht wie die nächsten beiden unter Nummer 0."""
    ROLE_CHANGED = "rolle_geaendert"
    """`text` ist ihr Name von jetzt, `before` der alte und was sie bisher machte."""
    ROLES_ADOPTED = "rollen_uebernommen"
    """Aus der Tabelle in `ABLAUF.md`. `before` ist die Tabelle, wie sie war, und was davon keine
    Rolle wurde."""

    RULES_TAKEN = "arbeitsregeln_uebernommen"
    """Der Nutzer holte die Regeln aus den Dateien des Teams. `before` nennt, welche Absätze er
    dabei sah, auch die, die er dort ließ, und nach wie vielen Aufgaben dort ein Rückblick fällig
    war."""
    GUIDED = "arbeitsregel"
    """An einer Arbeitsregel hat sich etwas getan. `text` ist ihre Nummer, leer beim Ordnen, und
    `before`, was geschah und wie sie bis dahin war (`guidelines.py`)."""
    TAUGHT = "arbeitsregeln_gelesen"
    """`who` kennt jetzt mehr oder weniger davon."""
    PACED = "zugleich_eingestellt"
    """Der Nutzer stellte „Nächste Aufgabe von selbst“ um."""
    ENTRUSTED = "entscheidung_ueberlassen"
    """Der Nutzer stellte um, wer über Änderungen aus einem Meeting entscheidet."""
    RECURRING = "wiederkehrend"
    """An einer wiederkehrenden Karte hat sich etwas getan. `text` ist ihre eigene Nummer, `before`,
    was geschah und wie sie bis dahin war (`recurring.py`)."""


ALSO_LAID_ASIDE = (What.ASSIGNED, What.MERGED)
"""Das schreibt das Büro auch an Karten, die `MOVED_OUT` ausgeblendet hat. Davon kommen sie nicht
wieder zum Vorschein."""
UNSEEN = (What.TAUGHT, What.PACED, What.ENTRUSTED)
"""Was sich das Büro nur merkt. An dem, was der Nutzer am Board sieht, ändert es nichts."""
OFFICE = 0
"""Unter dieser Nummer steht, was keine Karte oder Frage betrifft."""
FILE = "datei"
"""So heißt in `before` der Text von `AUFGABEN.md`."""
TITLE = "titel"
DESCRIPTION = "beschreibung"
"""So heißen dort Titel und Beschreibung einer Karte."""
_NAMING_FILES = frozenset({DESCRIPTION, "fertig_wenn", "nutzen", "erster_schritt", "dateien"})
"""So heißen dort die Texte einer Karte, in denen Dateien stehen können."""
ROLES = "rollen"
"""So heißt dort, für wen ein Eintrag im Wissen war und welche es nach dem Übernehmen gab."""
ROLE = "rolle"
TASK = "aufgabe"
"""So heißen dort Name und Aufgabe einer Rolle."""
TABLE = "tabelle"
LEFT_OUT = "ausgelassen"
RECEIVER = "empfaenger"
"""So heißt dort, wer eine Karte weiter hat. Das merkt sich das Büro, im Verlauf zeigt es das nicht:
Namen gibt es mehrmals, eine Kennung nur einmal."""
SEEN = "gesehen"
DUE = "rueckblick_ab"
READING = "lesart"
"""Zu `What.RULES_TAKEN`: wie das Büro die Dateien damals zerlegte. Fehlt es, auf die erste Art."""
ROUND = "runde"
"""Zu `What.MEETING`: So hieß die Runde in der Datei, aus der es kommt."""


@dataclass(frozen=True, slots=True)
class Entry:
    number: int
    at: datetime
    who: Actor
    what: What
    text: str = ""
    """Der Kommentar, der Grund, die Antwort oder der neue Wert."""
    before: Mapping[str, str] = field(default_factory=dict[str, str])
    """Bei geänderten Texten, was vorher dastand. So geht auch Überschriebenes nicht verloren."""
    files: tuple[str, ...] = ()
    """Wie bei der Frage: was dazu anzusehen ist."""


def last_move(entries: Iterable[Entry]) -> Entry | None:
    """Der letzte Wechsel zwischen Board und Datei; `entries` stehen unter `OFFICE`."""
    moves = [entry for entry in entries if entry.what in (What.MOVED_IN, What.MOVED_OUT)]
    return moves[-1] if moves else None


def sent_back(entries: Iterable[Entry], reopened: int) -> int:
    """Wie oft von `reopened` Malen eine Karte vom Prüfen zurückkam, ohne seit dem Mal davor fertig
    gewesen zu sein; `entries` ist ihr Verlauf, das Älteste zuerst. Wovon der Verlauf nichts weiß,
    das zählte `AUFGABEN.md`, und dort gab es kein Prüfen: Sie war fertig."""
    returns: list[bool] = []
    stages: set[What] = set()
    for entry in entries:
        if entry.what is What.REOPENED:
            returns.append(What.SUBMITTED in stages and What.APPROVED not in stages)
            stages.clear()
        else:
            stages.add(entry.what)
    # Nach dem Zurückholen einer Sicherung kennt der Verlauf mehr als die Karte.
    return sum(returns[:reopened])


def written_at(entries: Sequence[Entry]) -> datetime | None:
    """Seit wann die Texte einer Karte so dastehen, die Dateien nennen; `entries` ist ihr Verlauf,
    das Älteste zuerst."""
    changes = [entry.at for entry in entries if _NAMING_FILES & entry.before.keys()]
    return changes[-1] if changes else entries[0].at if entries else None


def comes_from_file(move: Entry) -> bool:
    """Ob mit diesem Wechsel eine `AUFGABEN.md` aufs Board kam. Ein neues Team beginnt ohne."""
    return FILE in move.before
