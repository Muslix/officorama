"""Das Meeting: Einer wertet aus, was alle gemeldet haben, und schlägt höchstens eine Änderung vor
(docs/adr/0077-meeting-mit-moderator.md). Ohne Uhr und Datenbank.

Die deutschen Werte der Aufzählungen stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5).
"""

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from officorama.board.domain.actors import Actor
from officorama.board.domain.handing_over import Handed
from officorama.board.domain.knowledge import is_everyone
from officorama.board.domain.measuring import MeasuredCard
from officorama.board.domain.observations import (
    MOST_ROLES,
    Observation,
    Outcome,
    Way,
    about_workflow,
)
from officorama.board.domain.reforms import (
    Judged,
    Reform,
    ReformDraft,
    Verdict,
    judged,
    proposed,
)
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.rule import PROVEN, Decided, Decision, Rule, Standing
from officorama.board.domain.wording import LONGEST_NAME, as_sentence, block, few, line
from officorama.shared.language import sentence

LONGEST_RULE = 200
"""Ein Satz: Er steht im Einstieg jeder Sitzung, für die er gilt."""
LONGEST_SPEECH = 600


class Stage(StrEnum):
    RUNNING = "laeuft"
    HELD = "gehalten"
    BROKEN = "abgebrochen"
    """Der Moderator wurde nicht fertig. Dann ist nichts geschehen."""


@dataclass(frozen=True, slots=True)
class Said:
    role: str
    text: str | None
    """`None` heißt „nichts Neues“."""


@dataclass(frozen=True, slots=True)
class Look:
    """Was das Meeting zu einer laufenden Änderung feststellte."""

    number: int
    change: str
    verdict: Verdict


@dataclass(frozen=True, slots=True)
class Meeting:
    number: int
    begun: datetime
    stage: Stage = Stage.RUNNING
    ended: datetime | None = None
    moderator: Actor | None = None
    """Wer es hielt; `None`, solange es läuft, und immer, wenn es aus einer Datei von früher kommt
    (`former.py`)."""
    looks: tuple[Look, ...] = ()
    verdict: str = ""
    """Was der Moderator dazu sagte."""
    summary: str = ""
    conflicts: str = ""
    """Wo sich Beiträge widersprechen."""
    said: tuple[Said, ...] = ()
    """Was die Rollen gemeldet hatten, so wie es da stand."""
    reform: int | None = None
    """Diese Änderung schlug es vor; `None`: keine."""
    rhythm: str = ""
    """Wie oft das Büro damals tagte; leer: Das weiß niemand mehr."""
    measured: bool = False
    """Ob das Büro schon nachsah, was es kostete."""
    spent: int | None = None
    """Gewichtete Tokens dessen, der es leitete; nach dem Messen `None`: nicht messbar."""
    declined: bool = False
    """Der Nutzer wollte nach diesem nicht seltener tagen."""


@dataclass(frozen=True, slots=True)
class Conclusion:
    """Was der Moderator am Ende einträgt."""

    summary: str
    conflicts: str = ""
    verdict: str = ""
    change: ReformDraft | None = None
    roles: tuple[str, ...] = ()
    sources: tuple[int, ...] = ()
    """Aus diesen Beiträgen entstand die Änderung."""


def running(meetings: Iterable[Meeting]) -> Meeting | None:
    return next((each for each in meetings if each.stage is Stage.RUNNING), None)


def last_held(meetings: Iterable[Meeting]) -> Meeting | None:
    """Nach der Zeit: Eines aus einer Sicherung kann eine höhere Nummer haben als ein späteres."""
    held = (each for each in meetings if each.stage is Stage.HELD)
    return max(held, key=lambda each: each.begun, default=None)


def called(known: Collection[Meeting], after: int, now: datetime, rhythm: str = "") -> Meeting:
    """Ein neues. `after` ist die letzte Runde aus der Zeit von `RUECKBLICK.md`."""
    if open_one := running(known):
        raise RefusedError(Reason.MEETING_RUNS, number=open_one.number)
    return Meeting(max((after, *(each.number for each in known))) + 1, now, rhythm=rhythm)


def broken_off(meeting: Meeting, now: datetime) -> Meeting:
    return replace(meeting, stage=Stage.BROKEN, ended=now)


def under_trial(reforms: Iterable[Reform]) -> tuple[Reform, ...]:
    """Diese Änderungen muss das Meeting ansehen: Sie gelten, aber stehen noch nicht fest."""
    return tuple(each for each in reforms if each.rule and each.rule.standing is Standing.VALID)


def concluded(
    meeting: Meeting,
    wanted: Conclusion,
    looks: Sequence[Judged],
    said: Sequence[Said],
    proposal: Reform | None,
    actor: Actor,
    now: datetime,
) -> Meeting:
    verdict = block(wanted.verdict, sentence("meeting.field_verdict"), LONGEST_SPEECH)
    if looks and not verdict:
        # Ohne sein Wort dazu wüsste niemand, warum sie bleibt oder geht.
        raise RefusedError(Reason.MISSING, field=sentence("meeting.field_verdict"))
    return replace(
        meeting,
        stage=Stage.HELD,
        ended=now,
        moderator=actor,
        looks=tuple(Look(each.reform.number, each.reform.change, each.verdict) for each in looks),
        verdict=verdict,
        summary=line(wanted.summary, sentence("meeting.field_summary"), LONGEST_SPEECH),
        conflicts=block(wanted.conflicts, sentence("meeting.field_conflicts"), LONGEST_SPEECH),
        said=tuple(said),
        reform=proposal.number if proposal else None,
    )


def after_look(found: Judged, actor: Actor, now: datetime) -> Reform:
    """Half sie nicht, kommt sie weg. Was noch nicht zu messen ist, läuft weiter."""
    reform, rule = found.reform, _rule_of(found.reform)
    if found.verdict is Verdict.NOT_HELPED:
        return dropped(reform, Decided(actor, now))
    cases = found.after.counted.count
    if found.verdict is Verdict.UNMEASURABLE or cases < rule.cases + reform.enough:
        return reform
    helped = rule.helped + 1
    standing = Standing.FIRM if helped >= PROVEN else rule.standing
    return replace(reform, rule=replace(rule, helped=helped, cases=cases, standing=standing))


def dropped(reform: Reform, decided: Decided) -> Reform:
    rule = _rule_of(reform)
    owed = tuple(each.who for each in rule.reached)
    return replace(
        reform, rule=replace(rule, standing=Standing.DROPPED, decided=decided, owed=owed)
    )


def rule_proposed(
    wanted: Conclusion,
    meeting: Meeting,
    before: Meeting | None,
    known: Sequence[Reform],
    observations: Collection[Observation],
    cards: Sequence[MeasuredCard],
    actor: Actor,
    now: datetime,
) -> Reform | None:
    """Höchstens eine je Runde. Was jemand nebenbei eintrug, zählt mit."""
    if wanted.change is None:
        return None
    waiting = next((e for e in known if e.rule and e.rule.standing is Standing.PROPOSED), None)
    if waiting:
        raise RefusedError(Reason.CHANGE_WAITS, number=waiting.number)
    if beside := _beside(known, before.ended if before else meeting.begun):
        raise RefusedError(Reason.ONE_CHANGE, number=beside.number)
    line(wanted.change.change, sentence("measure.field_change"), LONGEST_RULE)
    reform = proposed(replace(wanted.change, since=None), known, cards, actor, now)
    open_ones = {each.number for each in observations if is_open(each)}
    for number in wanted.sources:
        if number not in open_ones:
            raise RefusedError(Reason.NO_OBSERVATION, number=number)
    rule = Rule(meeting.number, roles=tidy_roles(wanted.roles), sources=wanted.sources)
    return replace(reform, rule=rule)


def _beside(known: Iterable[Reform], since: datetime | None) -> Reform | None:
    for each in known:
        by_session = not (each.by.is_user or each.filed or each.rule)
        if by_session and since and each.since and each.since >= since:
            return each
    return None


def is_open(observation: Observation) -> bool:
    return observation.way is Way.WORKFLOW and observation.outcome is Outcome.KEPT


def tidy_roles(roles: Iterable[str]) -> tuple[str, ...]:
    field = sentence("cards.field_role")
    named = (line(role, field, LONGEST_NAME) for role in roles if role.strip())
    found = few(named, sentence("cards.field_roles"), MOST_ROLES)
    return () if is_everyone(found) else found


def contributions(
    observations: Iterable[Observation], handed: Iterable[Handed], since: datetime | None
) -> tuple[Said, ...]:
    """Je Rolle, was seit dem letzten Meeting dazukam und noch offen ist. Wer in dieser Zeit nur
    übergab, war da und hat nichts Neues."""
    said: dict[str, list[str]] = {}
    for each in handed:
        if each.by.role and (since is None or each.at >= since):
            said.setdefault(each.by.role, [])
    for voice in about_workflow(filter(is_open, observations)):
        if not voice.by.is_user and (since is None or voice.at >= since):
            said.setdefault(voice.by.role or voice.by.name, []).append(as_sentence(voice.text))
    return tuple(Said(role, " ".join(texts) or None) for role, texts in said.items())


def decided_on(
    reform: Reform,
    decision: Decision,
    actor: Actor,
    now: datetime,
    *,
    change: str = "",
    roles: Sequence[str] | None = None,
    reason: str = "",
    entrusted: bool = False,
) -> Reform:
    """`change` und `roles`: So will er sie haben. Leer bleibt sie, wie sie vorgeschlagen ist.
    `entrusted`: Der Nutzer überlässt es der Leitung."""
    if reform.rule is None:
        raise RefusedError(Reason.NO_CHANGE, number=reform.number)
    if not actor.is_user:
        _may_decide(reform, decision, actor, reason, entrusted=entrusted)
    rule, waits = reform.rule, reform.rule.standing is Standing.PROPOSED
    if waits is (decision is Decision.DROP) or not (waits or rule.is_valid):
        raise RefusedError(Reason.CHANGE_DECIDED, number=reform.number)
    reason = block(reason, sentence("cards.field_reason"), LONGEST_SPEECH)
    decided = Decided(actor, now, reason)
    if decision is Decision.DROP:
        return dropped(reform, decided)
    if decision is Decision.DECLINE:
        return replace(reform, rule=replace(rule, standing=Standing.DECLINED, decided=decided))
    if change.strip():
        change = line(change, sentence("measure.field_change"), LONGEST_RULE)
    new = replace(
        rule,
        standing=Standing.VALID,
        decided=decided,
        roles=rule.roles if roles is None else tidy_roles(roles),
    )
    return replace(reform, change=change.strip() or reform.change, since=now, rule=new)


def _may_decide(
    reform: Reform, decision: Decision, actor: Actor, reason: str, *, entrusted: bool
) -> None:
    """Auch die Leitung sagt nur zu einem Vorschlag ja oder nein. Beenden kann allein der Nutzer."""
    if not (entrusted and actor.leads) or decision is Decision.DROP:
        raise RefusedError(Reason.CHANGE_FOR_USER)
    if reform.by.leads or reform.by.id == actor.id:
        raise RefusedError(Reason.OWN_CHANGE, number=reform.number)
    if decision is Decision.DECLINE and not reason.strip():
        raise RefusedError(Reason.MISSING, field=sentence("cards.field_reason"))


def awaits_lead(reform: Reform, *, entrusted: bool) -> bool:
    """Ob die Leitung darüber entscheiden soll. Leitete sie das Meeting selbst, bleibt es beim
    Nutzer."""
    waits = reform.rule is not None and reform.rule.standing is Standing.PROPOSED
    return waits and entrusted and not reform.by.leads


def reached_by(reform: Reform, crew: Iterable[Actor], now: datetime) -> Reform:
    """Gemessen wird ab dem Ersten, der sie kennt: Davor kann sie nichts bewirkt haben. Gilt sie
    schon nicht mehr, wenn er sie liest, muss er das noch hören."""
    rule = _rule_of(reform)
    if rule.standing is Standing.DROPPED:
        late = tuple(each for each in crew if each.id not in {one.id for one in rule.owed})
        return replace(reform, rule=replace(rule, owed=(*rule.owed, *late))) if late else reform
    new = tuple(rule.reaches(actor, now) for actor in crew if rule.lacks(actor))
    if not new:
        return reform
    since = reform.since if rule.measured else now
    known = replace(rule, reached=(*rule.reached, *new), measured=True)
    return replace(reform, since=since, rule=known)


def forgotten_by(reform: Reform, person: str) -> Reform:
    """Sein Kontext ist leer, und im neuen Einstieg fehlt sie. Dann kennt er sie nicht mehr."""
    rule = _rule_of(reform)
    left = tuple(each for each in rule.reached if each.who.id != person)
    return replace(reform, rule=replace(rule, reached=left)) if left != rule.reached else reform


def spared_from(reform: Reform, person: str) -> Reform:
    """Der Nutzer zog den Hinweis an `person` zurück."""
    rule = _rule_of(reform)
    if person in rule.spared:
        return reform
    return replace(reform, rule=replace(rule, spared=(*rule.spared, person)))


def told_off(reform: Reform, person: str) -> Reform:
    """`person` weiß jetzt, dass sie nicht mehr gilt."""
    rule = _rule_of(reform)
    left = tuple(each for each in rule.owed if each.id != person)
    return replace(reform, rule=replace(rule, owed=left)) if left != rule.owed else reform


def looked_at(reforms: Sequence[Reform], cards: Sequence[MeasuredCard]) -> tuple[Judged, ...]:
    return tuple(judged(each, cards, reforms) for each in under_trial(reforms))


def renamed_reform(reform: Reform, names: Mapping[str, str]) -> Reform:
    """Heißt eine Rolle jetzt anders, gilt die Regel für sie weiter."""
    if reform.rule is None:
        return reform
    rule, now = reform.rule, _by_name(names)
    reached = tuple(replace(each, role=now(each.role)) for each in rule.reached)
    return replace(reform, rule=replace(rule, roles=tuple(map(now, rule.roles)), reached=reached))


def renamed_meeting(meeting: Meeting, names: Mapping[str, str]) -> Meeting:
    """Sonst fände niemand mehr, wer im Raum was sagt."""
    now = _by_name(names)
    said = tuple(replace(each, role=now(each.role)) for each in meeting.said)
    return replace(meeting, said=said)


def _by_name(names: Mapping[str, str]) -> Callable[[str], str]:
    folded = {old.casefold(): name for old, name in names.items()}
    return lambda role: folded.get(role.casefold(), role)


def _rule_of(reform: Reform) -> Rule:
    if reform.rule is None:
        raise RefusedError(Reason.NO_CHANGE, number=reform.number)
    return reform.rule
