"""Die Arbeitsregeln als JSON, genau im Aufbau von docs/spec.md, Abschnitt 5."""

import json
from collections.abc import Iterable, Mapping, Sequence

from officorama.board.application.guiding import REASON, ROLES, STEP, TEXT, Rulebook
from officorama.board.application.principles import told
from officorama.board.domain.actors import Actor
from officorama.board.domain.guidelines import Guideline, Listed
from officorama.board.domain.history import Entry
from officorama.board.domain.roster import Roster
from officorama.board.domain.rule import Standing
from officorama.buero.adapters.wire_board import Json, actor_as_json, time_as_json
from officorama.shared.language import Say


def rulebook_as_json(book: Rulebook, roster: Roster, say: Say) -> Json:
    return {
        **_sorted(book),
        "zu_viel_fuer": [each.name for each in roster if _overfull(book, each.name, say)],
    }


def rules_as_json(book: Rulebook, history: Mapping[int, Sequence[Entry]]) -> list[Json]:
    """Alle hintereinander, je mit Verlauf. Bei einer aus einem Meeting ist er leer: Was mit ihr
    geschah, steht bei ihrer Messung."""
    stories = {f"r{number}": story_as_json(entries) for number, entries in history.items()}
    return [
        each | {"verlauf": stories.get(str(each["id"]), [])}
        for some in _sorted(book).values()
        for each in some
    ]


def _sorted(book: Rulebook) -> dict[str, list[Json]]:
    gone = [each for each in book.guidelines if each.standing not in _ALIVE]
    gone.sort(key=lambda each: each.decided.at if each.decided else each.since, reverse=True)
    return {
        "regeln": [_listed(each) for each in book.listed],
        "vorschlaege": [_guideline(each) for each in book.guidelines if each.is_open],
        "frueher": [_guideline(each) for each in gone],
    }


_ALIVE = (Standing.VALID, Standing.PROPOSED)


def _overfull(book: Rulebook, role: str, say: Say) -> bool:
    """Ob nicht alle in den Einstieg dieser Rolle passen."""
    rules = book.for_(Actor("", "", role))
    return len(told(rules, say).read) < len(rules)


def _listed(each: Listed) -> Json:
    source = each.source
    if isinstance(source, Guideline):
        return _guideline(source)
    rule = source.rule
    return {
        "id": each.id,
        "nummer": source.number,
        "text": each.text,
        "fuer": each.roles,
        "von": actor_as_json(source.by),
        "seit": source.since and time_as_json(source.since),
        "stand": rule and rule.standing.value,
        "meeting": rule and rule.meeting,
        "fassung": None,
        "entschieden": None,
    }


def _guideline(each: Guideline) -> Json:
    decided = each.decided
    return {
        "id": f"r{each.number}",
        "nummer": each.number,
        "text": each.text,
        "fuer": each.roles,
        "von": actor_as_json(each.by),
        "seit": time_as_json(each.since),
        "stand": each.standing.value,
        "meeting": None,
        "fassung": each.version,
        "entschieden": decided and {"zeit": time_as_json(decided.at), "grund": decided.reason},
    }


def story_as_json(entries: Iterable[Entry]) -> list[Json]:
    return [_entry(each) for each in entries]


def _entry(entry: Entry) -> Json:
    before = entry.before
    return {
        "zeit": time_as_json(entry.at),
        "wer": actor_as_json(entry.who),
        "schritt": before[STEP],
        "vorher": {"text": before[TEXT], "fuer": json.loads(before[ROLES])}
        if TEXT in before
        else None,
        "grund": before.get(REASON, ""),
    }
