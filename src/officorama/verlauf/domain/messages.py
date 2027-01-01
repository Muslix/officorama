"""Nachrichten zwischen Sitzungen, jede einmal.

Sie stehen zweimal in den Protokollen: beim Absender und beim Empfänger. Gezählt wird beim Absender.
Beim Empfänger zählt nur, was zu keiner gesendeten Nachricht passt, etwa weil der Absender an einem
anderen Projekt arbeitet.

Was zusammengehört, entscheiden allein die Protokolle. Die Sitzungsliste gilt nur jetzt, nach
`/clear` steht dort eine andere Kennung: Aus ihr kommen Namen, nie die Anzahl.
"""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from officorama.verlauf.domain.directory import EVERYONE, UNKNOWN, Directory, plain
from officorama.verlauf.domain.period import Period

_AT_ONCE = timedelta()
_CLOCK_SKEW = timedelta(seconds=5)
"""So viel früher darf sie angekommen sein: Der Aufruf läuft manchmal schon, bevor er dasteht."""
_SAME_DAY = timedelta(days=1)
"""So lange darf eine Nachricht unterwegs sein, wenn nur ihr Text für den Absender spricht. Passt
auch sein Name, gibt es keine Grenze: Manche liest am Montag, was am Freitag kam."""
_DELIVERY = timedelta(minutes=5)
"""So schnell muss sie da sein, wenn ihr Text verändert ankam."""


@dataclass(frozen=True, slots=True)
class Sent:
    at: datetime
    session: str
    to: str
    """Name oder Adresse, wie die Sitzung sie angegeben hat."""
    text: str


@dataclass(frozen=True, slots=True)
class Received:
    at: datetime
    session: str
    sender: str
    """Der Name, unter dem der Absender damals lief."""
    address: str
    text: str


@dataclass(frozen=True, slots=True)
class Message:
    """Gilt für den Augenblick, in dem sie gesendet wurde; ohne Absender, in dem sie ankam."""

    at: datetime
    sender: str
    recipient: str
    text: str


def messages(
    sent: Iterable[Sent], received: Iterable[Received], directory: Directory, period: Period
) -> tuple[Message, ...]:
    """Die eines Zeitraums. `sent` und `received` beginnen früher: Was lange unterwegs war, zählt
    dort, wo es gesendet wurde. Bringt `directory` bei, wie die Sitzungen damals hießen."""
    outgoing = sorted(sent, key=lambda each: (each.at, each.session, each.to, each.text))
    incoming = sorted(received, key=lambda each: (each.at, each.session, each.sender, each.text))
    texts = _Texts(outgoing, incoming)
    names: defaultdict[str, set[str]] = defaultdict(set)
    for each in incoming:
        directory.learn_address(each.address, each.sender)
        if author := texts.only_author(each):
            directory.heard(author, each.sender)
            names[author].add(plain(each.sender))
    arrivals = _Arrivals(outgoing, names)
    alone = arrivals.match(incoming)
    for number, arrival in arrivals.found.items():
        if texts.said_once(outgoing[number]):  # sonst ist offen, wer von mehreren so hieß
            directory.addressed(arrival.session, outgoing[number].to)
    found = [
        Message(
            each.at,
            directory.name(each.session),
            _recipient(each, arrivals.found.get(number), directory),
            each.text,
        )
        for number, each in enumerate(outgoing)
        if each.at in period
    ]
    found += [
        Message(each.at, each.sender or UNKNOWN, directory.name(each.session), each.text)
        for each in alone
        if each.at in period
    ]
    return tuple(sorted(found, key=lambda each: each.at))


def _recipient(sending: Sent, arrival: Received | None, directory: Directory) -> str:
    if arrival and sending.to != EVERYONE and directory.meant(sending.to) is None:
        return directory.name(arrival.session)
    return directory.recipient(sending.to)


class _Texts:
    """Wer welchen Text gesendet hat."""

    def __init__(self, outgoing: Iterable[Sent], incoming: Iterable[Received]) -> None:
        self._sent: defaultdict[str, list[Sent]] = defaultdict(list)
        self._senders: defaultdict[str, set[str]] = defaultdict(set)
        """Die Namen, unter denen er ankam."""
        for sending in outgoing:
            self._sent[_words(sending.text)].append(sending)
        for arrival in incoming:
            self._senders[_words(arrival.text)].add(plain(arrival.sender))

    def only_author(self, arrival: Received) -> str | None:
        """Gibt es einen Text nur von einer Sitzung und unter einem Namen, heißt sie so."""
        text = _words(arrival.text)
        found = {
            each.session for each in self._sent.get(text, ()) if not _went_to_sender(each, arrival)
        }
        clear = len(found) == len(self._senders[text]) == 1 and arrival.session not in found
        return found.pop() if clear else None

    def said_once(self, sending: Sent) -> bool:
        return len(self._sent[_words(sending.text)]) == 1


class _Arrivals:
    """Sucht zu jeder angekommenen Nachricht die gesendete, die sichersten Paare zuerst."""

    def __init__(self, outgoing: Sequence[Sent], names: Mapping[str, set[str]]) -> None:
        self.found: dict[int, Received] = {}
        """Zu welcher gesendeten sie gehört. An alle: die erste, die ankam."""
        self._outgoing = outgoing
        self._names = names
        self._times = [each.at for each in outgoing]
        self._by_text: defaultdict[str, list[int]] = defaultdict(list)
        for number, each in enumerate(outgoing):
            self._by_text[_words(each.text)].append(number)

    def match(self, incoming: Iterable[Received]) -> Sequence[Received]:
        """Gibt zurück, was zu keiner gesendeten passt."""
        left = incoming
        for skew in (_AT_ONCE, _CLOCK_SKEW):
            left = self._pass(left, self._same_text, self._named, skew)
            left = self._pass(left, self._same_text, self._same_day, skew)
        return self._pass(left, self._just_before, self._altered, _CLOCK_SKEW)

    def _pass(
        self,
        incoming: Iterable[Received],
        candidates: Callable[[Received], Iterable[int]],
        fits: Callable[[Sent, Received], bool],
        skew: timedelta,
    ) -> Sequence[Received]:
        left: list[Received] = []
        for arrival in incoming:
            for number in candidates(arrival):
                sending = self._outgoing[number]
                if (
                    (number not in self.found or sending.to == EVERYONE)
                    and sending.session != arrival.session
                    and _delay(sending, arrival) >= -skew
                    and not _went_to_sender(sending, arrival)
                    and fits(sending, arrival)
                ):
                    self.found.setdefault(number, arrival)
                    break
            else:
                left.append(arrival)
        return left

    def _same_text(self, arrival: Received) -> Iterable[int]:
        return self._by_text.get(_words(arrival.text), ())

    def _just_before(self, arrival: Received) -> Iterable[int]:
        first = bisect_left(self._times, arrival.at - _DELIVERY)
        return range(first, bisect_right(self._times, arrival.at + _CLOCK_SKEW))

    def _named(self, sending: Sent, arrival: Received) -> bool:
        return plain(arrival.sender) in self._names.get(sending.session, ())

    def _same_day(self, sending: Sent, arrival: Received) -> bool:
        return _delay(sending, arrival) <= _SAME_DAY

    def _altered(self, sending: Sent, arrival: Received) -> bool:
        one, other = _words(sending.text), _words(arrival.text)
        return self._named(sending, arrival) or (other != "" and (one in other or other in one))


def _went_to_sender(sending: Sent, arrival: Received) -> bool:
    """„Danke“ an jemanden und „Danke“ von ihm sind zwei Nachrichten."""
    return plain(sending.to) in (plain(arrival.sender), plain(arrival.address))


def _delay(sending: Sent, arrival: Received) -> timedelta:
    return arrival.at - sending.at


def _words(text: str) -> str:
    return " ".join(text.split())
