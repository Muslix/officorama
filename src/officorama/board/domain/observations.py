"""Was jemandem auffiel und andere wissen sollten (docs/adr/0057-beitraege.md). Ohne Uhr und
Datenbank.

Die deutschen Werte der Aufzählungen stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5).
"""

import re
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from officorama.board.domain.actors import Actor, Meant, same_role
from officorama.board.domain.insight import Insight, Kind
from officorama.board.domain.knowledge import is_everyone, together, words_of
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.wording import LONGEST_NAME, block, few, line, note
from officorama.shared.language import sentence

LONGEST = 300
AT_ONCE = 3
"""So viele nimmt das Board auf einmal. Was wirklich auffiel, passt hinein."""
MOST_ROLES = 10
STILL_NEWS = timedelta(days=1)
"""So lange ist „betrifft jemanden jetzt“ dieselbe Sache. Danach ist es wohl wieder passiert."""
ALIKE = 0.6
"""Dieser Teil der Wörter des kürzeren Textes muss auch im anderen stehen."""
ENOUGH = 3
"""So viele Wörter müssen es mindestens sein: Zwei gemeinsame sind schnell Zufall."""
_STEM = 5
_NUMBER = re.compile(r"\d+")
_NOT = re.compile(r"nicht|nichts|nie|niemals|kein\w*|ohne|not|never|no|without")


class Way(StrEnum):
    """Was für ein Beitrag es ist. Daraus folgt, wohin er geht."""

    NOW = "jetzt"
    """Betrifft jemanden jetzt: sofort in den Briefkasten."""
    TECHNIQUE = "technik"
    PITFALL = "stolperfalle"
    """Beide kommen als Vorschlag ins Wissen."""
    WORKFLOW = "ablauf"
    """So arbeiten wir: wartet auf das nächste Meeting."""

    @property
    def kind(self) -> Kind | None:
        """Als was er im Wissen steht."""
        return {Way.TECHNIQUE: Kind.TECHNIQUE, Way.PITFALL: Kind.PITFALL}.get(self)


class Outcome(StrEnum):
    """Was aus einem Beitrag wurde. Jeder hat immer genau eines davon."""

    WAITING = "wartet"
    """Noch ist niemand da, den er betrifft."""
    KEPT = "vorgemerkt"
    """Für das nächste Meeting."""
    DECIDED = "beschlossen"
    """Daraus wurde in einem Meeting eine Änderung, und der Nutzer sagte ja."""
    SHARED = "verteilt"
    CLOSED = "geschlossen"


_SETTLED = (Outcome.CLOSED, Outcome.DECIDED)
"""Meldet es danach wieder jemand, ist es ein neuer Beitrag."""


@dataclass(frozen=True, slots=True)
class Voice:
    """Wem dasselbe auch auffiel, in seinen Worten."""

    by: Actor
    at: datetime
    text: str
    proof: str = ""


@dataclass(frozen=True, slots=True)
class Reached:
    role: str
    """Wofür er ihn bekam, so wie es in `roles` steht; leer, wenn er für alle ist."""
    who: Actor
    at: datetime


@dataclass(frozen=True, slots=True)
class Closing:
    who: Actor
    at: datetime
    reason: str
    """Leer nur, wenn der Nutzer den Hinweis zurückzog: Dann ist das der Grund."""


@dataclass(frozen=True, slots=True)
class Observation:
    number: int
    """Zählt für sich, nicht mit Karten, Fragen und Wissen: Auf einen Beitrag wartet niemand."""
    way: Way
    text: str
    by: Actor
    at: datetime
    proof: str = ""
    roles: tuple[str, ...] = ()
    """Für wen er ist. Leer: für alle."""
    voices: tuple[Voice, ...] = ()
    reached: tuple[Reached, ...] = ()
    insight: int | None = None
    """Unter dieser Nummer steht er im Wissen."""
    closed: Closing | None = None
    reform: int | None = None
    """Diese Änderung wurde daraus."""

    @property
    def outcome(self) -> Outcome:
        if self.closed:
            return Outcome.CLOSED
        if self.reform is not None:
            return Outcome.DECIDED
        if self.way is Way.WORKFLOW:
            return Outcome.KEPT
        if self.way is Way.NOW and self._missing():
            return Outcome.WAITING
        return Outcome.SHARED

    @property
    def is_open(self) -> bool:
        return self.outcome in (Outcome.WAITING, Outcome.KEPT)

    def _missing(self) -> set[str]:
        """Rollen, von denen ihn noch niemand bekam."""
        return set(self.roles or ("",)) - {each.role for each in self.reached}

    def role_of(self, actor: Actor) -> str | None:
        """Für welche Rolle er zu `actor` soll; `None`, wenn er ihn nicht (mehr) braucht. Wer es
        selbst gemeldet hat, weiß es schon."""
        known = {self.by.id, *(each.by.id for each in self.voices)}
        if self.outcome is not Outcome.WAITING or actor.id in known:
            return None
        return next(
            (role for role in sorted(self._missing()) if not role or Meant(role).means(actor)), None
        )


@dataclass(frozen=True, slots=True)
class ObservationDraft:
    way: Way
    text: str
    proof: str = ""
    roles: tuple[str, ...] = ()


def tidy_drafts(drafts: Collection[ObservationDraft], actor: Actor) -> list[ObservationDraft]:
    """Alle oder keiner. Ohne Beleg glaubt ihn später niemand, nur der Nutzer braucht keinen."""
    if not drafts:
        raise RefusedError(Reason.MISSING, field=sentence("cards.field_text"))
    if len(drafts) > AT_ONCE:
        field = sentence("cards.field_observations")
        raise RefusedError(Reason.TOO_MANY, field=field, limit=AT_ONCE)
    return [_tidy(draft, actor) for draft in drafts]


def _tidy(draft: ObservationDraft, actor: Actor) -> ObservationDraft:
    field = sentence("cards.field_role")
    named = (line(role, field, LONGEST_NAME) for role in draft.roles if role.strip())
    roles = few(named, sentence("cards.field_roles"), MOST_ROLES)
    # Auf der Seite heißt „keine Rolle angekreuzt“ ausdrücklich „für alle“.
    if draft.way is Way.NOW and not roles and not actor.is_user:
        raise RefusedError(Reason.MISSING, field=field)
    proof = sentence("cards.field_proof")
    return ObservationDraft(
        draft.way,
        note(draft.text, sentence("cards.field_text"), LONGEST),
        (block if actor.is_user else note)(draft.proof, proof, LONGEST),
        () if is_everyone(roles) else roles,
    )


def next_number(known: Iterable[Observation]) -> int:
    return max((each.number for each in known), default=0) + 1


def twin_of(
    draft: ObservationDraft, known: Iterable[Observation], actor: Actor, at: datetime
) -> Observation | None:
    """Der Beitrag, der dasselbe sagt, der neueste zuerst. Geschlossenes zählt nicht: Meldet es
    wieder jemand, ist es wieder offen.

    Ähnlich genügt nur, wo der Text als Stimme erhalten bleibt und niemand auf ihn wartet: also
    nicht bei derselben Rolle und nicht bei „jetzt“. Sonst ginge ein Irrtum still verloren."""
    found = [
        each
        for each in sorted(known, key=lambda each: each.number, reverse=True)
        if each.outcome not in _SETTLED and _same_way(each, draft, at)
    ]
    for each in found:
        if any(words_of(draft.text) == words_of(text) for text in _texts(each)):
            return each
    if draft.way is Way.NOW:
        return None
    for each in found:
        if not has_said(each, actor) and any(alike(draft.text, text) for text in _texts(each)):
            return each
    return None


def _texts(observation: Observation) -> tuple[str, ...]:
    return observation.text, *(each.text for each in observation.voices)


def _same_way(each: Observation, draft: ObservationDraft, at: datetime) -> bool:
    if each.way is not draft.way:
        return False
    if draft.way is not Way.NOW:
        return True
    for_same = {role.casefold() for role in each.roles} == {role.casefold() for role in draft.roles}
    return for_same and at - each.at < STILL_NEWS


def known_insight(
    draft: ObservationDraft, insights: Iterable[Insight], actor: Actor
) -> Insight | None:
    """Steht es schon im Wissen? Entscheidungen des Nutzers bekommen keine Stimmen. Wie bei
    `twin_of` genügt „ähnlich“ nicht, wenn es von derselben Rolle stammt."""
    found = [
        each
        for each in sorted(insights, key=lambda each: each.number, reverse=True)
        if each.is_valid and each.kind is draft.way.kind
    ]
    for each in found:
        if words_of(draft.text) in map(words_of, _wordings(each)):
            return each
    for each in found:
        if not is_from(each, actor) and any(alike(draft.text, text) for text in _wordings(each)):
            return each
    return None


def _wordings(insight: Insight) -> tuple[str, ...]:
    return insight.title, insight.text, f"{insight.title} {insight.text}"


def is_from(insight: Insight, actor: Actor) -> bool:
    return insight.by.id == actor.id or same_role(insight.by, actor)


def has_said(observation: Observation, actor: Actor) -> bool:
    """Unabhängig ist nur, was eine andere Rolle meldet."""
    return any(actor.id == each.id or same_role(actor, each) for each in _speakers(observation))


def with_voice(
    observation: Observation, draft: ObservationDraft, actor: Actor, at: datetime
) -> Observation:
    voice = Voice(actor, at, draft.text, draft.proof)
    return replace(for_more(observation, draft), voices=(*observation.voices, voice))


def for_more(observation: Observation, draft: ObservationDraft) -> Observation:
    """Dasselbe noch einmal, aber auch für andere Rollen."""
    return replace(observation, roles=together(observation.roles, draft.roles))


def closed(
    observation: Observation,
    actor: Actor,
    at: datetime,
    reason: str,
    *,
    in_meeting: bool = False,
) -> Observation:
    """Nie ohne Grund: Wer es gemeldet hat, soll sehen, warum. Im Meeting darf es auch, wer es
    leitet."""
    if not (actor.leads or in_meeting):
        raise RefusedError(Reason.ONLY_LEAD)
    text = note(reason, sentence("cards.field_reason"), LONGEST)
    if observation.outcome in _SETTLED:
        raise RefusedError(Reason.OBSERVATION_CLOSED, number=observation.number)
    return replace(observation, closed=Closing(actor, at, text))


def about_workflow(
    observations: Iterable[Observation], still_open_at: datetime | None = None
) -> tuple[Voice, ...]:
    """Was zu „So arbeiten wir“ gemeldet ist, jede Stimme für sich, die älteste zuerst. Was
    geschlossen ist, gehört nicht mehr dazu, außer es war zu `still_open_at` noch offen. Woraus eine
    Änderung wurde, ebenso wenig."""
    said = [
        voice
        for each in observations
        if each.way is Way.WORKFLOW and each.reform is None
        if each.closed is None or (still_open_at and each.closed.at >= still_open_at)
        for voice in (Voice(each.by, each.at, each.text, each.proof), *each.voices)
    ]
    return tuple(sorted(said, key=lambda voice: voice.at))


def without(observation: Observation, person: str) -> Observation:
    """`person` hat ihn doch nicht bekommen."""
    left = tuple(each for each in observation.reached if each.who.id != person)
    return replace(observation, reached=left)


def withdrawn(observation: Observation, person: str, user: Actor, at: datetime) -> Observation:
    """Der Nutzer zog den Hinweis zurück, bevor `person` ihn las. Dann soll ihn auch sonst niemand
    mehr bekommen, sonst ginge er an den Nächsten mit dieser Rolle."""
    new = without(observation, person)
    return new if new.closed else replace(new, closed=Closing(user, at, ""))


def for_renamed(observation: Observation, role: str, name: str) -> Observation:
    """Heißt eine Rolle jetzt anders, gilt es für sie weiter, und wer es hat, hat es."""

    def renamed(each: str) -> str:
        return name if each.casefold() == role.casefold() else each

    return replace(
        observation,
        roles=tuple(map(renamed, observation.roles)),
        reached=tuple(replace(each, role=renamed(each.role)) for each in observation.reached),
    )


def alike(one: str, other: str) -> bool:
    """Ob zwei Texte wohl dasselbe sagen: Sie haben die meisten Wörter gemeinsam, „Blender“ und
    „Blendern“ sind eines."""
    if words_of(one) == words_of(other):
        return True
    # „Testrechner 1“ und „Testrechner 2“ sind zwei Sachen.
    if _denies(one) != _denies(other) or _numbers(one) != _numbers(other):
        return False
    ours, theirs = _telling(one), _telling(other)
    common = len(ours & theirs)
    return common >= ENOUGH and common >= ALIKE * min(len(ours), len(theirs))


def _telling(text: str) -> set[str]:
    """Kurze Wörter wie „der“ und „von“ stehen überall. Vom Rest zählt der Anfang."""
    return {word[:_STEM] for word in words_of(text) if len(word) > 3}


def _numbers(text: str) -> set[str]:
    return set(_NUMBER.findall(text))


def _denies(text: str) -> bool:
    return any(_NOT.fullmatch(word) for word in words_of(text))


def _speakers(observation: Observation) -> Iterator[Actor]:
    yield observation.by
    yield from (each.by for each in observation.voices)
