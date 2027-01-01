"""Was aus `RUECKBLICK.md` und `PRUEFUNG.md` aufs Board kommt (docs/spec.md, Abschnitt 7.1)."""

from dataclasses import replace

from officorama.board.domain.former import FiledRound, same_words
from officorama.board.domain.reforms import Filed
from officorama.shared.language import Language
from officorama.team.domain.team import Former, Round

_WORDS = {
    Language.GERMAN: ("Lief gut", "Lief schlecht"),  # kein Text: in der Sprache der Datei.
    Language.ENGLISH: ("Went well", "Went badly"),
}


def filed_changes(former: Former) -> tuple[Filed, ...]:
    """Die Zeilen aus `PRUEFUNG.md`, dazu die Beschlüsse, die nur im Rückblick so stehen. Nennt eine
    Zeile keine Runde, verrät sie ihr Wortlaut."""
    rows = [
        Filed(row.round, row.change, row.measure, row.before, row.after, row.verdict)
        for row in former.checks
    ]
    for each in former.rounds:
        same = [row for row in rows if same_words(row.change, each.change)]
        if not each.change or any(row.round == each.number for row in same):
            continue
        unnumbered = next((row for row in same if row.round is None), None)
        if unnumbered is None:
            rows.append(Filed(each.number, each.change))
        else:
            rows[rows.index(unnumbered)] = replace(unnumbered, round=each.number)
    return tuple(rows)


def filed_rounds(former: Former) -> tuple[FiledRound, ...]:
    return tuple(
        FiledRound(each.number, each.held, in_short(each), each.change) for each in former.rounds
    )


def in_short(each: Round) -> str:
    """Was gut und was schlecht lief, in einem Absatz."""
    said = zip(_WORDS[each.language], (each.good, each.bad), strict=True)
    parts = [f"{title}: {_ended(' '.join(text.split()))}" for title, text in said if text.strip()]
    return " ".join(parts)


def _ended(text: str) -> str:
    return text if text.endswith((".", "!", "?", "…")) else f"{text}."
