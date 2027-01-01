"""Was eine Sitzung am Board tut und was sie dazu liest (docs/adr/0033-board-fuer-sitzungen.md).

Jede Antwort bleibt im Kontext der Sitzung stehen und kostet sie bei jedem Schritt. Darum sind
Listen kurz und nennen, wo mehr steht, und eine Änderung bestätigt eine Zeile. Die Regeln prüft der
Kern.
"""

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from contextlib import suppress
from dataclasses import replace
from datetime import datetime

from officorama.board.application.answers import letter
from officorama.board.application.board import Arrangement, Board, CardDetail, Overview
from officorama.board.application.briefing import Briefing
from officorama.board.application.examining import NumberDesk
from officorama.board.application.kinds import KINDS
from officorama.board.application.moderating import MeetingDesk
from officorama.board.application.observing import Fresh, Noticed, voices_of
from officorama.board.application.principles import Told, about_pace, told
from officorama.board.application.wordings import (
    SHORT,
    cut,
    hint,
    named,
    numbers_of,
    priority_of,
    questions_of,
    recent_answers,
    visible,
)
from officorama.board.domain.actors import Actor, Meant
from officorama.board.domain.card import Card, Column, Contents, Question, Verdict, called
from officorama.board.domain.catching_up import CatchUp
from officorama.board.domain.commission import Commission, Stage, headline, progress_of, to_split
from officorama.board.domain.evidence import Evidence, Seen, evidence_of, lacks_in, missing, shown
from officorama.board.domain.gates import answers_in
from officorama.board.domain.guidelines import Pace
from officorama.board.domain.handing_in import built_since, first_taken, whereabouts_of
from officorama.board.domain.handing_over import NO_CARD, latest_at
from officorama.board.domain.history import Entry, What
from officorama.board.domain.insight import Insight, Kind
from officorama.board.domain.knowledge import InsightDraft, fitting, search
from officorama.board.domain.observations import ObservationDraft, Way, about_workflow
from officorama.board.domain.reforms import Reform, examines
from officorama.board.domain.refusals import BoardError, Reason, RefusedError
from officorama.board.domain.replies import Reply, may_receive, wanted_at
from officorama.board.domain.roster import called as called_today
from officorama.board.domain.roster import does_of
from officorama.board.domain.rules import (
    EFFORTS,
    TITLES,
    Draft,
    QuestionDraft,
    holds_back,
    named_need,
    named_needs,
    shown_evidence,
    shown_stand,
)
from officorama.board.domain.wording import MOST_SHOWN, block
from officorama.board.ports.media import Media
from officorama.board.ports.workplace import Workplace
from officorama.shared.language import Say, Sentence, Value, in_words, sentence, together
from officorama.shared.moments import clock_of, full_day_of
from officorama.shared.roles import is_examiner

REPORTS = 30
"""So viele Beiträge zum Ablauf nennt `noticed_workflow`, die neuesten."""
MINE = 7
"""So viele eigene Karten nennt `tasks`, dazu höchstens `TO_CHECK` zum Prüfen."""
TO_CHECK = 2
ROWS = 19
"""So viele Karten nennt `column`, mit der Überschrift sind es 20 Zeilen."""
HITS = 10
"""So viele Treffer nennt `find`."""
SHORT_ANSWER = 160
DECLINED = 40
"""So viele abgelehnte Ideen nennt `column`, die neuesten."""
SHORT_REASON = 80
NOTES = 12_000
"""So viele Zeichen Kommentare zeigt `card` von selbst, die neuesten. Einer ist immer dabei."""
NOBODY: Mapping[int, Actor] = {}


def _no_media(written: str) -> str:
    raise RefusedError(Reason.FILES_UNKNOWN, file=written)


class ToolDesk:
    """Büro und Person stehen fest, seit das Büro der Sitzung den Zugang gab. Kein Werkzeug nimmt
    sie als Angabe, und niemand handelt hier als der Nutzer."""

    def __init__(
        self,
        board: Board,
        office: str,
        actor: Actor,
        say: Say,
        now: Callable[[], datetime],
        does: str = "",
        media: Media = _no_media,
        step: CatchUp | None = None,
        workplace: Workplace | None = None,
    ) -> None:
        """`does`: was die Rolle dieser Person macht. `step`: Sie soll erst den Hauptbranch
        einholen. `workplace`: wo sie baut; `None`, wo es niemand weiß."""
        self._workplace = workplace
        self._step = step
        if actor.is_user:
            raise ValueError("Eine Sitzung ist nie der Nutzer.")  # kein Text: Fehler im Programm
        self._board = board
        self._office = office
        self._actor = actor
        self._say = say
        self._now = now
        self._does = does
        self._media = media
        self.numbers = NumberDesk(board, office, actor, say)
        self.meeting = MeetingDesk(board, office, actor, say, now, self._today)

    @property
    def leads(self) -> bool:
        return self._actor.leads

    @property
    def examines(self) -> bool:
        return examines(self._actor)

    @property
    def chairs(self) -> bool:
        """Ob diese Sitzung ein Meeting leiten soll: der Prüfer, und wo es keinen gibt, die
        Leitung."""
        if not self._actor.leads:
            return self.examines
        try:
            roster = self._board.look(self._office).roster
        except BoardError:
            return False
        return bool(roster) and not any(is_examiner(each.name) for each in roster)

    def welcome(self) -> str:
        """Steht vom Start an im Kontext der Sitzung, auch nach dem Fortsetzen. Darum steht darin
        nichts, was sich ändert, außer: Hängt keine Karte und keine Frage am Board, stehen die
        Aufgaben vielleicht noch in der Datei, und der Nutzer holt sie."""
        try:
            overview = self._board.look(self._office)
        except BoardError as error:
            return self._words("desk.welcome_broken", problem=error.problem)
        if overview.contents.is_blank:
            return self._words("desk.welcome_empty")
        return self._words("desk.welcome")

    def begin(self) -> str:
        """Der Einstieg. Er ersetzt lange Dateien und ist darum selbst kurz."""
        return self._begun(afresh=False)

    def _begun(self, *, afresh: bool) -> str:
        """Mit `afresh` beginnt sein Gespräch eben erst, und er weiß sonst nichts."""
        overview, now = self._board.look(self._office), self._now()
        handovers = self._board.handovers(self._office)
        contents, observed = overview.contents, overview.observations
        does = does_of(overview.roster, self._actor.role) or self._does
        new = self._to_split(overview)
        briefing = Briefing(
            contents,
            handovers,
            self._actor,
            does,
            self._say,
            now,
            observed,
            self._step,
            overview.roster,
            new,
        )
        book = self._board.guidelines.look(self._office)
        rules = told(book.for_(self._actor), self._say)
        pace = book.pace if self._actor.leads else None
        self._has_read(rules, pace, afresh=afresh)
        bare = contents.is_blank and briefing.is_bare() and not rules.text and not new
        parts = [
            "" if bare else briefing.text(),
            about_pace(pace, self._say) if pace and not bare else "",
            rules.text,
            self._words("desk.nothing_yet") if contents.is_blank and not new else "",
            *self._to_decide(),
        ]
        return "\n".join(filter(None, parts))

    def rules(self) -> str:
        """Alle, die für ihn gelten, ganz."""
        book = self._board.guidelines.look(self._office)
        rules = told(book.for_(self._actor), self._say, room=None)
        pace = book.pace if self._actor.leads else None
        self._has_read(rules, pace, afresh=False)
        said = [about_pace(pace, self._say) if pace else "", rules.text]
        return "\n".join(filter(None, said)) or self._words("guide.none")

    def propose_rule(self, text: str, roles: Iterable[str]) -> str:
        """Gelten tut sie erst mit dem Ja des Nutzers."""
        self._board.guidelines.add(self._office, text, roles, self._actor)
        return self._words("guide.proposed")

    def _has_read(self, rules: Told, pace: Pace | None, *, afresh: bool) -> None:
        """Aus welcher Quelle eine Regel ist, macht nur hier einen Unterschied."""
        numbers = {each.source.number for each in rules.read if isinstance(each.source, Reform)}
        who = self._office, self._actor
        self._board.meetings.begun_by(*who, numbers, afresh=afresh)
        self._board.guidelines.begun_by(*who, rules.read, pace, afresh=afresh)

    def unasked(self) -> str:
        """Derselbe Einstieg, wenn ein Gespräch beginnt. Leer, wo er nichts Neues sagt: Dass am
        Board nichts hängt oder es nicht zu lesen ist, steht schon in `welcome`."""
        try:
            text = self._begun(afresh=True)
        except BoardError:
            return ""
        return "" if text == self._words("desk.nothing_yet") else text

    def tasks(self) -> str:
        """Was für diese Sitzung ansteht."""
        overview = self._board.look(self._office)
        new = self._to_split(overview)
        if overview.contents.is_blank and not new:
            return "\n".join([self._words("desk.nothing_yet"), *self._to_decide()])
        contents, checking = overview.contents, overview.checking
        me, cards = self._actor, visible(contents)
        held = [card for card in cards if card.holder and card.holder.id == me.id]
        coming = [
            card
            for card in cards
            if card.column is Column.NEXT and card.meant_for and card.meant_for.means(me)
        ]
        to_check = [
            card
            for card in cards
            if card.column is Column.CHECKING and all(each.id != me.id for each in card.builders)
        ]
        if is_examiner(me.role):
            coming, to_check = [], []  # Er misst nur zum Rückblick (ADR 0064).
        # Was das Büro ihr gab, zuerst, und zuletzt, was schon ein anderer prüft.
        to_check.sort(key=lambda card: _mine_first(checking.get(card.number), me))
        lines = [
            *self._group(self._column_title(Column.RUNNING), held, MINE, contents),
            *self._group(
                self._column_title(Column.NEXT), coming, max(1, MINE - len(held)), contents
            ),
        ] or [self._words("desk.nothing_for_you")]
        lines += self._group(self._words("desk.to_check"), to_check, TO_CHECK, contents, checking)
        if me.leads and (left := [card for card in cards if _is_undistributed(card)]):
            lines.append(self._words("desk.undistributed", numbers=numbers_of(left)))
        lines += new
        got = tuple(self._received())
        known = {reply.number for reply in got}
        lines += (self._say(letter(reply)) for reply in got)
        lines += (*self._answers(contents, known), *self._open_questions(contents))
        return "\n".join([*self._hints(), *self._to_decide(), *lines, self._whole_board(cards)])

    def column(self, column: Column, first: int = 1) -> str:
        """Alle Karten einer Spalte, auch die der anderen. `first` zählt ab 1."""
        overview = self._board.look(self._office)
        contents, checking = overview.contents, overview.checking
        cards = [card for card in visible(contents) if card.column is column]
        if column is Column.DONE:
            cards.reverse()  # Das zuletzt Fertige zuerst.
        declined = self._declined() if column is Column.IDEAS else ()
        if not cards:
            return "\n".join([self._words("desk.column_empty", column=TITLES[column]), *declined])
        begin = min(max(first, 1), len(cards))
        shown = cards[begin - 1 : begin - 1 + ROWS]
        last = begin + len(shown) - 1
        place: dict[str, Value] = {
            "column": TITLES[column],
            "first": begin,
            "last": last,
            "total": len(cards),
        }
        head = (
            self._words("desk.column", **place)
            if last == len(cards)
            else self._words("desk.column_more", **place, next=last + 1)
        )
        rows = (self._row(card, contents, checking, whose=True) for card in shown)
        return "\n".join([head, *rows, *declined])

    def commission(self, number: int) -> str:
        """Ein Auftrag des Nutzers ganz, mit dem, was schon daraus wurde."""
        progress = self._board.commissions.look(self._office, number)
        contents = self._contents()
        lines = [self._words("desk.commission", number=str(number)), progress.commission.text]
        if progress.commission.hidden:
            lines.append(self._words("desk.commission_hidden"))
        if progress.cards:
            lines.append(self._words("desk.commission_cards"))
            for card in progress.cards:
                column = self._say(TITLES[card.column])
                lines.append(f"{column}: {self._row(card, contents, NOBODY, whose=True)}")
        if unwanted := self._board.commissions.unwanted(self._office, number):
            lines.append(self._words("desk.commission_unwanted"))
            lines += [f"{card.number} {cut(card.texts.title, SHORT)}" for card in unwanted]
        if self.leads and to_split((progress.commission,)):
            lines.append(self._words("desk.commission_how", number=str(number)))
        return "\n".join(lines)

    def card(self, number: int, *, everything: bool = False) -> str:
        """Eine Karte, eine Frage oder einen Eintrag im Wissen ganz. Ältere Kommentare nur mit
        `everything`."""
        contents = self._contents()
        if number in contents.insights:
            insight = self._board.knowledge.read(self._office, number)
            observations = self._board.observing.every(self._office)
            return self._whole_insight(insight, tuple(voices_of(insight, observations)))
        if number in contents.questions:
            return self._whole_question(self._board.question(self._office, number))
        return self._whole_card(self._board.card(self._office, number), everything)

    def take(self, number: int) -> str:
        self._board.take(self._office, number, self._actor)
        title = self._board.card(self._office, number).card.texts.title
        return self._words("desk.taken", number=str(number), title=title)

    def report(self, number: int, text: str, files: Sequence[str] = ()) -> str:
        shown = self._shown(files)
        self._board.comment(self._office, number, text, self._actor, shown)
        return self._words("desk.reported", number=str(number))

    def split_up(self, commission: int, text: str) -> str:
        """Alle Wünsche aus einem Auftrag des Nutzers sind Karten."""
        progress = self._board.commissions.split(self._office, commission, text, self._actor)
        numbers = numbers_of(progress.cards) or "0"
        return self._words("desk.split_up", number=str(commission), numbers=numbers)

    def hand_over(self, number: int | None, text: str, files: Sequence[str] = ()) -> str:
        shown = self._shown(files)
        at = self._board.hand_over(self._office, number, text, self._actor, shown)
        if at == NO_CARD:
            return self._words("desk.handed_over_role")
        return self._words("desk.handed_over", number=str(at))

    def submit(
        self,
        number: int,
        remark: str = "",
        files: Sequence[str] = (),
        proof: str = "",
        reason: str = "",
    ) -> str:
        """`proof`: wie sie geprüft hat. `reason`: warum es ohne das geht, was noch fehlt."""
        shown = self._shown(files)
        # Davor: Solange das Board offen ist, wartet jeder andere, und Git braucht manchmal lange.
        seen, evidence = self._examined(number, proof, reason)
        handed_in = seen.handed if seen else None
        self._board.submit(self._office, number, self._actor, remark, shown, handed_in, evidence)
        said = self._words("desk.submitted", number=str(number))
        return f"{self._say(whereabouts_of(handed_in))}\n{said}" if handed_in else said

    def give_back(self, number: int, reason: str = "", files: Sequence[str] = ()) -> str:
        self._board.give_back(self._office, number, self._actor, reason, self._shown(files))
        return self._lies(number, Column.NEXT)

    def check(self, number: int, good: bool, reason: str = "") -> str:
        if good:
            self._board.approve(self._office, number, self._actor, reason)
            return self._words("desk.approved", number=str(number))
        self._board.reopen(self._office, number, self._actor, reason)
        return self._words("desk.reopened", number=str(number))

    def create(self, draft: Draft) -> str:
        """Schlägt vor. Was darüber hinausgeht, nimmt der Kern nur von der Leitung an."""
        if draft.meant_for:
            draft = replace(draft, meant_for=Meant(self._today(draft.meant_for.name)))
        said = self._lies(self._board.create(self._office, draft, self._actor), draft.column)
        if draft.commission is None:
            return said
        progress = self._board.commissions.look(self._office, draft.commission)
        if progress.commission.split is not None:
            return said
        ask = self._words("desk.split_next", number=str(draft.commission))
        return f"{said}\n{ask}"

    def arrange(self, number: int, wishes: Arrangement) -> str:
        """Antwortet damit, wie die Karte jetzt liegt."""
        if wishes.role:
            wishes = replace(wishes, role=self._today(wishes.role.strip()))
        before = self._split(self._board.card(self._office, number).card.commission)
        self._board.arrange(self._office, number, wishes, self._actor)
        card = self._board.card(self._office, number).card
        facts = ", ".join(map(self._say, [*_facts(card), *_conditions(card)]))
        said = self._words("desk.arranged", number=str(number), facts=facts)
        if before is None or self._split(before) is not None:
            return said
        # Dem Wunsch dort fehlt jetzt seine Karte.
        again = self._words("desk.split_again", number=str(before))
        return f"{said}\n{again}"

    def _split(self, commission: int | None) -> int | None:
        """Seine Nummer, solange er zu sehen ist und als aufgeteilt gilt."""
        if commission is None:
            return None
        found = self._board.commissions.look(self._office, commission).commission
        return None if found.hidden or found.split is None else commission

    def ask(self, draft: QuestionDraft) -> str:
        meant_for = self._today(draft.meant_for.strip())
        whole = replace(draft, files=self._shown(draft.files), meant_for=meant_for)
        number = self._board.ask(self._office, whole, self._actor)
        contents = self._contents()
        goes_to = wanted_at(contents.questions[number], contents)
        if goes_to.fits(self._actor):
            return self._words("desk.asked", number=str(number))
        return self._words("desk.asked_for", number=str(number), who=goes_to.name)

    def find(self, words: str) -> str:
        """Titel aus dem Wissen. Ohne Wörter, was dieser Rolle nützt."""
        insights = self._contents().insights.values()
        found = search(insights, words) if words.strip() else fitting(insights, self._actor, "")
        if not found:
            return self._words("desk.no_insight")
        lines = [
            f"{each.number} {self._say(KINDS[each.kind])}: {each.title}" for each in found[:HITS]
        ]
        if len(found) > HITS:
            lines.append(self._words("desk.more_insights", count=len(found) - HITS))
        return "\n".join([*lines, self._words("desk.read_insight")])

    def note(self, draft: InsightDraft) -> str:
        draft = replace(draft, roles=tuple(map(self._today, draft.roles)))
        number = str(self._board.knowledge.note(self._office, draft, self._actor))
        if draft.replaces is None:
            return self._words("desk.noted", number=number)
        return self._words("desk.noted_instead", number=number, old=str(draft.replaces))

    def notice(self, drafts: Sequence[ObservationDraft]) -> str:
        """Was dieser Sitzung auffiel. Antwortet je Punkt, wohin er ging."""
        today = [replace(each, roles=tuple(map(self._today, each.roles))) for each in drafts]
        found = self._board.observing.notice(self._office, today, self._actor)
        return "\n".join(map(self._noticed, found))

    def noticed_workflow(self) -> str:
        """Was fürs nächste Meeting vorgemerkt ist. Daraus schreibt die Leitung den Rückblick."""
        said = about_workflow(self._board.observing.every(self._office))
        if not said:
            return self._words("desk.no_workflow")
        lines = [self._words("desk.workflow")]
        if len(said) > REPORTS:
            lines.append(self._words("desk.workflow_older", count=len(said) - REPORTS))
        for each in said[-REPORTS:]:
            place: dict[str, Value] = {
                "when": clock_of(each.at.astimezone(self._now().tzinfo)),
                "who": each.by.role or named(each.by),  # Das Meeting spricht je Rolle.
                "text": each.text,
            }
            lines.append(
                self._words("desk.workflow_row_proof", **place, proof=each.proof)
                if each.proof
                else self._words("desk.workflow_row", **place)
            )
        return "\n".join(lines)

    def outdate(self, number: int) -> str:
        self._board.knowledge.outdate(self._office, number, self._actor)
        return self._words("desk.outdated", number=str(number))

    def _shown(self, files: Sequence[str]) -> tuple[str, ...]:
        """Alles davon geht, oder es geschieht nichts: Was still fehlte, sähe der Nutzer nie."""
        if len(files) > MOST_SHOWN:
            field = sentence("cards.field_files")
            raise RefusedError(Reason.TOO_MANY, field=field, limit=MOST_SHOWN)
        return tuple(dict.fromkeys(map(self._media, files)))

    def _examined(
        self, number: int, proof: str, reason: str
    ) -> tuple[Seen | None, Evidence | None]:
        """Der Stand, den sie gerade abgibt, und der Nachweis dazu. Fehlt etwas ohne Grund,
        geschieht nichts. Ist es nicht ihre Karte, sagt das gleich das Board."""
        card = self._contents().cards.get(number)
        if not (card and card.holder and card.holder.id == self._actor.id):
            return None, None
        proof = block(proof, sentence("evidence.field_proof"))
        reason = block(reason, sentence("evidence.field_reason"))
        seen = Seen(silent=True, commands=None)
        if self._workplace:
            entries = self._board.card(self._office, number).entries
            since, first = built_since(entries), first_taken(entries)
            seen = self._workplace.seen(since, first, card.handed_in)
        lacks = lacks_in(seen, proof, card.handed_in)
        if lacks and not reason:
            every = together((missing(each, seen) for each in lacks), "evidence.and") or ""
            raise RefusedError(Reason.INCOMPLETE, number=number, missing=every)
        return seen, evidence_of(seen, lacks, proof, reason)

    def _to_split(self, overview: Overview) -> list[str]:
        """Aufträge, die noch nicht ganz aufgeteilt sind. Das macht nur die Leitung."""
        if not self.leads:
            return []
        return [self._unsplit(each, overview.contents) for each in to_split(overview.commissions)]

    def _unsplit(self, commission: Commission, contents: Contents) -> str:
        number, text = str(commission.number), headline(commission, SHORT)
        progress = progress_of(commission, contents)
        if progress.stage is Stage.NEW:
            return self._words("desk.commission_new", number=number, text=text)
        cards = numbers_of(progress.cards) or "0"
        return self._words("desk.commission_begun", number=number, text=text, numbers=cards)

    def _contents(self) -> Contents:
        return self._board.look(self._office).contents

    def _today(self, role: str) -> str:
        """Wie eine Rolle heute heißt: Wer vom neuen Namen noch nichts weiß, nennt den alten."""
        return called_today(self._board.look(self._office).roster, role) if role else role

    def _words(self, key: str, **values: Value) -> str:
        return self._say(sentence(key, **values))

    def _lies(self, number: int, column: Column) -> str:
        return self._words("desk.placed", number=str(number), column=TITLES[column])

    def _column_title(self, column: Column) -> str:
        return self._words("desk.group", column=TITLES[column])

    def _declined(self) -> Iterable[str]:
        """Wer Ideen sucht, liest erst, was es gibt. Dort steht auch, was der Nutzer nicht will."""
        found = self._board.declined(self._office)
        if not found:
            return
        yield self._words("desk.declined")
        for each in found[:DECLINED]:
            reason = cut(" ".join(each.reason.split()), SHORT_REASON)
            title = cut(each.title, SHORT)
            yield f"{each.number} {title}: {reason}" if reason else f"{each.number} {title}"
        if len(found) > DECLINED:
            yield self._words("desk.declined_more", count=len(found) - DECLINED)

    def _group(
        self,
        head: str,
        cards: Sequence[Card],
        most: int,
        contents: Contents,
        checking: Mapping[int, Actor] = NOBODY,
    ) -> Iterable[str]:
        if not cards:
            return
        yield head
        yield from (self._row(card, contents, checking) for card in cards[:most])
        if len(cards) > most:
            yield self._words("desk.more", count=len(cards) - most)

    def _row(
        self,
        card: Card,
        contents: Contents,
        checking: Mapping[int, Actor],
        *,
        whose: bool = False,
    ) -> str:
        """`whose`: auch, für wen sie ist oder wer sie hat."""
        about: list[Sentence] = []
        if whose and card.holder:
            about.append(sentence("desk.held_by", who=named(card.holder)))
        elif whose and card.meant_for:
            about.append(sentence("desk.for_role", who=card.meant_for.name))
        if urgency := priority_of(card):
            about.append(urgency)
        if waiting := holds_back(card, contents):
            about.append(sentence("desk.waits", needs=named_needs(card, waiting, contents)))
        if card.verdict is Verdict.SHELVED:
            about.append(sentence("desk.shelved"))
        about += self._checked_by(checking.get(card.number))
        said = f" ({', '.join(map(self._say, about))})" if about else ""
        return f"{called(card)} {cut(card.texts.title, SHORT)}{said}"

    def _checked_by(self, who: Actor | None) -> Iterable[Sentence]:
        if who:
            mine = who.id == self._actor.id
            yield sentence("desk.you_check") if mine else sentence("desk.checked_by", who=who.name)

    def _noticed(self, noticed: Noticed) -> str:
        if noticed.fresh is not Fresh.NEW:
            joined = noticed.fresh is Fresh.JOINED
            said = self._words("desk.noticed_joined" if joined else "desk.noticed_again")
            if noticed.insight is None:
                return said
            number, roles = str(noticed.insight), ", ".join(noticed.roles)
            where = (
                self._words("desk.noticed_where", number=number, roles=roles)
                if roles
                else self._words("desk.noticed_where_everyone", number=number)
            )
            return f"{said} {where}"
        if noticed.insight is not None:
            return self._words("desk.noticed_proposed", number=str(noticed.insight))
        if noticed.way is Way.WORKFLOW:
            return self._words("desk.noticed_kept")
        if not noticed.roles:
            return self._words("desk.noticed_everyone")
        return self._words("desk.noticed_now", roles=", ".join(noticed.roles))

    def _to_decide(self) -> Iterable[str]:
        if self.meeting.is_asked():
            yield self._words("desk.to_decide")

    def _hints(self) -> Iterable[str]:
        """Was sie jetzt betrifft und noch bei niemandem ankam, etwa weil das Büro zu ist oder ihr
        nicht schreiben kann. Danach gilt es als verteilt."""
        for each in self._board.look(self._office).observations:
            if each.role_of(self._actor) is None:
                continue
            with suppress(BoardError, RefusedError):  # Lesen geht auch, wenn gerade jemand sperrt.
                for _ in self._board.observing.reach(self._office, each.number, [self._actor]):
                    yield self._say(hint(each))

    def _received(self) -> Iterable[Reply]:
        """Antworten, die noch bei niemandem ankamen, etwa weil das Büro ihr nicht schreiben kann.
        Hier liest sie sie ganz, und damit sind sie angekommen."""
        now = self._now()
        for each in self._board.replying.pending(self._office):
            if not may_receive(each, self._actor, now):
                continue
            with suppress(BoardError, RefusedError):  # Lesen geht auch, wenn gerade jemand sperrt.
                if self._board.replying.receive(self._office, each, self._actor):
                    yield each

    def _answers(self, contents: Contents, known: Collection[int]) -> Iterable[str]:
        """`known`: Die stehen schon ganz da."""
        mine = [each for each in questions_of(self._actor, contents) if each.number not in known]
        return recent_answers(mine, self._now(), self._say, SHORT_ANSWER)

    def _open_questions(self, contents: Contents) -> Iterable[str]:
        still = [each for each in questions_of(self._actor, contents) if each.answer is None]
        if still:
            yield self._words("desk.open_questions", numbers=numbers_of(still))

    def _whole_board(self, cards: Sequence[Card]) -> str:
        columns = ", ".join(
            f"{self._say(TITLES[column])} {sum(card.column is column for card in cards)}"
            for column in Column
        )
        return self._words("desk.board", columns=columns)

    def _whole_card(self, detail: CardDetail, everything: bool) -> str:
        card, texts = detail.card, detail.card.texts
        lines = [
            self._words("desk.card", number=called(card), title=texts.title),
            ", ".join(map(self._say, [*_facts(card), *self._checked_by(detail.checked_by)])),
        ]
        lines += map(self._say, _handed(card))
        if card.commission is not None:
            lines.append(self._words("desk.from_commission", number=str(card.commission)))
        if texts.done_when:
            lines.append(self._words("desk.done_when", text=texts.done_when))
        if texts.benefit:
            lines.append(self._words("desk.benefit", text=texts.benefit))
        if texts.effort:
            lines.append(self._words("desk.effort", effort=EFFORTS[texts.effort]))
        if texts.first_step:
            lines.append(self._words("desk.first_step", text=texts.first_step))
        if texts.description:
            lines.append(texts.description)
        lines += self._files(texts.files)
        if texts.needs:
            needs = (self._need(number, detail) for number in texts.needs)
            lines.append(self._words("desk.needs", needs=", ".join(needs)))
        lines += (
            self._words(
                "desk.card_question",
                number=called(each),
                question=each.text,
                answer=sentence("desk.not_answered") if each.answer is None else each.answer,
            )
            for each in detail.questions
        )
        handover = latest_at(card.number, _handovers(detail.entries))
        if handover:
            lines.append(self._note(handover))
        rest = [entry for entry in detail.entries if entry is not handover]
        return "\n".join([*lines, *self._notes(rest, everything)])

    def _need(self, number: int, detail: CardDetail) -> str:
        named_so = named_need(detail.card, number, detail.needed)
        if number in detail.waits_for and isinstance(named_so, str):
            return self._words("desk.needs_open", number=named_so)
        return in_words(named_so, self._say)

    def _notes(self, entries: Iterable[Entry], everything: bool) -> Iterable[str]:
        """Was jemand dazu schrieb, das Älteste zuerst."""
        notes = [
            self._note(entry)
            for entry in entries
            if (entry.text or entry.files) and entry.what in _NOTED
        ]
        if not notes:
            return
        shown = notes if everything else _latest(notes)
        older = len(notes) - len(shown)
        yield self._words("desk.notes_older", count=older) if older else self._words("desk.notes")
        yield from shown

    def _note(self, entry: Entry) -> str:
        when, who = clock_of(entry.at), named(entry.who)
        said = self._words(_NOTED[entry.what], when=when, who=who, text=entry.text)
        return "\n".join([said, *self._files(entry.files)])

    def _files(self, files: Sequence[str]) -> Iterable[str]:
        if files:
            yield self._words("desk.files", files=", ".join(files))

    def _whole_question(self, question: Question) -> str:
        lines = [self._words("desk.question", number=called(question), question=question.text)]
        if question.card is not None:
            lines.append(self._words("desk.question_on", number=str(question.card)))
        if question.background:
            lines.append(question.background)
        lines += self._files(question.files)
        if question.answers:  # Aus `AUFGABEN.md` kommen auch Fragen ohne Auswahl oder Empfehlung.
            lines.append(
                self._words(
                    "desk.question_choice" if question.recommendation else "desk.question_answers",
                    answers=" / ".join(question.answers),
                    recommendation=question.recommendation,
                )
            )
        answer = sentence("desk.not_answered") if question.answer is None else question.answer
        return "\n".join([*lines, self._words("desk.question_answer", answer=answer)])

    def _whole_insight(self, insight: Insight, voices: Sequence[Actor]) -> str:
        head = f"{self._say(KINDS[insight.kind])} {insight.number}: {insight.title}"
        about = [self._say(full_day_of(insight.at)), in_words(named(insight.by), self._say)]
        if insight.roles:
            about.append(self._words("desk.for_role", who=", ".join(insight.roles)))
        lines = [head, ", ".join(about)]
        if insight.replaced_by is not None:
            lines.append(self._words("desk.insight_replaced", number=str(insight.replaced_by)))
        elif insight.outdated:
            lines.append(self._words("desk.insight_outdated"))
        elif insight.proposed:
            lines.append(self._words("desk.insight_proposed"))
        if voices:
            who = ", ".join(in_words(named(each), self._say) for each in voices)
            lines.append(self._words("desk.insight_voices", who=who))
        lines.append(insight.text)
        if insight.reason:
            lines.append(self._words("desk.insight_reason", text=insight.reason))
        if insight.proof:
            lines.append(self._words("desk.insight_proof", text=insight.proof))
        if insight.question is not None:
            lines.append(self._words("desk.insight_question", number=str(insight.question)))
        if insight.kind is Kind.DECISION:
            lines.append(self._words("desk.insight_decided"))
        return "\n".join(filter(None, lines))


_NOTED = {
    What.COMMENTED: "desk.note_comment",
    What.HANDED_OVER: "entry.handover",
    What.PLANNED: "desk.note_planned",
    What.SHELVED: "desk.note_shelved",
    What.LATER: "desk.note_later",
    What.DECLINED: "desk.note_declined",
    What.UNDECIDED: "desk.note_undecided",
    What.SUBMITTED: "desk.note_submitted",
    What.GIVEN_BACK: "desk.note_returned",
    What.APPROVED: "desk.note_approved",
    What.REOPENED: "desk.note_reopened",
    What.MERGED: "desk.note_merged",
    What.BOUNCED: "desk.note_bounced",
    What.CHECK_AGAIN: "desk.note_check_again",
}


def _mine_first(who: Actor | None, me: Actor) -> int:
    if who is None:
        return 1
    return 0 if who.id == me.id else 2


def _handovers(entries: Iterable[Entry]) -> list[Entry]:
    return [entry for entry in entries if entry.what is What.HANDED_OVER]


def _is_undistributed(card: Card) -> bool:
    return card.column is Column.NEXT and card.meant_for is None


def _handed(card: Card) -> Iterable[Sentence]:
    """Was abgegeben ist, und der Nachweis dazu."""
    if handed := shown_stand(card):
        yield whereabouts_of(handed)
    if evidence := shown_evidence(card):
        yield from shown(evidence)


def _conditions(card: Card) -> Iterable[Sentence]:
    for each in card.texts.only_if:
        yield sentence("desk.only", number=str(each.number), only=answers_in(each.answers))


def _facts(card: Card) -> Iterable[Sentence]:
    yield TITLES[card.column]
    if card.verdict is Verdict.SHELVED:
        yield sentence("desk.shelved")
    if urgency := priority_of(card):
        yield urgency
    if card.meant_for:
        yield sentence("desk.for_role", who=card.meant_for.name)
    if card.holder:
        yield sentence("desk.held_by", who=named(card.holder))
    elif card.builders:
        yield sentence("desk.built_by", who=named(card.builders[-1]))
    if card.reopened:
        yield sentence("desk.reopened_times", count=card.reopened)
    if card.hidden:
        no = card.verdict is Verdict.NO
        yield sentence("desk.is_declined" if no else "desk.hidden")


def _latest(notes: Sequence[str]) -> Sequence[str]:
    room, begin = NOTES, len(notes)
    while begin and (begin == len(notes) or room >= len(notes[begin - 1])):
        begin -= 1
        room -= len(notes[begin])
    return notes[begin:]
