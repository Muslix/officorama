"""Was am Board nicht zusammenpasst, ohne KI gefunden (docs/adr/0090-wachrunde.md).

Das Büro ändert deswegen nichts von selbst: Es sagt es dem Nutzer, je Art eine Zeile, mit einem
Knopf, der es richtet.
"""

from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from hashlib import sha256

from officorama.board.application.answers import letter
from officorama.board.domain.card import Column
from officorama.board.domain.delivery import Stand
from officorama.board.domain.open_cards import OpenCard
from officorama.board.domain.replies import Reply
from officorama.board.domain.tally import Tally
from officorama.buero.domain.commits import card_in, card_of_branch, credited
from officorama.buero.domain.helpers import Helpers
from officorama.buero.domain.orphans import Orphan, present
from officorama.buero.domain.patrol import after_hours, may_hear
from officorama.buero.domain.readings import Checkout, Condition, Office, Person
from officorama.buero.domain.responsible import lead_of
from officorama.git.domain.reach import Reach
from officorama.git.domain.repository import Branch, Repository, Taken
from officorama.shared.language import Sentence, sentence, together

FINDING = "fund"
"""So beginnt die Kennung jeder dieser Zeilen."""
SOON = timedelta(minutes=10)
"""So lange darf eine Antwort unterwegs, jemand fort oder eine Übergabe alt sein."""
IDLE = timedelta(hours=1)
"""So lange darf jemand mit einer Karte frei sein."""
ASKED = timedelta(hours=1)
"""So lange hat jemand nach einer Nachricht vom Knopf, bis der Fund wieder dasteht."""


class Kind(StrEnum):
    """Die Werte stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5)."""

    MERGED = "schon_im_hauptbranch"
    """Der Branch ist auf dem Hauptbranch, die Karte noch offen."""
    GONE = "ohne_session"
    """In Arbeit, aber wer sie hat, ist weg."""
    IDLE = "liegt"
    """In Arbeit, aber wer sie hat, ist seit einer Stunde frei."""
    UNDELIVERED = "antwort_unterwegs"
    """Eine Antwort des Nutzers ist seit zehn Minuten bei niemandem."""
    HIDDEN = "wartet_auf_ausgeblendetes"
    OUTDATED = "uebergabe_alt"
    """Nach der Übergabe kam noch ein Commit."""


WITH_LETTER = (Kind.IDLE, Kind.UNDELIVERED, Kind.OUTDATED)
"""Hier schreibt der Knopf jemandem. Bei den anderen ändert er die Karte."""


@dataclass(frozen=True, slots=True)
class Part:
    """Eine Karte, an der es auffällt, oder eine Antwort."""

    key: str
    """Bleibt gleich, solange es dasselbe ist: Daran hängt „In Ordnung so“."""
    number: int
    text: Sentence
    since: datetime
    to: str = ""
    """Wem der Knopf schreibt oder die Karte gibt. Leer, wenn niemand dafür da ist."""
    words: Sentence | None = None
    """Was er ihm schreibt."""
    needs: tuple[int, ...] = ()
    """Worauf die Karte nicht mehr warten soll."""


@dataclass(frozen=True, slots=True)
class Finding:
    """Eine Zeile unter „Für dich“, egal wie viele Karten es betrifft."""

    kind: Kind
    office: str
    parts: tuple[Part, ...]

    @property
    def id(self) -> str:
        known = sha256("\n".join(self.keys).encode()).hexdigest()
        return f"{FINDING}:{self.kind.value}:{known[:12]}"

    @property
    def keys(self) -> tuple[str, ...]:
        return tuple(sorted(each.key for each in self.parts))

    @property
    def since(self) -> datetime:
        return min(each.since for each in self.parts)

    @property
    def text(self) -> Sentence:
        if len(self.parts) == 1:
            return self.parts[0].text
        return sentence(_MANY[self.kind], count=len(self.parts))

    @property
    def can_be_fixed(self) -> bool:
        return self.kind not in WITH_LETTER or any(each.to for each in self.parts)


_MANY = {
    Kind.MERGED: "finding.merged_many",
    Kind.GONE: "finding.gone_many",
    Kind.IDLE: "finding.idle_many",
    Kind.UNDELIVERED: "finding.undelivered_many",
    Kind.HIDDEN: "finding.hidden_many",
    Kind.OUTDATED: "finding.outdated_many",
}


def findings_in(
    office: Office,
    board: Tally,
    people: Sequence[Person],
    checkout: Checkout | None,
    orphans: Iterable[Orphan],
    coming: Collection[str],
    helpers: Helpers,
    opened: datetime | None,
    now: datetime,
) -> Iterator[Finding]:
    """`people` sind die aller Büros, `coming` die Rollen, mit denen eben jemand startete, `opened`,
    seit wann hier wieder jemand ist."""
    mine = [each for each in people if each.office == office.id]
    found: dict[Kind, Iterable[Part]] = {
        Kind.MERGED: _merged(board, mine, checkout, now),
        Kind.HIDDEN: _hidden(board, now),
    }
    # Ist niemand da oder Feierabend, ist das hier kein Fund: So endet jeder Tag.
    if present(mine) and not after_hours(office):
        found |= {
            Kind.IDLE: _idle(board, mine, helpers, now),
            Kind.OUTDATED: _outdated(board, mine, checkout, now),
        }
        # Morgens kommen die anderen vielleicht gleich und nehmen sich Karte und Antwort selbst.
        if opened and now - opened >= SOON:
            found |= {
                Kind.GONE: _gone(board, mine, orphans, coming, now),
                Kind.UNDELIVERED: _undelivered(board, mine, now),
            }
    for kind in Kind:
        parts = tuple(
            Part(
                f"{FINDING}:{kind.value}:{office.id}:{each.key}",
                each.number,
                each.text,
                each.since,
                each.to,
                each.words,
                each.needs,
            )
            for each in found.get(kind, ())
        )
        if parts:
            yield Finding(kind, office.id, parts)


def still_open(
    findings: Iterable[Finding],
    fine: Mapping[str, datetime],
    asked: Mapping[str, datetime],
    now: datetime,
) -> Iterator[Finding]:
    """Ohne das, was der Nutzer in Ordnung findet, und ohne das, wonach er eben fragte. Kommt eine
    Karte dazu, steht nur diese da. Je Karte zählt nur das Erste: Ist sie schon im Hauptbranch, muss
    niemand mehr daran weitermachen."""
    told: set[int] = set()
    for each in findings:
        parts = tuple(
            part
            for part in each.parts
            if part.key not in fine
            and not (part.key in asked and now - asked[part.key] < ASKED)
            and part.number not in told
        )
        told |= {part.number for part in parts}
        if parts:
            yield Finding(each.kind, each.office, parts)


def _merged(
    board: Tally, people: Sequence[Person], checkout: Checkout | None, now: datetime
) -> Iterator[Part]:
    if checkout is None:
        return
    at_work = {each.id for each in people if each.condition is Condition.WORKING}
    out = {each.number for each in board.dispatch.out}
    for card in board.open_cards:
        if card.number in out or (card.holder and card.holder.id in at_work):
            continue
        if tip := _arrived(card, checkout.repository):
            words = sentence("finding.merged", number=str(card.number), title=card.title)
            yield Part(f"{card.number}:{tip[:12]}", card.number, words, _since(card, now))


def _since(card: OpenCard, now: datetime) -> datetime:
    """Weiß es der Verlauf nicht, seit heute: Mit jedem Blick eine andere Zeit wäre immer neu."""
    return card.since or now.replace(hour=0, minute=0, second=0, microsecond=0)


def _arrived(card: OpenCard, repository: Repository) -> str | None:
    """Der letzte Commit ihres Branches, wenn er im Hauptbranch ist. Ein frischer Branch ohne eigene
    Arbeit ist es auch, zählt aber nicht, und nicht, was vor dem letzten Zurückkommen entstand."""
    commits = {each.id: each for each in repository.commits}
    if card.column is Column.CHECKING:
        handed = card.handed_in
        if handed is None or handed.tip is None or handed.reached.reach is not Reach.THERE:
            return None
        commit, branch = handed.tip.commit, handed.tip.branch
        # Wer gleich auf dem Hauptbranch baut, hat keinen: Dort ist alles immer schon da.
        own = commits[commit].worktree if commit in commits else None
        known = any(each.name == branch for each in repository.branches)
        return commit if branch and (own or known) else None

    def is_done(branch: Branch) -> bool:
        if not (branch.taken and branch.name and card_of_branch(branch.name) == card.number):
            return False
        commit = commits.get(branch.tip)
        if commit is None:
            return branch.taken is Taken.BY_CONTENT and card.returned is None
        if card.returned and commit.at <= card.returned:
            return False
        named = commit.worktree is not None or card_in(commit.title) == card.number
        return named or branch.taken is Taken.BY_CONTENT

    return next((each.tip for each in repository.branches if is_done(each)), None)


def _hidden(board: Tally, now: datetime) -> Iterator[Part]:
    for card in board.open_cards:
        if card.hidden_needs:
            needs = together((str(each) for each in card.hidden_needs), "cards.need_and") or ""
            number = str(card.number)
            words = sentence("finding.hidden", number=number, title=card.title, needs=needs)
            key = f"{number}:{','.join(map(str, card.hidden_needs))}"
            yield Part(key, card.number, words, _since(card, now), needs=card.hidden_needs)


def _gone(
    board: Tally,
    people: Sequence[Person],
    orphans: Iterable[Orphan],
    coming: Collection[str],
    now: datetime,
) -> Iterator[Part]:
    """Wer eben erst ging, kommt vielleicht gleich wieder."""
    cards = {card.number: card for card in board.open_cards}
    since = {each.id: each.since for each in people}
    starting = {role.casefold() for role in coming}
    for orphan in orphans:
        card, left = cards[orphan.number], since.get(orphan.by.id)
        if (left and now - left < SOON) or (orphan.by.role or "").casefold() in starting:
            continue
        heir = orphan.heirs[0] if orphan.heirs else None
        words = sentence(
            "finding.gone" if heir else "finding.gone_back",
            number=str(orphan.number),
            title=card.title,
            who=orphan.by.name,
            heir=heir.name if heir else "",
        )
        key = f"{orphan.number}:{orphan.by.id}"
        gone = left or _since(card, now)
        yield Part(key, orphan.number, words, gone, to=heir.id if heir else "")


def _free_holders(board: Tally, people: Iterable[Person]) -> Iterator[tuple[OpenCard, Person]]:
    """Karten in Arbeit bei jemandem, der nichts tut und auf niemanden wartet."""
    here = {
        each.id: each
        for each in people
        if each.condition is Condition.FREE and each.pause is None and each.relief is None
    }
    for card in board.open_cards:
        holder = card.holder.id if card.holder else ""
        if holder in here and not any(each.holds(card.number, holder) for each in board.asked):
            yield card, here[holder]


def _idle(
    board: Tally, people: Sequence[Person], helpers: Helpers, now: datetime
) -> Iterator[Part]:
    helped = {each.session for each in helpers.helpers if each.ended is None}
    for card, person in _free_holders(board, people):
        # Wer sie eben erst bekam, liegt noch nicht darauf.
        idle = max(person.since, card.since or person.since)
        if now - idle < IDLE or not helped.isdisjoint(person.all_sessions):
            continue
        number, title, since = card.number, card.title, _clock(idle, now)
        yield Part(
            f"{number}:{person.id}:{_stamp(idle)}",
            number,
            sentence("finding.idle", number=str(number), title=title, who=person.name, time=since),
            idle,
            to=person.id if may_hear(person) else "",
            words=sentence("finding.idle_to_session", number=str(number), title=title, time=since),
        )


def _undelivered(board: Tally, people: Sequence[Person], now: datetime) -> Iterator[Part]:
    """Kann das Büro dort nicht schreiben, steht das schon für sich unter „Für dich“."""
    lead = lead_of(people[0].office, people)
    for reply in board.replies:
        at = reply.question.answered_at
        if at is None or now - at < SOON or not _is_underway(reply, people):
            continue
        number, question = str(reply.number), reply.question.text
        yield Part(
            f"{number}:{_stamp(at)}",
            reply.number,
            sentence(
                "finding.undelivered", number=number, question=question, who=reply.wanted.name
            ),
            at,
            to=lead.id if lead and may_hear(lead) else "",
            words=sentence(
                "finding.undelivered_to_lead", who=reply.wanted.name, letter=letter(reply)
            ),
        )


def _is_underway(reply: Reply, people: Iterable[Person]) -> bool:
    """Noch bei niemandem. Liegt sie im Briefkasten von jemandem, der arbeitet, liest er sie nach
    dem laufenden Schritt; ist er frei, hätte sie ihn längst geweckt."""
    delivery = reply.delivery
    if delivery.stand in (Stand.WAITING, Stand.UNDERWAY):
        return True
    to = delivery.to.id if delivery.to else ""
    free = any(each.id == to and each.condition is Condition.FREE for each in people)
    return delivery.stand is Stand.SENT and not delivery.read and free


def _outdated(
    board: Tally, people: Sequence[Person], checkout: Checkout | None, now: datetime
) -> Iterator[Part]:
    """Nur, wenn sie dort nicht mehr weiterarbeitet: Mittendrin ist jede Übergabe älter."""
    written = {held.number: held.handed for held in board.held}
    idle = [
        (card.number, card.title, person, at)
        for card, person in _free_holders(board, people)
        if (at := written.get(card.number)) and now - person.since >= SOON
    ]
    if checkout is None or not idle:
        return
    credits = credited(checkout, people, ())
    for number, title, person, at in idle:
        later = [
            each.commit.at
            for each in credits
            if each.person and each.person.id == person.id and each.commit.at > at
        ]
        if later:
            yield Part(
                f"{number}:{_stamp(at)}",
                number,
                sentence("finding.outdated", number=str(number), title=title, who=person.name),
                min(later),
                to=person.id if may_hear(person) else "",
                words=sentence("finding.outdated_to_session", number=str(number), title=title),
            )


def _clock(moment: datetime, now: datetime) -> str:
    return f"{moment.astimezone(now.tzinfo):%H:%M}"


def _stamp(moment: datetime) -> str:
    return f"{moment.astimezone(UTC):%Y%m%dT%H%M%S}"
