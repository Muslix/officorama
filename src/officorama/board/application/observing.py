"""Beiträge: Was jemandem auffiel, kommt dorthin, wo es hilft (docs/adr/0057-beitraege.md)."""

from collections.abc import Callable, Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum, auto

from officorama.board.application.knowledge import pin
from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.history import OFFICE, ROLES, Entry, What
from officorama.board.domain.insight import Insight, Kind
from officorama.board.domain.knowledge import InsightDraft, insight_of, noted, widened
from officorama.board.domain.observations import (
    Observation,
    ObservationDraft,
    Reached,
    Way,
    closed,
    for_more,
    has_said,
    is_from,
    known_insight,
    next_number,
    tidy_drafts,
    twin_of,
    with_voice,
    withdrawn,
    without,
)
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.wording import LONGEST_TITLE, cut
from officorama.board.ports.store import Sheet, Store


class Fresh(Enum):
    """Was beim Melden herauskam."""

    NEW = auto()
    JOINED = auto()
    """Anderen fiel es schon auf. Jetzt wiegt es mehr."""
    AGAIN = auto()
    """Er selbst oder seine Rolle hat es schon gemeldet. Neu ist höchstens, für wen es ist."""


@dataclass(frozen=True, slots=True)
class Noticed:
    fresh: Fresh
    way: Way
    number: int | None
    """`None`, wenn es schon im Wissen steht und nie ein Beitrag war."""
    roles: tuple[str, ...]
    """Für wen es jetzt ist, im Wissen auch durch andere. Leer: für alle."""
    insight: int | None


class Observing:
    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now

    def every(self, office: str) -> Sequence[Observation]:
        with self._store.reading(office) as sheet:
            return sheet.observations()

    def notice(
        self, office: str, drafts: Collection[ObservationDraft], actor: Actor
    ) -> tuple[Noticed, ...]:
        """Alle zusammen oder keiner. Was schon dasteht, bekommt eine Stimme dazu."""
        tidied = tidy_drafts(drafts, actor)
        with self._store.changing(office) as sheet:
            return tuple(self._notice(sheet, draft, actor) for draft in tidied)

    def close(self, office: str, number: int, reason: str, actor: Actor) -> Observation:
        with self._store.changing(office) as sheet:
            known = _find(sheet, number)
            new = closed(known, actor, self._now(), reason)
            self._save(sheet, new, actor)
        return new

    def reach(self, office: str, number: int, crew: Iterable[Actor]) -> tuple[Actor, ...]:
        """Wer ihn jetzt bekommt. Ab hier gilt er als verteilt, auch wenn zwei zugleich fragen."""
        with self._store.changing(office) as sheet:
            known, at = _find(sheet, number), self._now()
            found = tuple(
                Reached(role, actor, at)
                for actor in crew
                if (role := known.role_of(actor)) is not None
            )
            if found:
                new = replace(known, reached=(*known.reached, *found))
                self._save(sheet, new, *(each.who for each in found))
        return tuple(each.who for each in found)

    def missed(self, office: str, number: int, person: str) -> None:
        """Nach `reach`, wenn die Nachricht doch nicht hinausging. Er wartet dann weiter."""
        with self._store.changing(office) as sheet:
            known = _find(sheet, number)
            for each in known.reached:
                if each.who.id == person:
                    self._save(sheet, without(known, person), each.who)

    def withdrawn(self, office: str, number: int, person: str) -> None:
        """Der Nutzer zog den Hinweis zurück, bevor `person` ihn las. Er geht an niemanden mehr."""
        with self._store.changing(office) as sheet:
            new = withdrawn(_find(sheet, number), person, USER, self._now())
            self._save(sheet, new, USER)

    def _notice(self, sheet: Sheet, draft: ObservationDraft, actor: Actor) -> Noticed:
        known, at = sheet.observations(), self._now()
        number = next_number(known)
        # Was überholt ist, hilft niemandem mehr: Dann ist es neu.
        still = [each for each in known if each.insight is None or _is_valid(sheet, each.insight)]
        twin = twin_of(draft, still, actor, at)
        if twin:
            again = has_said(twin, actor)
            new = for_more(twin, draft) if again else with_voice(twin, draft, actor, at)
            if new != twin:
                self._save(sheet, new, actor)
            insight = self._widen(sheet, twin.insight, draft, actor) if twin.insight else None
            return _noticed(Fresh.AGAIN if again else Fresh.JOINED, new, insight)
        new = Observation(number, draft.way, draft.text, actor, at, draft.proof, draft.roles)
        if draft.way.kind is None:
            self._save(sheet, new, actor)
            return _noticed(Fresh.NEW, new)
        known_as = known_insight(draft, sheet.contents().insights.values(), actor)
        if known_as is None:
            insight = self._propose(sheet, draft, draft.way.kind, actor, at)
        else:
            insight = self._widen(sheet, known_as.number, draft, actor)
            if is_from(insight, actor):
                return Noticed(Fresh.AGAIN, draft.way, None, insight.roles, insight.number)
        new = replace(new, insight=insight.number)
        self._save(sheet, new, actor)
        return _noticed(Fresh.JOINED if known_as else Fresh.NEW, new, insight)

    def _widen(self, sheet: Sheet, number: int, draft: ObservationDraft, actor: Actor) -> Insight:
        """Sonst käme es bei denen, für die es auch ist, nie in den Einstieg."""
        known = insight_of(sheet.contents(), number)
        new = widened(known, draft.roles)
        if new != known:
            sheet.save_insights((new,))
            before = {ROLES: ", ".join(known.roles)}
            sheet.add(Entry(number, self._now(), actor, What.EDITED, before=before))
        return new

    def _propose(
        self, sheet: Sheet, draft: ObservationDraft, kind: Kind, actor: Actor, at: datetime
    ) -> Insight:
        title = cut(" ".join(draft.text.split()), LONGEST_TITLE)
        text = "" if title == draft.text else draft.text
        # Was der Nutzer selbst schreibt, muss er nicht noch bestätigen.
        proposed = not actor.is_user
        wanted = InsightDraft(kind, title, text, draft.proof, draft.roles, proposed=proposed)
        insights = noted(wanted, actor, at, sheet.contents())
        pin(sheet, insights, actor)
        return insights[0]

    def _save(self, sheet: Sheet, new: Observation, *who: Actor) -> None:
        sheet.save_observations((new,))
        for each in who:
            sheet.add(Entry(OFFICE, self._now(), each, What.OBSERVED, str(new.number)))


def voices_of(insight: Insight, observations: Iterable[Observation]) -> Iterator[Actor]:
    """Wem es unabhängig von seinem Verfasser auch auffiel."""
    for each in observations:
        if each.insight == insight.number:
            yield from (
                who
                for who in (each.by, *(voice.by for voice in each.voices))
                if who.id != insight.by.id
            )


def _is_valid(sheet: Sheet, number: int) -> bool:
    insight = sheet.contents().insights.get(number)
    return insight is not None and insight.is_valid


def _noticed(fresh: Fresh, observation: Observation, insight: Insight | None = None) -> Noticed:
    each = observation
    roles = insight.roles if insight else each.roles
    return Noticed(fresh, each.way, each.number, roles, each.insight)


def _find(sheet: Sheet, number: int) -> Observation:
    found = next((each for each in sheet.observations() if each.number == number), None)
    if found is None:
        raise RefusedError(Reason.NO_OBSERVATION, number=number)
    return found
