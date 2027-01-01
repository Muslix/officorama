"""Was dem Nutzer Zeit kostet, wenn er es nicht merkt (docs/spec.md, Abschnitt 11).

Jede Warnung ist ein Satz mit ihrem Grund. Ihre Kennung nennt die Ursache: Sie bleibt über jede
Messung gleich, und erst eine neue Ursache ist eine neue Warnung (docs/adr/0023-warnungen.md).
"""

import hashlib
import re
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from functools import reduce

from officorama.board.domain.backups import LATE
from officorama.board.domain.wording import LONGEST_HANDOVER
from officorama.buero.domain.beginnings import Grown
from officorama.buero.domain.bringing import Outlived
from officorama.buero.domain.connection import Contacts, broken_in
from officorama.buero.domain.overlaps import Clash, Party, listed
from officorama.buero.domain.readings import (
    Addressee,
    Alert,
    Condition,
    Limit,
    Limits,
    Load,
    Person,
    Safety,
)
from officorama.buero.domain.signals import Broken
from officorama.buero.domain.taking_along import LeftInFile, OldFiles
from officorama.diagnose.domain.trouble import Crash
from officorama.last.domain.programs import CLAUDE
from officorama.shared.language import Sentence, sentence
from officorama.sitzungen.domain.tools import readable, shorten

MANY = 4
"""So viele Sitzungen dürfen zugleich arbeiten."""
SILENT = timedelta(minutes=30)
"""So lange darf in einem Zug nichts geschehen."""
STEP = timedelta(seconds=10)
"""Mehr zählt zwischen zwei Blicken nicht. Sonst wäre jede Nacht im Ruhezustand eine Stille."""
_COMPUTES_CPU, _COMPUTES_GPU = 0.5, 1.0
"""Ab so viel Prozent des Rechners arbeitet ein Programm. Weniger braucht auch eines, das wartet."""
APART = 3
"""So viele Paare eines Büros stehen einzeln da, mehr werden ein Eintrag."""
_TOLD = 10
"""So viele Paare nennt die Nachricht an die Leitung. Mehr wären zu lang zum Verschicken."""
_GROWN = 5
"""So viele zu große Dateien nennt eine Warnung beim Namen."""
_FULL = 100.0
_LONGEST_QUOTE = 120

UNSAVED = "sicherung"
"""So beginnt die Kennung. Daran erkennt die Seite, welche Ansicht dazu gehört."""
CRASHED = "absturz"
"""Auch daran."""
CROWDED = "viele"

LEFT = "uebergabe"
"""Auch daran."""
OLD_FILES = "alte_uebergaben"
OLD_RULES = "alte_regeln"
BROKEN = "hauptbranch"
"""Auch daran."""

_WEEKDAYS = (
    sentence("weekday.monday"),
    sentence("weekday.tuesday"),
    sentence("weekday.wednesday"),
    sentence("weekday.thursday"),
    sentence("weekday.friday"),
    sentence("weekday.saturday"),
    sentence("weekday.sunday"),
)
_SOME_LIMIT = re.compile(r"usage limit reached|hit your limit", re.IGNORECASE)
"""Wortlaut aus https://code.claude.com/docs/en/errors. Andere gelten etwa nur für Opus oder für das
Guthaben, und „limiting requests (not your usage limit)“ ist gar kein Limit des Kontos."""
_SESSION_LIMIT = re.compile(r"your session limit|5-hour limit", re.IGNORECASE)
_WEEKLY_LIMIT = re.compile(r"your weekly limit", re.IGNORECASE)
_FIVE_HOURS, _WEEK = timedelta(hours=5), timedelta(days=7)
_CAUSES = {
    "rate_limit": sentence("alert.why_no_requests"),
    "authentication_failed": sentence("alert.why_signed_out"),
    "oauth_org_not_allowed": sentence("alert.why_signed_out"),
    "account_on_hold": sentence("alert.why_account_on_hold"),
    "billing_error": sentence("alert.why_billing"),
    "invalid_request": sentence("alert.why_bad_request"),
    "model_not_found": sentence("alert.why_no_model"),
    "server_error": sentence("alert.why_server"),
    "max_output_tokens": sentence("alert.why_too_long"),
    "cloud_credential_error": sentence("alert.why_cloud"),
}


def spinning(person: Person) -> Alert | None:
    """Dreht sich im Kreis."""
    loop = person.signals.loop if person.signals else None
    if loop is None or person.condition is not Condition.WORKING:
        return None
    tool = readable(loop.tool)
    error, failed = _quotable(loop.error), loop.failed
    if loop.of is None:
        text = (
            sentence("alert.loop_with", tool=tool, failed=failed, error=error)
            if error
            else sentence("alert.loop", tool=tool, failed=failed)
        )
    else:
        text = (
            sentence("alert.loop_of_with", tool=tool, failed=failed, all=loop.of, error=error)
            if error
            else sentence("alert.loop_of", tool=tool, failed=failed, all=loop.of)
        )
    return _about(person, "kreis", loop.since, text, sentence("alert.loop_to_session"))


@dataclass(frozen=True, slots=True)
class Silence:
    """Stille mitten in einem Zug. Es zählt nur, was wir selbst beobachtet haben."""

    heard: datetime
    looked: datetime
    lasted: timedelta = timedelta()


def silence(
    before: Silence | None, person: Person, load: Load | None, queue: bool
) -> Silence | None:
    """`load` ist `None`, wenn wir es nicht wissen. `queue`: Im Büro steht jemand für Godot an."""
    signals = person.signals
    if (
        signals is None
        or not signals.in_turn
        or person.condition is not Condition.WORKING
        or person.pause
        or (load and _computes(load))
    ):
        return None
    if before is None or before.heard != signals.heard.at:
        return Silence(signals.heard.at, signals.looked)
    passed = timedelta() if load is None or queue else signals.looked - before.looked
    return Silence(before.heard, signals.looked, before.lasted + min(passed, STEP))


def _computes(load: Load) -> bool:
    """Claude selbst braucht immer etwas, auch wenn es nur wartet."""
    return any(
        program.cpu >= _COMPUTES_CPU or program.gpu >= _COMPUTES_GPU
        for program in load.programs
        if program.name != CLAUDE
    )


def hanging(person: Person, silent: Silence | None) -> Alert | None:
    if silent is None or silent.lasted < SILENT or person.signals is None:
        return None
    since = (person.signals.heard.last or silent.heard).astimezone(silent.looked.tzinfo)
    return _about(
        person,
        "haengt",
        since,
        sentence("alert.hanging", time=f"{since:%H:%M}"),
        sentence("alert.hanging_to_session"),
    )


def torn(person: Person, limits: Limits | None, now: datetime) -> Alert | None:
    """Abgerissen: Die Sitzung steht, bis jemand sie anstößt."""
    broken = person.signals.broken if person.signals else None
    if broken is None or person.condition is not Condition.FREE:
        return None
    return _about(
        person,
        "abgerissen",
        broken.at.astimezone(now.tzinfo),
        _cause(broken, limits, now),
        sentence("alert.torn_to_session"),
    )


def _cause(broken: Broken, limits: Limits | None, now: datetime) -> Sentence:
    if limits and (blocked := _blocked_until(broken, limits)):
        return sentence("alert.torn_by_limit", when=_when(blocked, now))
    said = _quotable(broken.reason)
    if cause := _CAUSES.get(broken.code):
        if said:
            return sentence("alert.torn_because_with", cause=cause, said=said)
        return sentence("alert.torn_because", cause=cause)
    return sentence("alert.torn_with", said=said) if said else sentence("alert.torn")


def _blocked_until(broken: Broken, limits: Limits) -> datetime | None:
    """`None`, wenn wir es nicht sicher wissen: Eine falsche Zeit kostet mehr als keine, und die
    Meldung nennt sie meist selbst.
    """
    session = _SESSION_LIMIT.search(broken.reason)
    weekly = _WEEKLY_LIMIT.search(broken.reason)
    some = _SOME_LIMIT.search(broken.reason) if broken.reason else broken.code == "rate_limit"
    if not (session or weekly or some) or (weekly and limits.week is None):
        return None
    windows = ((limits.five_hours, _FIVE_HOURS, session), (limits.week, _WEEK, weekly))
    blocking = [
        limit.resets_at
        for limit, length, named in windows
        if limit and (limit.percent >= _FULL or (named and _covers(limit, length, broken.at)))
    ]
    return max(blocking, default=None)


def limit_holds(broken: Broken, limits: Limits | None, now: datetime) -> bool:
    """Ob das Limit, an dem ihr Zug abriss, noch gilt. Im Zweifel ja: Wer zu früh weitermacht, reißt
    gleich noch einmal ab. Nach einer vollen Spanne ist es auf jeden Fall vorbei."""
    weekly = _WEEKLY_LIMIT.search(broken.reason)
    some = _SOME_LIMIT.search(broken.reason) if broken.reason else broken.code == "rate_limit"
    if not (weekly or some or _SESSION_LIMIT.search(broken.reason)):
        return False
    if limits and limits.measured > broken.at:
        return used_up(limits, now)
    length, known = _FIVE_HOURS, limits.five_hours if limits else None
    if weekly:
        length, known = _WEEK, limits.week if limits else None
    over = known.resets_at if known and _covers(known, length, broken.at) else broken.at + length
    return now < over


def used_up(limits: Limits | None, now: datetime) -> bool:
    """Ob gerade ein Limit erreicht ist. Wer jetzt geweckt wird, kann nichts tun."""
    here = limits.at(now) if limits else None
    return here is not None and any(
        limit is not None and limit.percent >= _FULL for limit in (here.week, here.five_hours)
    )


def _covers(limit: Limit, length: timedelta, moment: datetime) -> bool:
    """Ob der Stand noch aus demselben Zeitraum ist. Sonst ist seitdem zurückgesetzt."""
    return moment >= limit.resets_at - length


def crowded(since: datetime) -> Alert:
    return Alert(
        id=f"{CROWDED}:{_stamp(since)}",
        office=None,
        person=None,
        text=sentence("alert.crowded"),
        since=since,
    )


def running_out(limits: Limits | None, now: datetime) -> Iterator[Alert]:
    windows = (
        ("woche", sentence("alert.week_limit"), limits.week if limits else None),
        ("fuenf_stunden", sentence("alert.hours_limit"), limits.five_hours if limits else None),
    )
    for key, name, limit in windows:
        if limit is None or limit.used_up_at is None:
            continue
        # Der Zeitpunkt schwankt von Messung zu Messung um Sekunden.
        resets_at = _to_ten_minutes(limit.resets_at)
        new = _when(resets_at, now)
        if limit.percent >= _FULL:
            text = sentence("alert.used_up", limit=name, when=new)
        else:
            end = _when(_to_ten_minutes(limit.used_up_at), now)
            text = sentence("alert.running_out", limit=name, end=end, when=new)
        yield Alert(f"limit:{key}:{_stamp(resets_at)}", None, None, text, since=now)


def unsaved(safety: Safety | None, now: datetime) -> Iterator[Alert]:
    """Klappt es ein paar Tage nicht, steht das nur neben den Quellen."""
    if safety is None or safety.problem is None:
        return
    last = safety.last
    if last is None:
        text = sentence("backup.never", problem=safety.problem)
        yield Alert(f"{UNSAVED}:nie", None, None, text, since=safety.since or now)
    elif now - last > LATE:
        days = (now - last).days
        text = sentence("backup.late", days=days, problem=safety.problem)
        yield Alert(f"{UNSAVED}:{_stamp(last)}", None, None, text, since=last + LATE)


def left_behind(found: Iterable[LeftInFile], now: datetime) -> Iterator[Alert]:
    """Die Übergabe einer Rolle steht nur in ihrer alten Datei. Hat der Nutzer es einmal
    verstanden, gilt das für die Rolle, auch wenn morgen jemand anderes sie hat."""
    for each in found:
        if each.person is None:
            continue
        yield Alert(
            id=left_id(each.office, each.role),
            office=each.office,
            person=each.person.id,
            text=sentence("move.handover", role=each.role, file=each.file),
            since=now,
            suggestion=sentence("move.handover_to_role", file=each.file, limit=LONGEST_HANDOVER),
        )


def left_id(office: str, *roles: str) -> str:
    return f"{LEFT}:{_hashed(office, *roles)}"


def nobody_here(office: str, left: Sequence[LeftInFile], now: datetime) -> Alert:
    """Diese Übergaben kann gerade niemand mitnehmen, weil niemand die Rolle hat. Andere Rollen sind
    ein neuer Hinweis: „Verstanden“ gilt nur für die, die der Nutzer gesehen hat."""
    files = ", ".join(f"{each.file} ({each.role})" for each in left)
    return Alert(
        id=left_id(office, *(each.role for each in left)),
        office=office,
        person=None,
        text=sentence("move.nobody_here", count=len(left), files=files),
        since=now,
    )


def outlived(found: Iterable[OldFiles], now: datetime) -> Iterator[Alert]:
    """Eine Sitzung soll die alten Dateien entfernen. Je Büro einmal, auch wenn danach noch eine
    dazukommt."""
    for each in found:
        files = ", ".join(each.files)
        newer = sentence("move.newer_files", files=", ".join(each.newer)) if each.newer else ""
        yield Alert(
            id=f"{OLD_FILES}:{_hashed(each.office)}",
            office=each.office,
            person=None,
            text=sentence("move.old_files", count=len(each.files), files=files),
            since=now,
            suggestion=sentence("move.old_files_to_lead", files=files, newer=newer),
            addressee=Addressee.LEAD,
        )


def outlived_rule_files(found: Iterable[Outlived], now: datetime) -> Iterator[Alert]:
    """Ebenso die Dateien, deren Arbeitsregeln am Board stehen. Aus `AUFGABEN.md` gehen nur
    die Regeln, die der Nutzer sah: Für die Aufgaben darin gibt es ein eigenes Angebot."""
    for each in found:
        files = ", ".join(each.files)
        if each.files and each.sheet:
            task = sentence("bring.remove_both", files=files, sheet=each.sheet)
        elif each.files:
            task = sentence("bring.remove_files", files=files)
        else:
            task = sentence("bring.remove_part", sheet=each.sheet)
        missed = each.sheet and each.missed
        kept = sentence("bring.keep_missed", sheet=each.sheet) if missed else ""
        everything = [*each.files, *filter(None, [each.sheet])]
        yield Alert(
            id=f"{OLD_RULES}:{_hashed(each.office)}",
            office=each.office,
            person=None,
            text=sentence("bring.outlived", count=len(everything), files=", ".join(everything)),
            since=now,
            suggestion=sentence("bring.to_lead", task=task, kept=kept),
            addressee=Addressee.LEAD,
        )


def broken_main(contacts: Contacts, now: datetime) -> Iterator[Alert]:
    """Der Hauptbranch ist rot. Kommt ein weiterer roter Commit dazu, ist es dieselbe Warnung."""
    for office, branch, broken in broken_in(contacts):
        names = broken.latest.checks.failed
        failed = ", ".join(names[:_TOLD]) + (", …" if len(names) > _TOLD else "")
        since = shorten(broken.first.title, _LONGEST_QUOTE)
        yield Alert(
            id=f"{BROKEN}:{_hashed(office, broken.first.commit)}",
            office=office,
            person=None,
            text=sentence("forge.broken_named", branch=branch, failed=failed, title=since)
            if failed
            else sentence("forge.broken", branch=branch, title=since),
            since=min(broken.first.at, now),
            suggestion=sentence(
                "forge.broken_to_lead",
                branch=branch,
                commit=broken.latest.commit[:7],
                page=broken.latest.address,
            ),
            addressee=Addressee.LEAD,
        )


def crashed(crash: Crash | None, now: datetime) -> Iterator[Alert]:
    """Einmal je Absturz. Den Bericht dazu gibt es in der Ansicht „Diagnose“."""
    if crash:
        # Ohne Zeit kennen wir nur den Start. Er ist nicht der Absturz.
        said = "alert.crashed" if crash.at else "alert.crashed_unseen"
        text = sentence(said, when=_when(crash.moment, now))
        yield Alert(f"{CRASHED}:{_stamp(crash.moment)}", None, None, text, since=crash.moment)


def grown_id(office: str, *files: str) -> str:
    return f"gross:{_hashed(office, *sorted(files))}"


def too_large(office: str, files: Sequence[Grown], since: datetime) -> Alert:
    """Dateien, die Sitzungen beim Anfangen lesen, sind zu groß geworden."""
    sizes = [
        sentence("growth.file", file=file.name, size=file.kilobytes) for file in files[:_GROWN]
    ]
    told = reduce(lambda some, one: sentence("growth.and_file", files=some, file=one), sizes)
    if (more := len(files) - _GROWN) > 0:
        told = sentence("overlap.files_and_more", files=told, count=more)
    return Alert(
        id=grown_id(office, *(file.name for file in files)),
        office=office,
        person=None,
        text=sentence("growth.warning", count=len(files), files=told),
        since=since,
        suggestion=sentence("growth.to_lead", files=told),
        addressee=Addressee.LEAD,
    )


def pair_of(office: str, clash: Clash) -> str:
    """Kennung eines Paars. Ein Branch darf Zeichen im Namen haben, die in keine Adresse passen."""
    return _hashed(office, *clash.key)


def overlap_id(pair: str, since: datetime) -> str:
    return f"dateien:{pair}:{_stamp(since)}"


def colliding(office: str, clash: Clash, since: datetime) -> Alert:
    """Zwei stoßen zusammen oder ändern dieselben Dateien. `since`: seit wann es diese sind."""
    names = _names(clash)
    warning, to_lead = (
        ("overlap.conflict", "overlap.conflict_to_lead")
        if clash.certain
        else ("overlap.warning", "overlap.to_lead")
    )
    return Alert(
        id=overlap_id(pair_of(office, clash), since),
        office=office,
        person=None,
        text=sentence(warning, count=len(clash.files), **names),
        since=since,
        suggestion=sentence(to_lead, count=len(clash.files), **names),
        addressee=Addressee.LEAD,
    )


def all_colliding(office: str, found: Sequence[tuple[Clash, datetime]]) -> tuple[Alert, ...]:
    """Je Paar eine Warnung, bei mehr als dreien zusammen eine. `found` sind die Paare eines Büros,
    je mit der Zeit, seit wann es diese Dateien sind."""
    alone = tuple(colliding(office, clash, since) for clash, since in found)
    if len(found) <= APART:
        return alone
    pairs = [sentence("overlap.pair", **_names(clash)) for clash, _ in found]
    told = reduce(
        lambda above, pair: sentence("overlap.below", above=above, pair=pair), pairs[:_TOLD]
    )
    if (more := len(pairs) - _TOLD) > 0:
        told = sentence("overlap.more_pairs", above=told, count=more)
    most = _most_frequent([clash for clash, _ in found])
    text = (
        sentence("overlap.many_most", count=len(found), most=most)
        if most
        else sentence("overlap.many", count=len(found))
    )
    # Die Zeit des jüngsten Paars: Kommt eines dazu, ist es ein neuer Anlass, geht eines, nicht.
    since = max(since for _, since in found)
    return (
        Alert(
            id=overlap_id(_hashed(office), since),
            office=office,
            person=None,
            text=text,
            since=since,
            suggestion=sentence("overlap.many_to_lead", count=len(found), pairs=told),
            addressee=Addressee.LEAD,
            parts=tuple(replace(one, text=pair) for one, pair in zip(alone, pairs, strict=True)),
        ),
    )


def _names(clash: Clash) -> dict[str, str | Sentence]:
    return {"one": clash.one.name, "other": clash.other.name, "files": listed(clash.files)}


def _most_frequent(found: Sequence[Clash]) -> str | Sentence | None:
    """Wer in den meisten Paaren steht; `None`, wenn das nicht genau einer ist."""
    parties: dict[str, Party] = {
        party.key: party for clash in found for party in (clash.one, clash.other)
    }
    (first, most), (_, second) = Counter(key for clash in found for key in clash.key).most_common(2)
    return (parties[first].strand.branch or parties[first].name) if most > second else None


def _hashed(*parts: str) -> str:
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:12]


def _about(
    person: Person, kind: str, since: datetime, text: Sentence, suggestion: Sentence
) -> Alert:
    return Alert(
        id=f"{kind}:{person.id}:{_stamp(since)}",
        office=person.office,
        person=person.id,
        text=text,
        since=since,
        suggestion=suggestion,
        can_nudge=True,
    )


def _stamp(moment: datetime) -> str:
    return f"{moment.astimezone(UTC):%Y%m%dT%H%M%S}"


def _quotable(text: str) -> str:
    """Ein Punkt am Ende gehört zum Satz drumherum."""
    return shorten(text, _LONGEST_QUOTE).rstrip(".")


def _to_ten_minutes(moment: datetime) -> datetime:
    rounded = moment + timedelta(minutes=5)
    return rounded.replace(minute=rounded.minute // 10 * 10, second=0, microsecond=0)


def _when(moment: datetime, now: datetime) -> Sentence:
    there = moment.astimezone(now.tzinfo)
    time = f"{there:%H:%M}"
    if there.date() == now.date():
        return sentence("alert.at", time=time)
    return sentence("alert.on_day", day=_WEEKDAYS[there.weekday()], time=time)
