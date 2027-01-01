"""Was eine laufende Sitzung von einer geänderten Rolle erfährt (docs/spec.md, Abschnitt 10)."""

from collections.abc import Sequence

from officorama.board.domain.roster import BoardRole, Roster, changes_between
from officorama.shared.language import Language, Sentence, sentence, speaking
from officorama.steuerung.domain.post import without_password


def words_for(role: str | None, before: Roster, after: Roster, language: Language) -> str:
    """Für jemanden, der jetzt `role` hat, in der Sprache des Büros; leer, wenn es ihn nicht
    betrifft. Eine neue Aufgabe geht nur den an, der die Rolle hat."""
    rows: list[Sentence] = []
    for was, now in changes_between(before, after):
        if now.name == role:
            rows += _own(was, now)
        elif was is None:
            rows.append(
                sentence("role_news.new", role=now.name, does=now.does)
                if now.does
                else sentence("role_news.new_only", role=now.name)
            )
        elif was.name != now.name:
            rows.append(sentence("role_news.other_name", before=was.name, role=now.name))
    return without_password("\n".join(map(speaking(language), rows)))


def _own(was: BoardRole | None, now: BoardRole) -> Sequence[Sentence]:
    if was is None:
        return ()  # Mit ihr arbeitet sie schon.
    found: list[Sentence] = []
    if was.name != now.name:
        found.append(sentence("role_news.your_name", before=was.name, role=now.name))
    if was.does != now.does:
        found.append(sentence("role_news.your_task", does=now.does))
    return found
