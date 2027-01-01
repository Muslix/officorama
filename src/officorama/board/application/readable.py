"""Ein Board als Markdown, zum Lesen ohne das Büro."""

import re
from collections.abc import Iterator, Mapping, Sequence

from officorama.board.application.kinds import KINDS
from officorama.board.application.observing import voices_of
from officorama.board.domain.actors import Actor
from officorama.board.domain.card import Card, Column, Contents, Priority, Question, called
from officorama.board.domain.commission import Commission, Progress, Stage, progress_of
from officorama.board.domain.guidelines import Guideline, Listed, in_force
from officorama.board.domain.history import Entry, What
from officorama.board.domain.insight import Insight
from officorama.board.domain.observations import Observation
from officorama.board.domain.recurring import Every, Recurring
from officorama.board.domain.roster import BoardRole, Roster
from officorama.board.domain.rules import EFFORTS, TITLES, named_needs, waits_for
from officorama.board.ports.store import Reader
from officorama.shared.language import Say, Sentence, in_words, sentence

_MARKS = re.compile(r"([\\`*_\[\]<>])")
_PRIORITIES = {
    Priority.URGENT: sentence("copy.urgent"),
    Priority.HIGH: sentence("copy.high"),
    Priority.LOW: sentence("copy.low"),
}
"""„Normal“ steht nicht dabei."""

_WEEKDAYS = tuple(
    sentence(key)
    for key in (
        "weekday.monday",
        "weekday.tuesday",
        "weekday.wednesday",
        "weekday.thursday",
        "weekday.friday",
        "weekday.saturday",
        "weekday.sunday",
    )
)
_HEADS = {What.COMMENTED: "copy.comment", What.HANDED_OVER: "copy.handover"}


def as_markdown(store: Reader, office: str, name: str, say: Say) -> str:
    """Ohne Ausgeblendetes. Derselbe Stand ergibt immer denselben Text: Er nennt keine Uhrzeit, zu
    der er entstand, sonst wäre die Kopie im Projekt ständig neu."""
    with store.reading(office) as sheet:
        contents = sheet.contents()
        comments = {
            number: [each for each in sheet.entries(number) if each.what in _HEADS]
            for number, card in contents.cards.items()
            if not card.hidden
        }
        observations, roster = sheet.observations(), sheet.roster()
        guidelines, recurring = sheet.guidelines(), sheet.recurring()
        commissions = sheet.commissions()
        listed = in_force(guidelines, sheet.reforms())
    parts = [
        "# " + say(sentence("copy.title", name=_plain(name))),
        *_commissions(commissions, contents, say),
        *_questions(contents, say),
        *_columns(contents, comments, say),
        *_roles(roster, say),
        *_guidelines(listed, [each for each in guidelines if each.is_open], say),
        *_recurring(recurring, say),
        *_observations(observations, say),
        *_knowledge(contents, observations, say),
    ]
    return "\n\n".join(parts) + "\n"


def _commissions(commissions: Sequence[Commission], contents: Contents, say: Say) -> Iterator[str]:
    shown = [progress_of(each, contents) for each in commissions if not each.hidden]
    if shown:
        yield "## " + say(sentence("copy.commissions"))
    for each in shown:
        day = f"{each.commission.at.astimezone():%Y-%m-%d}"
        yield "### " + say(sentence("copy.commission", number=str(each.commission.number), day=day))
        yield _facts(_about_commission(each, say))
        yield from _quoted(each.commission.text)


def _about_commission(progress: Progress, say: Say) -> Iterator[str]:
    if progress.stage is Stage.NEW:
        yield say(sentence("copy.commission_new"))
        return
    yield say(sentence("copy.commission_done", done=progress.done, all=len(progress.cards)))
    if progress.commission.split is None:
        yield say(sentence("copy.commission_open"))
    if progress.cards:
        numbers = ", ".join(str(card.number) for card in progress.cards)
        yield say(sentence("copy.commission_cards", numbers=numbers))


def _questions(contents: Contents, say: Say) -> Iterator[str]:
    shown = [question for question in contents.questions.values() if not question.hidden]
    # Die offenen zuerst.
    shown.sort(key=lambda question: (question.answer is not None, question.number))
    if shown:
        yield "## " + say(sentence("copy.questions"))
    for question in shown:
        yield f"### {called(question)} · {_plain(question.text)}"
        yield _facts(_about_question(question, say))
        yield from _quoted(question.background)
        yield from _media(question.files, say)


def _about_question(question: Question, say: Say) -> Iterator[str]:
    yield say(sentence("copy.asked_by", name=_who(question.asked_by)))
    if question.card is not None:
        yield say(sentence("copy.about_card", number=str(question.card)))
    if question.answer is None:
        for answer in question.answers:
            best = answer == question.recommendation
            text = _plain(answer)
            yield say(sentence("copy.recommended", answer=text)) if best else text
    else:
        yield say(sentence("copy.answer", answer=_plain(" ".join(question.answer.split()))))


def _columns(
    contents: Contents, comments: Mapping[int, Sequence[Entry]], say: Say
) -> Iterator[str]:
    for column in Column:
        cards = [
            card for card in contents.cards.values() if card.column is column and not card.hidden
        ]
        yield f"## {say(TITLES[column])}"
        if not cards:
            yield say(sentence("copy.nothing"))
        for card in sorted(cards, key=lambda card: card.place):
            yield f"### {called(card)} · {_plain(card.texts.title)}"
            if facts := _facts(_about_card(card, contents, say)):
                yield facts
            for key, text in (
                ("copy.benefit", card.texts.benefit),
                ("copy.first_step", card.texts.first_step),
            ):
                if text:
                    yield say(sentence(key))
                    yield from _quoted(text)
            yield from _quoted(card.texts.description)
            if card.texts.done_when:
                yield say(sentence("copy.done_when"))
                yield from _quoted(card.texts.done_when)
            for comment in comments[card.number]:
                day = f"{comment.at.astimezone():%Y-%m-%d}"
                yield say(sentence(_HEADS[comment.what], name=_who(comment.who), day=day))
                yield from _quoted(comment.text)
                yield from _media(comment.files, say)


def _about_card(card: Card, contents: Contents, say: Say) -> Iterator[str]:
    if card.priority in _PRIORITIES:
        yield say(_PRIORITIES[card.priority])
    if card.meant_for:
        yield say(sentence("copy.meant_for", name=_plain(card.meant_for.name)))
    if card.holder:
        yield say(sentence("copy.holder", name=_who(card.holder)))
    if waiting := waits_for(card, contents):
        yield say(sentence("copy.waits", numbers=named_needs(card, waiting, contents)))
    if card.reopened:
        yield say(sentence("copy.reopened", count=card.reopened))
    if card.texts.effort:
        yield say(sentence("copy.effort", effort=EFFORTS[card.texts.effort]))
    if card.texts.files:
        files = ", ".join(map(_plain, card.texts.files))
        yield say(sentence("copy.files", files=files))


def _roles(roster: Roster, say: Say) -> Iterator[str]:
    if roster:
        yield "## " + say(sentence("copy.roles"))
        yield _facts(_about_role(each, say) for each in roster)


def _about_role(role: BoardRole, say: Say) -> str:
    text = f"**{_plain(role.name)}**"
    if role.does:
        text += f": {_plain(' '.join(role.does.split()))}"
    if role.earlier:
        names = ", ".join(map(_plain, role.earlier))
        earlier = say(sentence("copy.role_earlier", names=names))
        text += f" ({earlier})"
    return text


def _guidelines(listed: Sequence[Listed], waiting: Sequence[Guideline], say: Say) -> Iterator[str]:
    if listed or waiting:
        yield "## " + say(sentence("copy.guidelines"))
    for each in listed:
        source = each.source
        by_user = isinstance(source, Guideline)
        key = "copy.guideline" if by_user else "copy.guideline_met"
        # Ohne Beginn ist nur, was aus einer Datei kam, und das ist nie eine Regel.
        since = f"{source.since.astimezone():%Y-%m-%d}" if source.since else ""
        yield from _guideline(each.text, each.roles, sentence(key, day=since), say)
    for each in waiting:
        day = f"{each.since.astimezone():%Y-%m-%d}"
        who = sentence("copy.guideline_waits", name=_who(each.by), day=day)
        yield from _guideline(each.text, each.roles, who, say)


def _guideline(text: str, roles: Sequence[str], source: Sentence, say: Say) -> Iterator[str]:
    whom = sentence("copy.meant_for", name=_plain(", ".join(roles)))
    yield _facts(iter([say(whom) if roles else say(sentence("copy.for_all")), say(source)]))
    yield from _quoted(text)


def _recurring(recurring: Sequence[Recurring], say: Say) -> Iterator[str]:
    if recurring:
        yield "## " + say(sentence("copy.recurring"))
        yield _facts(_about_recurring(each, say) for each in recurring)


def _about_recurring(each: Recurring, say: Say) -> str:
    wanted, schedule = each.wanted, each.wanted.schedule
    at = schedule.at.isoformat("minutes")
    match schedule.every:
        case Every.DAY:
            rhythm = sentence("copy.every_day", time=at)
        case Every.WEEK:
            rhythm = sentence("copy.every_week", day=_WEEKDAYS[schedule.day - 1], time=at)
        case _:
            rhythm = sentence("copy.every_month", day=str(schedule.day), time=at)
    facts = [say(rhythm)]
    if wanted.role:
        facts.append(say(sentence("copy.meant_for", name=_plain(wanted.role))))
    if each.paused:
        facts.append(say(sentence("copy.paused")))
    return f"**{_plain(wanted.title)}**: {'. '.join(facts)}"


def _observations(observations: Sequence[Observation], say: Say) -> Iterator[str]:
    """Nur was noch offen ist. Alles andere steht im Wissen oder ist erledigt."""
    shown = [each for each in observations if each.is_open]
    if shown:
        yield "## " + say(sentence("copy.observed"))
    for each in shown:
        day = f"{each.at.astimezone():%Y-%m-%d}"
        yield "### " + say(sentence("copy.observed_by", name=_who(each.by), day=day))
        if facts := _facts(_about_observation(each, say)):
            yield facts
        yield from _quoted(each.text)


def _about_observation(observation: Observation, say: Say) -> Iterator[str]:
    if observation.roles:
        yield say(sentence("copy.meant_for", name=_plain(", ".join(observation.roles))))
    yield from _voices([each.by for each in observation.voices], say)
    if observation.proof:
        yield say(sentence("copy.proof", text=_plain(" ".join(observation.proof.split()))))


def _voices(voices: Sequence[Actor], say: Say) -> Iterator[str]:
    if voices:
        who = ", ".join(in_words(_who(each), say) for each in voices)
        yield say(sentence("copy.voices", who=who))


def _knowledge(contents: Contents, observations: Sequence[Observation], say: Say) -> Iterator[str]:
    """Was gilt zuerst, das Neueste oben."""
    shown = [insight for insight in contents.insights.values() if not insight.hidden]
    shown.sort(key=lambda insight: (insight.outdated, -insight.number))
    if shown:
        yield "## " + say(sentence("copy.knowledge"))
    for insight in shown:
        yield f"### {insight.number} · {_plain(insight.title)}"
        yield _facts(_about_insight(insight, observations, say))
        yield from _quoted(insight.text)


def _about_insight(
    insight: Insight, observations: Sequence[Observation], say: Say
) -> Iterator[str]:
    kind, day = say(KINDS[insight.kind]), f"{insight.at.astimezone():%Y-%m-%d}"
    yield say(sentence("copy.insight", kind=kind, name=_who(insight.by), day=day))
    if insight.replaced_by is not None:
        yield say(sentence("copy.replaced", number=str(insight.replaced_by)))
    elif insight.outdated:
        yield say(sentence("copy.outdated"))
    elif insight.proposed:
        yield say(sentence("copy.proposed"))
    yield from _voices(list(voices_of(insight, observations)), say)
    if insight.roles:
        yield say(sentence("copy.meant_for", name=_plain(", ".join(insight.roles))))
    if insight.reason:
        yield say(sentence("copy.reason", text=_plain(" ".join(insight.reason.split()))))
    if insight.proof:
        yield say(sentence("copy.proof", text=_plain(" ".join(insight.proof.split()))))


def _who(actor: Actor) -> Sentence | str:
    return sentence("cards.the_user") if actor.is_user else _plain(actor.name)


def _facts(lines: Iterator[str]) -> str:
    return "\n".join(f"- {line}" for line in lines)


def _quoted(text: str) -> Iterator[str]:
    """Als Zitat: Eine Überschrift darin gehört dann zur Karte und nicht zum Board."""
    if text:
        yield "\n".join(f"> {line}".rstrip() for line in text.split("\n"))


def _media(files: Sequence[str], say: Say) -> Iterator[str]:
    if files:
        yield say(sentence("copy.files", files=", ".join(map(_plain, files))))


def _plain(text: str) -> str:
    """In einer Zeile bedeutet kein Zeichen etwas."""
    return _MARKS.sub(r"\\\1", text)
