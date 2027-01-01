"""Damit kein Board verloren geht: jeden Tag eine Sicherung, und der Weg zurück."""

import contextlib
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from functools import partial
from threading import RLock

from officorama.board.application.board import replaced
from officorama.board.application.guiding import guided, history_of, taken_in
from officorama.board.application.recurring import Step as Recurs
from officorama.board.application.recurring import highest, noted, removed
from officorama.board.application.roles import RoleList
from officorama.board.domain.actors import USER
from officorama.board.domain.backups import (
    KEPT,
    Aspect,
    Backup,
    Change,
    Fate,
    Health,
    Occasion,
    Return,
    back_to,
    due,
    expired,
    missing,
)
from officorama.board.domain.card import Card, Contents, Question
from officorama.board.domain.commission import Commission, returning_commissions, robbed
from officorama.board.domain.guidelines import (
    Guideline,
    Step,
    in_force,
    renamed_guideline,
    returning,
    returning_from_meetings,
)
from officorama.board.domain.history import (
    OFFICE,
    TASK,
    UNSEEN,
    Entry,
    What,
    comes_from_file,
    last_move,
)
from officorama.board.domain.insight import Insight
from officorama.board.domain.measuring import Figures
from officorama.board.domain.meetings import Meeting, renamed_meeting, renamed_reform
from officorama.board.domain.observations import Observation
from officorama.board.domain.recurring import (
    Recurring,
    relinked_recurring,
    renamed_recurring,
    returning_recurring,
)
from officorama.board.domain.reforms import Reform
from officorama.board.domain.refusals import BoardError, Reason, RefusedError
from officorama.board.domain.regained import Findings, regained
from officorama.board.domain.roster import (
    Roster,
    called,
    changes_between,
    renamed_in,
    renamed_observation,
    renames,
    with_missing,
)
from officorama.board.domain.rule import Decided
from officorama.board.ports.store import Reader, Sheet, Store
from officorama.board.ports.vault import Vault
from officorama.shared.language import Sentence, sentence

AGAIN = timedelta(minutes=10)
"""So lange nach einem Fehlschlag versucht es das Büro noch einmal."""


@dataclass(frozen=True, slots=True)
class Standing:
    """Wie es um die Sicherungen steht."""

    last: datetime | None = None
    """Die letzte gute dort, wo der Nutzer sie haben will."""
    problem: Sentence | None = None
    """Warum die von heute fehlt."""
    since: datetime | None = None
    """Seit wann es nicht klappt, soweit dieses Programm es weiß."""


@dataclass(frozen=True, slots=True)
class Whole:
    """Was in einem Büro zurückkommt, wenn `board.db` verloren ist."""

    contents: Contents
    handovers: int
    """Übergaben ohne Karte."""


@dataclass(frozen=True, slots=True)
class Preview:
    backup: Backup
    change: int | None
    """Auf welchen Stand sich die Vorschau bezieht, dieselbe Zahl wie `Before.change`. `None`, wenn
    `board.db` verloren ist und alle Büros auf einmal zurückkommen."""
    back: Return = field(default_factory=Return)
    everything: Mapping[str, Whole] | None = None
    """Je Büro, was zurückkommt, wenn `change` `None` ist."""


class Safekeeping:
    """Aus jedem Thread. Es geschieht immer nur eines."""

    def __init__(
        self,
        store: Store,
        vault: Vault,
        now: Callable[[], datetime],
        stays: Callable[[], timedelta | None] = lambda: KEPT,
        rosters: Callable[[], Mapping[str, Roster]] = lambda: {},
    ) -> None:
        self._store = store
        self._vault = vault
        self._now = now
        self._stays = stays
        """Wie lange eine Sicherung bleibt. Weiß es gerade niemand, geht keine."""
        self._rosters = rosters
        """Je Büro die Rollen von heute, wie sie außerhalb von `board.db` stehen: Ist sie verloren,
        weiß nur diese Kopie noch, was seit der Sicherung dazukam oder jetzt anders heißt."""
        self._lock = RLock()
        self._standing = Standing()
        self._done: tuple[date, str] | None = None
        """An welchem Tag und in welchem Ordner zuletzt alles gut war."""
        self._failed: tuple[datetime, str] | None = None

    @property
    def vault(self) -> Vault:
        return self._vault

    def lost(self) -> bool:
        """Ob `board.db` fehlt und eine Sicherung da ist. Dann legt das Büro von selbst keine neue
        an: Sonst sähe der Nutzer ein leeres Board, und niemand sagte ihm, dass es eine gibt."""
        return not self._vault.begun() and bool(self._vault.kept())

    def attend(self) -> Standing:
        """Alle paar Sekunden gefragt. Sichert, wenn heute noch keine da ist."""
        with self._lock:
            now, folder = self._now().astimezone(), self._vault.folder
            if not self._vault.begun():
                lost = sentence("backup.lost", file="board.db") if self._vault.kept() else None
                return self._stands(lost, now)
            if self._done == (now.date(), folder):
                return self._standing
            if self._failed and self._failed[1] == folder and now - self._failed[0] < AGAIN:
                return self._standing
            problem = self._daily(now)
            self._failed = (now, folder) if problem else None
            self._done = None if problem else (now.date(), folder)
            return self._stands(problem, now)

    def kept(self) -> Sequence[Backup]:
        """Die neueste zuerst."""
        return self._vault.kept()

    def save(self, occasion: Occasion) -> Backup:
        """Sofort. Fehlt der gewählte Ordner, dann im eigenen: Hauptsache, es gibt eine."""
        with self._lock:
            backup = Backup.of(self._now(), occasion)
            taken = {each.name for each in self._vault.kept()}
            while backup.name in taken:  # Zwei in einer Sekunde: Keine ersetzt die andere.
                backup = replace(backup, at=backup.at + timedelta(seconds=1))
            try:
                self._vault.keep(backup)
            except BoardError:
                if not self._vault.elsewhere:
                    raise
                backup = replace(backup, aside=True)
                self._vault.keep(backup)
            return backup

    def preview(self, office: str, name: str) -> Preview:
        """Was sich ändert, wenn dieses Büro zu dieser Sicherung zurückgeht."""
        with self._lock:
            backup = self._find(name)
            saved = self._vault.open(backup)
            if self._vault.health() is not Health.SOUND:
                everything = {each: _all_of(_state(saved, each)) for each in saved.changes()}
                return Preview(backup, None, everything=everything)
            # Die Zahl zuerst: Ändert sich danach noch etwas, fällt es beim Zurückholen auf.
            with self._store.reading(office) as sheet:
                change = sheet.last_change(UNSEEN)
            now = _state(self._store, office)
            back = _back(_state(saved, office), now, self._roster(office, now), self._now())
            return Preview(backup, change, back)

    def restore(self, office: str, name: str, change: int | None) -> None:
        """`change` ist die aus der Vorschau: Es gilt nur, was der Nutzer gesehen hat.

        Der Stand von jetzt wird vorher selbst gesichert. Andere Büros bleiben, wie sie sind, außer
        `board.db` ist verloren: Dann kommen alle zurück, mit den Rollen von heute.
        """
        with self._lock:
            backup = self._find(name)
            sound = self._vault.health() is Health.SOUND
            if sound is (change is None):
                raise RefusedError(Reason.MOVED_ON)
            if not sound:
                today = {office: roster for office, roster in self._rosters().items() if roster}
                self._vault.put_back(backup, partial(self._as_of_today, today))
                self._done = self._failed = None
                return
            saved = _state(self._vault.open(backup), office)
            with self._store.reading(office) as sheet:
                _still(sheet, change)
            self.save(Occasion.RESTORE)
            with self._store.changing(office) as sheet:
                _still(sheet, change)
                before = _whole(sheet)
                back = _back(saved, before, self._roster(office, before), self._now())
                begins = saved.on_board and (
                    not before.on_board or saved.from_file is not before.from_file
                )
                if begins:
                    _hide_for_good(sheet)
                _carry_out(sheet, back, backup, self._now())
                if begins:
                    begun = Entry(OFFICE, self._now(), USER, What.MOVED_IN)
                    sheet.add(replace(saved.move or begun, at=self._now()))

    def _as_of_today(self, today: Mapping[str, Roster], store: Store) -> None:
        """Was die Sitzungen seit der Sicherung lasen, weiß niemand mehr: Sie hören die Regeln, die
        wieder gelten, noch einmal."""
        for office in store.changes():
            with store.changing(office) as sheet:
                sheet.forget_heard()
        roles = RoleList(store, self._now)
        for office, roster in today.items():
            roles.keep(office, with_missing(roster, roles.look(office).roster))

    def _roster(self, office: str, now: _State) -> Roster:
        """Die Rollen von heute. Fing das Büro eben neu an, stehen sie noch nicht am Board."""
        return now.roster or self._rosters().get(office, ())

    def _stands(self, problem: Sentence | None, now: datetime) -> Standing:
        since = (self._standing.since or now) if problem else None
        self._standing = Standing(self._last(), problem, since)
        return self._standing

    def _daily(self, now: datetime) -> Sentence | None:
        kept = self._vault.kept()
        here = [backup for backup in kept if not backup.aside]
        if due(here, now):
            daily = Backup.of(now, Occasion.DAILY)
            try:
                self._vault.keep(daily)
            except BoardError as error:
                aside = [backup for backup in kept if backup.aside]
                if self._vault.elsewhere and due(aside, now):
                    with contextlib.suppress(BoardError):
                        self._vault.keep(replace(daily, aside=True))
                return error.problem
        # Erst jetzt: Ohne neue Sicherung bleibt jede alte.
        self._tidy(self._vault.kept(), now)
        return None

    def _tidy(self, kept: Iterable[Backup], now: datetime) -> None:
        stays = self._stays()
        if stays is None:
            return
        everything = list(kept)
        for aside in (False, True):
            for backup in expired((each for each in everything if each.aside is aside), now, stays):
                self._vault.drop(backup)

    def _last(self) -> datetime | None:
        return next((backup.at for backup in self._vault.kept() if not backup.aside), None)

    def _find(self, name: str) -> Backup:
        for backup in self._vault.kept():
            if backup.name == name:
                return backup
        raise RefusedError(Reason.NO_BACKUP)


def _still(sheet: Sheet, change: int | None) -> None:
    if sheet.last_change(UNSEEN) != change:
        raise RefusedError(Reason.MOVED_ON)


@dataclass(frozen=True, slots=True)
class _State:
    """Das ganze Board eines Büros in einem Augenblick."""

    contents: Contents
    history: Sequence[Entry]
    move: Entry | None
    """Der letzte Wechsel zwischen Datei und Board."""
    reforms: Sequence[Reform]
    figures: Mapping[int, Figures]
    observations: Sequence[Observation]
    commissions: Sequence[Commission]
    meetings: Sequence[Meeting]
    roster: Roster
    guidelines: Sequence[Guideline]
    recurring: Sequence[Recurring]
    office_history: Sequence[Entry]
    """Was unter `OFFICE` steht."""

    def with_names_of(self, roster: Roster) -> _State:
        """Als hätten die Rollen damals schon geheißen wie heute."""
        names = renames(roster)
        if not names:
            return self
        return replace(
            self,
            contents=renamed_in(self.contents, lambda role: called(roster, role)),
            observations=[renamed_observation(each, names) for each in self.observations],
            reforms=[renamed_reform(each, names) for each in self.reforms],
            meetings=[renamed_meeting(each, names) for each in self.meetings],
            guidelines=[renamed_guideline(each, names) for each in self.guidelines],
            recurring=[renamed_recurring(each, names) for each in self.recurring],
        )

    def with_commissions(self, today: Mapping[int, Commission]) -> _State:
        """Mit den Nummern, die seine Aufträge heute haben."""
        cards = {
            at: replace(card, commission=today[card.commission].number)
            if card.commission is not None and card.commission in today
            else card
            for at, card in self.contents.cards.items()
        }
        contents = replace(self.contents, cards=cards)
        return replace(self, contents=contents, commissions=tuple(today.values()))

    @property
    def findings(self) -> Findings:
        return Findings(self.meetings, self.reforms, self.observations)

    @property
    def on_board(self) -> bool:
        """Falsch, wo in einer älteren Version `AUFGABEN.md` galt. Ohne Wechsel galt dort das Board
        ab der ersten Karte."""
        if self.move is None:
            return bool(self.contents.cards or self.contents.questions)
        return self.move.what is What.MOVED_IN

    @property
    def returned(self) -> bool:
        return self.move is not None and self.move.what is What.MOVED_OUT

    @property
    def from_file(self) -> bool:
        return self.on_board and self.move is not None and comes_from_file(self.move)


def _all_of(state: _State) -> Whole:
    return Whole(state.contents, sum(entry.number == OFFICE for entry in state.history))


def _state(store: Reader, office: str) -> _State:
    with store.reading(office) as sheet:
        return _whole(sheet)


def _whole(sheet: Sheet) -> _State:
    contents = sheet.contents()
    office = sheet.entries(OFFICE)
    # Welcher Wechsel gilt, entscheidet erst das Zurückholen. Übergaben ohne Karte kommen mit.
    history = [entry for entry in office if entry.what is What.HANDED_OVER]
    for number in sorted(contents.items):
        history.extend(sheet.entries(number))
    move = last_move(office)
    return _State(
        contents,
        history,
        move,
        sheet.reforms(),
        sheet.figures(),
        sheet.observations(),
        sheet.commissions(),
        sheet.meetings(),
        sheet.roster(),
        sheet.guidelines(),
        sheet.recurring(),
        office,
    )


def _back(saved: _State, now: _State, today: Roster, at: datetime) -> Return:
    roster = with_missing(today, saved.roster)
    saved = saved.with_names_of(roster)
    saved = saved.with_commissions(returning_commissions(saved.commissions, now.commissions))
    exchanged = _exchanged(saved, now)
    back = back_to(saved.contents, now.contents, exchanged)
    ours = (entry for entry in saved.history if entry.number not in back.left_out)
    # Sonst gibt es keine Datei, die sich neu übernehmen ließe.
    from_file = now.from_file or saved.move is not None
    found = regained(saved.findings, now.findings, back.left_out)
    listed = in_force(now.guidelines, now.reforms)
    reforms = returning_from_meetings(found.reforms, listed, Decided(USER, at))
    guidelines = returning(saved.guidelines, now.guidelines, (*now.reforms, *reforms))
    told = (
        replace(entry, text=str(new.number))
        for number, new in guidelines.items()
        for entry in history_of(saved.office_history, number)
    )
    to_file = not saved.on_board and not now.returned and from_file
    return replace(
        back,
        history=(*missing(ours, now.history), *told, *_rules_taken(saved, now)),
        guidelines=tuple(guidelines.values()),
        recurring=returning_recurring(
            saved.recurring,
            now.recurring,
            removed(now.office_history),
            back.left_out,
            highest(now.recurring, now.office_history),
            at,
        ),
        relinked=relinked_recurring(saved.recurring, now.recurring, back.left_out, exchanged),
        reforms=reforms,
        observations=tuple(found.observations),
        meetings=tuple(found.meetings),
        commissions=_commissions(saved, now, back),
        figures={
            number: figures
            for number, figures in saved.figures.items()
            if number not in now.figures and number not in back.left_out
        },
        roster=None if roster == now.roster else roster,
        to_file=to_file,
        in_sight=_in_sight(saved.contents, now.contents, back.left_out),
    )


def _commissions(saved: _State, now: _State, back: Return) -> tuple[Commission, ...]:
    """Die fehlenden, und die, denen das Zurückholen eine Karte nimmt: Sie sind wieder offen."""
    then = (change.then for change in back.changes)
    cards = {item.number: item for item in then if isinstance(item, Card)}
    after = replace(now.contents, cards={**now.contents.cards, **cards})
    missing = [each for each in saved.commissions if each not in now.commissions]
    known = {each.number: each for each in missing}
    known |= {each.number: each for each in robbed(missing, saved.contents, after)}
    known |= {each.number: each for each in robbed(now.commissions, now.contents, after)}
    return tuple(known.values())


def _exchanged(saved: _State, now: _State) -> Collection[int]:
    """Unter diesen Nummern hängt heute eine andere Karte als damals. Das gibt es nur, wenn
    `board.db` einmal verloren war: Dann zählt das Board von vorn."""
    before, today = _beginnings(saved.history), _beginnings(now.history)
    same = {number for number, _ in before & today}
    return {number for number, _ in today - before if number in saved.contents.cards} - same


def _beginnings(history: Iterable[Entry]) -> set[tuple[int, datetime]]:
    return {(entry.number, entry.at) for entry in history if entry.what is What.CREATED}


def _rules_taken(saved: _State, now: _State) -> tuple[Entry, ...]:
    """Dass die Dateien des Teams nicht mehr zählen, gilt nach dem Zurückholen weiter. Sonst gälten
    sie neben den Regeln, die daraus wurden."""
    if taken_in(now.office_history):
        return ()
    return tuple(each for each in saved.office_history if each.what is What.RULES_TAKEN)


def _in_sight(saved: Contents, now: Contents, left_out: Collection[int]) -> frozenset[int]:
    """Die Karten und Fragen von damals. Was in `left_out` steht, bleibt, wie es jetzt ist."""
    stay, _ = now.split(left_out)
    _, back = saved.split(left_out)
    return frozenset(
        item.number
        for contents in (stay, back)
        for item in (*contents.cards.values(), *contents.questions.values())
        if not item.hidden
    )


def _hide_for_good(sheet: Sheet) -> None:
    """Was `Sheet.laid_aside` nennt, käme mit `MOVED_IN` sonst von selbst wieder hervor."""
    aside, contents = sheet.laid_aside(), sheet.contents()
    sheet.save_cards(card for number, card in contents.cards.items() if number in aside)
    for number, question in contents.questions.items():
        if number in aside:
            sheet.save_question(question)


_NOTED = {Fate.HIDES: What.HIDDEN, Fate.MOVES: What.ORDERED}


def _carry_out(sheet: Sheet, back: Return, backup: Backup, now: datetime) -> None:
    for entry in back.history:
        sheet.add(entry)
    if back.roster is not None:
        for _, role in changes_between(sheet.roster(), back.roster):
            sheet.add(Entry(OFFICE, now, USER, What.ROLE_ADDED, role.name, {TASK: role.does}))
        sheet.save_roster(back.roster)
    names = renames(sheet.roster())
    sheet.rename_in_handovers({old.casefold(): name for old, name in names.items()})
    for reform in back.reforms:
        sheet.save_reform(reform)
        sheet.add(Entry(OFFICE, now, USER, What.REFORMED, str(reform.number)))
    _carry_out_rules(sheet, back, now)
    for number, figures in back.figures.items():
        sheet.save_figures(number, figures)
    sheet.save_cards(change.then for change in back.changes if isinstance(change.then, Card))
    sheet.save_insights(change.then for change in back.changes if isinstance(change.then, Insight))
    for change in back.changes:
        if isinstance(change.then, Question):
            sheet.save_question(change.then)
    _note(sheet, back, backup, now)


def _carry_out_rules(sheet: Sheet, back: Return, now: datetime) -> None:
    sheet.save_guidelines(back.guidelines)
    for each in back.guidelines:
        sheet.add(guided(now, USER, each.number, Step.RETURNED))
    sheet.save_recurring((*back.relinked, *back.recurring))
    for each in back.recurring:
        sheet.add(noted(now, USER, each, Recurs.RETURNED))
    sheet.save_observations(back.observations)
    for each in back.observations:
        sheet.add(Entry(OFFICE, now, USER, What.OBSERVED, str(each.number)))
    sheet.save_commissions(back.commissions)
    for each in back.commissions:
        sheet.add(Entry(OFFICE, now, USER, What.COMMISSIONED, str(each.number)))
    for each in back.meetings:
        sheet.save_meeting(each)
        sheet.add(Entry(OFFICE, now, USER, What.MEETING, str(each.number)))


def _note(sheet: Sheet, back: Return, backup: Backup, now: datetime) -> None:
    stamp = backup.at.isoformat(timespec="seconds")
    notes = {
        change.then.number: Entry(
            change.then.number,
            now,
            USER,
            _NOTED.get(change.fate, What.RESTORED),
            stamp,
            _before(change),
        )
        for change in back.changes
    }
    # `MOVED_OUT` blendet alles aus, was danach keinen Eintrag hat. Was damals zu sehen war, bekommt
    # seinen darum erst dann, auch wenn sich daran nichts ändert.
    late = back.in_sight if back.to_file else frozenset[int]()
    for number, note in notes.items():
        if number not in late:
            sheet.add(note)
    if back.to_file:
        sheet.add(Entry(OFFICE, now, USER, What.MOVED_OUT))
    for number in sorted(late):
        sheet.add(notes.get(number) or Entry(number, now, USER, What.SHOWN))


def _before(change: Change) -> Mapping[str, str]:
    """Was der alte Stand überschreibt, bleibt im Verlauf stehen."""
    now, then = change.now, change.then
    if isinstance(now, Card) and isinstance(then, Card):
        return replaced(now, then)
    if isinstance(now, Question) and Aspect.ANSWER in change.aspects and now.answer:
        return {"antwort": now.answer}
    return {}
