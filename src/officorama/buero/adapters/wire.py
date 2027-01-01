"""Stand und Ereignisse als JSON, genau im Aufbau von docs/spec.md, Abschnitt 5."""

from collections.abc import Callable, Collection, Iterable
from datetime import datetime

from officorama.board.domain.actors import TESTERS
from officorama.board.domain.card import Column
from officorama.board.domain.dispatch import Out, Ready
from officorama.board.domain.guidelines import in_force
from officorama.board.domain.tally import Tally
from officorama.buero.adapters.wire_queue import queue_as_json
from officorama.buero.application.taking_over import still_in_files
from officorama.buero.domain.catching_up import Turn
from officorama.buero.domain.day_end import DayEnd, to_resume
from officorama.buero.domain.evening import Evening
from officorama.buero.domain.events import (
    Arrival,
    Departure,
    Event,
    MeetingBegins,
    Message,
    TaskDone,
)
from officorama.buero.domain.freshening import Freshness
from officorama.buero.domain.handovers import Handover
from officorama.buero.domain.helpers import CodexUse, Helper
from officorama.buero.domain.homeward import Homeward
from officorama.buero.domain.known_settings import BY_LEAD, BY_USER
from officorama.buero.domain.load_hour import SharedMoment
from officorama.buero.domain.meeting_notices import Proposal
from officorama.buero.domain.muster import Muster
from officorama.buero.domain.overlaps import SHOWN, SharedWork
from officorama.buero.domain.readings import (
    Condition,
    Limit,
    Limits,
    Load,
    Machine,
    NamedLoad,
    Office,
)
from officorama.buero.domain.relieving import Progress
from officorama.buero.domain.responsible import responsible
from officorama.buero.domain.resuming import evening_model
from officorama.buero.domain.rhythm import advice
from officorama.buero.domain.spending import Consumption, SpanState, SpendingState, Started
from officorama.buero.domain.squads import Squad
from officorama.buero.domain.state import Assignment, Member, OfficeState, RoleState, State
from officorama.buero.domain.strays import Drift
from officorama.buero.domain.templates import Template
from officorama.git.domain.repository import Commit
from officorama.last.domain.programs import GODOT
from officorama.plaetze.domain.limits import same
from officorama.plaetze.domain.line import Line
from officorama.plaetze.domain.line import Waiting as Slot
from officorama.shared.language import Language, Say, Sentence, in_words, sentence, speaking
from officorama.shared.roles import is_examiner
from officorama.shared.texts import mended
from officorama.sitzungen.domain.journal import Context, UsedModel
from officorama.sitzungen.domain.tokens import NAMELESS
from officorama.steuerung.domain.background import Terminal
from officorama.steuerung.domain.inquiry import Inquiry
from officorama.steuerung.domain.models import ModelChoice
from officorama.steuerung.domain.post import Letter
from officorama.team.domain.team import OldRules, Review, RoleTable, Team

type Json = dict[str, object]

MESSAGE_LENGTH = 140


def state_as_json(state: State, say: Say) -> Json:
    spoken = {each.office.id: each.office.language for each in state.offices}

    def suggested(words: str | Sentence, office: str | None) -> str:
        """Eine Sitzung soll es lesen, darum in der Sprache ihres Büros."""
        language = spoken.get(office or "", Language.GERMAN)
        return in_words(words, speaking(language))

    return {
        "zeit": _time(state.at),
        "bueros": [_office(office, say, state.at) for office in state.offices],
        "rechner": _machine(state.machine),
        "andere_last": [_named_load(row) for row in state.other_loads],
        "plaetze": [_line(each) for each in state.slots],
        "limits": _limits(state.limits),
        "codex_limits": _limits(state.codex_limits),
        "fuer_dich": [
            {
                "id": notice.id,
                "art": notice.kind.value,
                "buero": notice.office,
                "person": notice.person,
                "text": in_words(notice.text, say),
                "seit": _time(notice.since),
                "vorschlag": suggested(notice.suggestion, notice.office)
                if notice.suggestion
                else None,
                "an": notice.addressee.value if notice.suggestion else None,
                "einzeln": [in_words(part, say) for part in notice.parts],
                "nummer": notice.number,
                "regel": notice.proposal and _proposal(notice.proposal, say),
            }
            for notice in state.for_you
        ],
        "feierabend": {
            "bereit": state.closing.ready,
            "offen": [
                {
                    "buero": obstacle.office,
                    "person": obstacle.person,
                    "grund": say(obstacle.reason),
                }
                for obstacle in state.closing.obstacles
            ],
        },
        "quellen": [
            {
                "name": source.name,
                "ok": source.ok,
                "hinweis": in_words(source.hint, say) if source.hint else None,
                "zuletzt": _time(source.last_good) if source.last_good else None,
            }
            for source in state.sources
        ],
    }


def load_hour_as_json(moments: Iterable[SharedMoment]) -> Json:
    """Jeder Augenblick ist aufgebaut wie die Last im Stand."""
    return {
        "momente": [
            {
                "zeit": _time(moment.at),
                "rechner": _load(moment.machine),
                "personen": {
                    person: _load_with_programs(load) for person, load in moment.people.items()
                },
                "andere_last": [_named_load(row) for row in moment.others],
            }
            for moment in moments
        ]
    }


def event_as_json(event: Event) -> Json:
    base: Json = {"buero": event.office, "zeit": _time(event.at)}
    match event:
        case Message(sender=sender, recipient=recipient, text=text, enclosures=enclosures):
            return {
                "art": "nachricht",
                **base,
                "von": sender,
                "an": recipient,
                "text": _cut(text)[0],
                "anhaenge": enclosures,
            }
        case Arrival(person=person):
            return {"art": "kommt", **base, "person": person}
        case Departure(person=person):
            return {"art": "geht", **base, "person": person}
        case TaskDone(person=person, title=title):
            return {"art": "fertig", **base, "person": person, "titel": title}
        case MeetingBegins():  # pragma: no branch (letzte Art, pyright prüft die Vollständigkeit)
            return {"art": "meeting_beginnt", **base}


def _time(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def _cut(text: str) -> tuple[str, bool]:
    """Der Anfang, und ob etwas fehlt. Den Rest holt die Seite erst, wenn ihn jemand aufklappt."""
    short = len(text) <= MESSAGE_LENGTH
    return mended(text if short else text[: MESSAGE_LENGTH - 1].rstrip() + "…"), not short


def _office(state: OfficeState, say: Say, at: datetime) -> Json:
    return {
        "id": state.office.id,
        "name": state.office.name,
        "ordner": state.office.folder,
        "gefunden": state.office.found,
        "wandfarbe": state.office.wall.value,
        "sprache": state.office.language.value,
        "modelle": {
            "alle": _choice(state.office.models.everyone),
            "rollen": [
                {"rolle": role, **_choice(choice)}
                for role, choice in state.office.models.roles.items()
            ],
            "zuletzt": list(state.spending.models) if state.spending else [],
        },
        "nach_der_karte": {
            "art": state.office.freshness.mode.value,
            "unter": state.office.freshness.small,
        },
        "feierabend": _evening(state.office.evening) if state.office.evening else None,
        "tagesabschluss": _day_end(state, state.day_end) if state.day_end else None,
        "rollen": [
            {**_role(role, state.office), "ausgeblendet": role.offer.hidden} for role in state.roles
        ],
        "rollen_ausgeblendet": [_role(role, state.office) for role in state.hidden],
        "teams": [_squad(squad) for squad in state.squads],
        "vorlagen": [_template(template) for template in state.templates],
        "teamstart": _muster(state.muster, say) if state.muster else None,
        "personen": [_member(member, say) for member in state.members],
        "zustellen": _dispatch(state) if state.board else None,
        "schlange": queue_as_json(state.queue, say) if state.queue else None,
        "godot": [
            {"platz": number, "person": person}
            for number, person in enumerate(state.godot.seats, 1)
        ],
        "godot_schlange": _godot_queue(state),
        "renderplatz": state.renders,
        "team": _team(state, state.team, say, at) if state.team and state.founded else None,
        "regeldateien": _rule_files(state.team.rules) if state.team else None,
        "board": _tally(state.board, state.team, state.drift) if state.board else None,
        "verbrauch_heute": _known(state.spending.today.total if state.spending else None),
        "verbrauch": _spending(state.spending, say) if state.spending else None,
        "last": _load(state.load) if state.load else None,
        "commits_heute_team": _commits(state.team_commits),
        "gaeste": [_helper(helper, say) for helper in state.guests],
        "codex_heute": _codex(state.codex) if state.codex else None,
        "git": {
            "offen": state.git.open,
            "aenderung": state.git.sign,
            "verbunden": state.git.connected,
            "aufholen": [_turn(turn) for turn in state.catching_up],
        }
        if state.git
        else None,
    }


def _turn(turn: Turn) -> Json:
    return {
        "branch": turn.branch,
        "wer": turn.who,
        "stand": turn.stage.value,
        "grund": turn.hitch.value if turn.hitch else None,
        "karten": turn.waiting,
    }


def _role(role: RoleState, office: Office) -> Json:
    offer = role.offer
    return {
        "name": offer.role,
        "aufgabe": offer.does or None,
        "tisch": role.desk.value if role.desk else None,
        "ausstattung": role.outfit.value if role.outfit else None,
        "zuletzt": offer.held.isoformat() if offer.held else None,
        "prueft_mit": _checks_along(offer.role, office),
    }


def _checks_along(role: str, office: Office) -> str | None:
    """`None`: Der Tester prüft ohnehin zuerst."""
    if role.casefold() in TESTERS:
        return None
    if is_examiner(role):
        return "nie"
    return "nein" if office.dispatch.spares(role) else "ja"


def _squad(squad: Squad) -> Json:
    return {
        "name": squad.name,
        "mitglieder": [
            {
                "rolle": member.role,
                "mit": _choice(member.model) if member.model else None,
                "fortsetzen": member.resume,
                "auftrag": member.task,
            }
            for member in squad.members
        ],
    }


def _template(template: Template) -> Json:
    return {
        "name": template.name,
        "rolle": template.role,
        "mit": _choice(template.model),
        "auftrag": template.task,
    }


def _muster(muster: Muster, say: Say) -> Json:
    return {
        "name": muster.squad,
        "laeuft": muster.runs,
        "mitglieder": [
            {
                "rolle": each.role,
                "stand": each.turnout.value,
                "grund": say(each.why) if each.why else None,
                "neu_begonnen": each.fresh,
            }
            for each in muster.recruits
        ],
    }


def _member(member: Member, say: Say) -> Json:
    person = member.person
    assignment, context = member.assignment, person.context
    return {
        "id": person.id,
        "name": person.name,
        "rolle": person.role,
        "tisch": person.desk.value if person.desk else None,
        "zustand": person.condition.value,
        "steuerbar": person.steerable,
        "stumm": person.mute,
        "terminal": _terminal(person.terminal) if person.terminal else None,
        "markiert": bool(person.terminal and person.terminal.marked),
        "ohne_sitzung": bool(person.terminal and person.terminal.is_lost),
        "hold": person.pause.value if person.pause else None,
        "post": [_letter(letter, person.stuck) for letter in reversed(person.letters)],
        "rueckfrage": _inquiry(person.inquiry) if person.inquiry else None,
        "taetigkeit": person.activity.value,
        "satz": in_words(person.sentence, say),
        "seit": _time(person.since),
        "geantwortet": _time(person.answered) if person.answered else None,
        "entsorgt": _time(person.tidied) if person.tidied else None,
        "aufgabe": _assignment(assignment) if assignment else None,
        "fertig": [_assignment(done) for done in member.done],
        "nachrichten": [_message(message) for message in reversed(person.messages)],
        "zusammenfassungen": person.compactions,
        "last": _load_with_programs(member.load) if member.load else None,
        "modell": _used(person.model) if person.model else None,
        "kontext": _context(context) if context else None,
        "verbrauch_heute": _known(member.consumption),
        "commits_heute": _commits(member.commits),
        "uebergabe": _handover(member.handover) if member.handover else None,
        "abloesung": _relief(member.relief, say) if member.relief else None,
        "frisch": _freshness(member.freshness, say) if member.freshness else None,
        "heimweg": _homeward(member.homeward, say) if member.homeward else None,
        "ueberschneidungen": [_shared_work(shared, say) for shared in member.shared_work],
        "helfer": [_helper(helper, say) for helper in member.helpers],
        "naechste_karte": _next_card(member.next_card, member.comes_alone, member.held_up_by)
        if member.next_card
        else None,
        "wartet_auf_platz": _slot(member.waits) if member.waits else None,
        "zugestellt": _delivered(member.delivered) if member.delivered else None,
    }


def _dispatch(state: OfficeState) -> Json:
    chosen = state.office.dispatch
    return {
        "an": chosen.on,
        "zugleich": chosen.at_once,
        "woche": chosen.week,
        "halt": state.halt.value if state.halt else None,
        "unterwegs": [out.number for out in state.board.dispatch.out] if state.board else [],
        "pruefungen": [
            {
                "nummer": check.number,
                "stand": check.stage.value,
                "wer": list(check.names),
                "tester": check.by_tester,
                "tester_baute": check.tester_built,
                "beschaeftigt": check.busy,
            }
            for check in state.checks
        ],
        "verwaist": [
            {
                "nummer": orphan.number,
                "hatte": orphan.by.name,
                "an": [{"id": heir.id, "name": heir.name} for heir in orphan.heirs],
            }
            for orphan in state.orphans
        ],
    }


def _next_card(card: Ready, comes_alone: bool, held_up_by: int | None) -> Json:
    return {
        "nummer": card.number,
        "titel": card.title,
        "pruefen": card.checking,
        "von_selbst": comes_alone,
        "haelt_auf": held_up_by,
    }


def _delivered(out: Out) -> Json:
    return {"nummer": out.number, "seit": _time(out.since)}


def _helper(helper: Helper, say: Say) -> Json:
    return {
        "id": helper.id,
        "art": helper.kind.value,
        "name": helper.name,
        "auftrag": mended(helper.title),
        "stand": helper.stage.value,
        "taetigkeit": helper.does.value,
        "satz": in_words(helper.sentence, say),
        "seit": _time(helper.since),
        "beendet": _time(helper.ended) if helper.ended else None,
        "tokens": helper.tokens,
    }


def helper_as_json(helper: Helper, say: Say) -> Json:
    """Der Rest zu einem Helfer aus dem Stand, auf Abruf."""
    return _helper(helper, say) | {
        "ganzer_auftrag": mended(helper.task),
        "ergebnis": mended(helper.result),
        "modell": {"kennung": helper.model, "aufwand": helper.effort} if helper.model else None,
        "ordner": helper.folder,
    }


def _codex(use: CodexUse) -> Json:
    return {
        "auftraege": use.jobs,
        "eingabe": use.tokens.prompt - use.tokens.cached,
        "cache_lesen": use.tokens.cached,
        "ausgabe": use.tokens.output,
        "gesamt": use.tokens.total,
    }


def _terminal(terminal: Terminal) -> str:
    if terminal.visible is None:
        return "fehlt"
    return "sichtbar" if terminal.visible else "versteckt"


def _shared_work(shared: SharedWork, say: Say) -> Json:
    return {
        "mit": in_words(shared.other.name, say),
        "dateien": list(shared.files[:SHOWN]),
        "weitere": max(0, len(shared.files) - SHOWN),
    }


def _choice(choice: ModelChoice) -> Json:
    return {"modell": choice.model, "aufwand": choice.effort}


def _used(model: UsedModel) -> Json:
    return {"kennung": model.name, "aufwand": model.effort}


def _context(context: Context) -> Json:
    return {
        "tokens": context.tokens,
        "voll_bei": context.full_at,
        "cache_warm_bis": _time(context.warm_until) if context.warm_until else None,
    }


def _commits(commits: tuple[Commit, ...] | None) -> list[Json] | None:
    if commits is None:
        return None
    return [_commit(commit) for commit in commits]


def _commit(commit: Commit) -> Json:
    title, cut = _cut(commit.title)
    return {"id": commit.id, "titel": title, "gekuerzt": cut, "zeit": _time(commit.at)}


def _handover(handover: Handover) -> Json:
    return {
        "stand": handover.stand.value,
        "zeit": _time(handover.written) if handover.written else None,
        "commits_seitdem": handover.commits_since,
    }


def _relief(progress: Progress, say: Say) -> Json:
    return {
        "schritt": progress.stage.value,
        "seit": _time(progress.since),
        "fehlt": [say(each) for each in progress.missing],
        "hinweis": say(progress.hint) if progress.hint else None,
        "mit": _choice(progress.model),
    }


def _freshness(found: Freshness, say: Say) -> Json:
    return {
        "schritt": found.stage.value,
        "karte": found.card,
        "naechste": found.next,
        "fehlt": [say(each) for each in found.missing],
        "unklar": say(found.unclear) if found.unclear else None,
        "behalten": say(found.keep) if found.keep else None,
        "warum": say(found.why) if found.why else None,
        "zeit": _time(found.at) if found.at else None,
        "tokens": found.tokens,
        "davor": found.earlier,
    }


def _evening(evening: Evening) -> Json:
    return {
        "seit": _time(evening.begun),
        "nach_hause": evening.home,
        "vorbei": _time(evening.over) if evening.over else None,
        "meeting": {"stufe": evening.meeting.stage.value, "warum": evening.meeting.why or None}
        if evening.meeting
        else None,
    }


def _day_end(state: OfficeState, end: DayEnd) -> Json:
    """Alles darüber hat `/api/bueros/<id>/tagesabschluss`."""
    evening = state.office.evening
    here = [
        member.person.role
        for member in state.members
        if member.person.role and member.person.condition is not Condition.AWAY
    ]
    waits = evening is not None and evening.over is None
    coming = () if waits else to_resume(end, here)
    models = ((each, evening_model(each, state)) for each in coming)
    return {
        "tag": end.day.isoformat(),
        "fertig": end.complete,
        "weiter": [each.role for each in coming],
        "modelle": [
            {"person": step.person, "rolle": step.role, **_choice(model)}
            for step, model in models
            if model
        ],
    }


def _homeward(found: Homeward, say: Say) -> Json:
    return {
        "stufe": found.stage.value if found.stage else None,
        "fehlt": [say(each) for each in found.missing],
        "uebergabe": found.handed,
        "unklar": [say(each) for each in found.unclear],
        "haelt_auf": say(found.holds) if found.holds else None,
        "bis": _time(found.until) if found.until else None,
        "ueberfaellig": found.late,
        "von_hand": found.by_hand,
        "geht": found.leaving,
        "warum": say(found.failed) if found.failed else None,
    }


def _assignment(assignment: Assignment) -> Json:
    return {"nr": assignment.number, "titel": assignment.title}


def _letter(letter: Letter, stuck: Collection[str]) -> Json:
    text, cut = _cut(letter.text)
    return {
        "id": letter.id,
        "text": text,
        "gekuerzt": cut,
        "anhaenge": letter.enclosures,
        "geschrieben": _time(letter.written),
        "zugestellt": _time(letter.delivered) if letter.delivered else None,
        "ohne_zug": letter.id in stuck,
        "hinweis": letter.quiet,
    }


def _inquiry(inquiry: Inquiry) -> Json:
    return {
        "id": inquiry.id,
        "fragen": [
            {
                "frage": mended(question.text),
                "mehrere": question.multiple,
                "antworten": [
                    {"name": mended(option.label), "erklaerung": mended(option.description)}
                    for option in question.options
                ],
            }
            for question in inquiry.questions
        ],
    }


def _message(message: Message) -> Json:
    text, cut = _cut(message.text)
    return {
        "id": message.id,
        "zeit": _time(message.at),
        "von": message.sender,
        "an": message.recipient,
        "text": text,
        "gekuerzt": cut,
        "anhaenge": message.enclosures,
    }


def _percent(value: float) -> float:
    return round(value, 1)


def _load(load: Load) -> Json:
    return {
        "cpu": _percent(load.cpu),
        "ram_mb": load.ram_mb,
        "gpu": _percent(load.gpu),
        "vram_mb": load.vram_mb,
    }


def _load_with_programs(load: Load) -> Json:
    return _load(load) | {
        "programme": [
            {
                "name": program.name,
                "anzahl": program.count,
                "cpu": _percent(program.cpu),
                "ram_mb": program.ram_mb,
                "gpu": _percent(program.gpu),
                "vram_mb": program.vram_mb,
            }
            for program in load.programs
        ]
    }


def _named_load(row: NamedLoad) -> Json:
    return {"name": row.name, "sitzung": row.session} | _load_with_programs(row.load)


def _line(line: Line) -> Json:
    return {
        "programm": line.program,
        "plaetze": line.most,
        "belegt": line.taken,
        "warten": [{"person": each.person or None, **_slot(each)} for each in line.waiting],
    }


def _slot(waits: Slot) -> Json:
    return {"programm": waits.program, "rang": waits.rank, "anzahl": waits.count}


def _godot_queue(state: OfficeState) -> str | None:
    """Was das Schild am Testplatz sagt."""
    wanted = [
        each.waits.count for each in state.members if each.waits and same(each.waits.program, GODOT)
    ]
    if not wanted:
        return None
    return "beide_plaetze" if max(wanted) > 1 else "ein_platz"


def _machine(machine: Machine | None) -> Json | None:
    if machine is None:
        return None
    return {
        "cpu": _percent(machine.cpu),
        "ram_mb": machine.ram_mb,
        "ram_gesamt_mb": machine.ram_total_mb,
        "gpu": _percent(machine.gpu),
        "vram_mb": machine.vram_mb,
        "vram_gesamt_mb": machine.vram_total_mb,
    }


def _known(consumption: Consumption | None) -> Json | None:
    return _consumption(consumption) if consumption else None


def _consumption(consumption: Consumption) -> Json:
    return {
        "gewichtet": consumption.weighted,
        "antworten": consumption.answers,
        "eingabe": consumption.input,
        "cache_schreiben": consumption.cache_write,
        "cache_lesen": consumption.cache_read,
        "ausgabe": consumption.output,
        "neu_eingelesen": consumption.reread,
    }


FILES = 5
"""So viele Dateien nennt der Stand je Sitzung, die größten zuerst."""


def _spending(spending: SpendingState, say: Say) -> Json:
    nameless = say(sentence("numbers.nameless"))
    return {
        "heute": _span(spending.today),
        "seit_rueckblick": _span(spending.review) if spending.review else None,
        "sieben_tage": _span(spending.week),
        "unbekannte_modelle": [
            nameless if model == NAMELESS else model for model in spending.unknown_models
        ],
        "anfang": [_started(each) for each in spending.starts],
        "grundlast": [
            {
                "sitzung": each.session,
                "person": owner.person if owner else None,
                "name": owner.name if owner else None,
                "beginn": _time(each.at),
                "tokens": each.tokens,
            }
            for owner, each in spending.baselines
        ],
        "karten": [
            {
                "nummer": each.number,
                "titel": each.title,
                "person": owner.person if owner else None,
                "name": owner.name if owner else None,
                "abgegeben": _time(each.ended) if each.ended else None,
                "verbrauch": _known(spent),
            }
            for owner, each, spent in spending.cards
        ],
    }


def _started(started: Started) -> Json:
    owner, start = started.owner, started.start
    return {
        "person": owner.person,
        "name": owner.name,
        "rolle": owner.role,
        "grundlast": start.base,
        "gelesen": start.read,
        "fertig": start.done,
        "dateien": [{"name": file.name, "tokens": file.tokens} for file in start.files[:FILES]],
    }


def _span(span: SpanState) -> Json:
    return {
        "seit": _time(span.since),
        "personen": None
        if span.shares is None
        else [
            {
                "person": share.owner.person if share.owner else None,
                "name": share.owner.name if share.owner else None,
                "rolle": share.owner.role if share.owner else None,
                "verbrauch": _consumption(share.consumption),
            }
            for share in span.shares
        ],
    }


def _limits(limits: Limits | None) -> Json | None:
    if limits is None:
        return None
    return {
        "woche": _limit(limits.week),
        "fuenf_stunden": _limit(limits.five_hours),
        "stand": _time(limits.measured),
    }


def _limit(limit: Limit | None) -> Json | None:
    if limit is None:
        return None
    return {
        "prozent": _percent(limit.percent),
        "neu_um": _time(limit.resets_at),
        "je_stunde": None if limit.per_hour is None else round(limit.per_hour, 2),
        "aufgebraucht_um": _time(limit.used_up_at) if limit.used_up_at else None,
    }


def _team(state: OfficeState, team: Team, say: Say, at: datetime) -> Json:
    people = [member.person for member in state.members]

    def meant(who: str) -> str | None:
        person = responsible(who, state.office.id, people)
        return person.id if person else None

    return {
        "rueckblick": _review(team.review, meant) if team.review else None,
        "fertig_seit_rueckblick": team.done_since_review,
        "rueckblick_ab": state.office.due,
        "rollentabelle": team.table and _role_table(team, team.table),
        "meeting": _advice(state.office, team, say, at),
    }


def _rule_files(rules: OldRules) -> Json | None:
    """`null`, wenn dort nichts mehr zu holen ist."""
    if not rules.waiting:
        return None
    return {
        "dateien": list(dict.fromkeys(rules.waiting)),
        "neu": len(rules.waiting),
        "uebernommen_am": rules.taken and _time(rules.taken),
    }


def _role_table(team: Team, table: RoleTable) -> Json:
    return {
        "uebernommen_am": table.since and _time(table.since),
        "rollen": table.adopted,
        "ausgelassen": table.left_out,
        "anders": [{"name": job.role, "aufgabe": job.does or None} for job in table.news],
        # Nur dort steht vielleicht, wo sie liegen.
        "alte_uebergaben": bool(team.old_handovers),
    }


def _advice(office: Office, team: Team, say: Say, at: datetime) -> Json:
    found = advice(office.meetings, office.due, team, at)
    return {"rhythmus": office.meetings.value, "vorschlag": found.hold, "grund": say(found.why)}


def _tally(tally: Tally, team: Team | None, drift: Drift) -> Json:
    return {
        "fragen": tally.questions,
        **{column.value: tally.columns[column] for column in Column},
        "wieder_offen": tally.reopened,
        "neue_ideen": tally.ideas.count if tally.ideas else 0,
        "beitraege_offen": tally.observed.open,
        "beitraege": [{"nummer": number, "von": who} for number, who in tally.observed.latest],
        "regeln": len(in_force(tally.guidelines, tally.rules)),
        "regeln_offen": sum(each.is_open for each in tally.guidelines),
        "aenderung": tally.change,
        "meeting": tally.running_meeting
        and {
            "nummer": tally.running_meeting.number,
            "seit": _time(tally.running_meeting.begun),
        },
        "noch_in_dateien": still_in_files(team, tally.origins),
        "umgestellt": tally.known.before is not None,
        "nur_in_datei": drift.left,
        "datei_noch_alt": drift.pending,
    }


def _proposal(proposal: Proposal, say: Say) -> Json:
    return {
        "meeting": proposal.meeting,
        "was": proposal.change,
        "fuer": proposal.roles,
        "gemessen": say(proposal.measured) if proposal.measured else None,
        "entscheidet": BY_LEAD if proposal.by_lead else BY_USER,
    }


def _review(review: Review, meant: Callable[[str], str | None]) -> Json:
    return {
        "nummer": review.number,
        "datum": review.date,
        "aenderung": review.change,
        "vorschlag": review.proposal,
        "widersprueche": review.conflicts,
        "beitraege": [
            {
                "rolle": speech.role,
                "person": meant(speech.role),
                "art": speech.kind.value,
                "text": speech.text,
            }
            for speech in review.speeches
        ],
    }
