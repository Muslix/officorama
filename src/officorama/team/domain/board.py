"""`BRETT.md`: Zettel mit Techniken, die anderen helfen."""

from officorama.team.domain.markdown import content, rows, says_nothing
from officorama.team.domain.team import Note


def read_board(text: str) -> tuple[Note, ...]:
    return tuple(
        Note(
            date=row.text("Datum"),
            author=row.text("Von"),  # kein Text: Spalten in `BRETT.md`, wie alle hier.
            technique=technique,
            evidence=row.text("Beleg"),  # kein Text: ebenso.
            audience=row.text("Für wen"),  # kein Text: ebenso.
        )
        for row in rows(content(text))
        if not says_nothing(technique := row.text("Technik"))
    )
