"""Genannte Bilder, Filme und Klänge als JSON (docs/spec.md, Abschnitt 5). Den Pfad bekommt die
Seite nur so, wie er schon im Text steht."""

from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime

from officorama.buero.application.exhibiting import Exhibiting, Mentions
from officorama.mediathek.application.naming import Exhibit, Look, Standing
from officorama.mediathek.domain.media import kind_of
from officorama.shared.texts import mended

type Json = dict[str, object]
type Shown = Callable[[Iterable[str], Sequence[str], datetime | None], list[Json]]
"""Texte, ausdrücklich genannte Dateien und wann das geschrieben wurde."""

SLACK = 2_000_000_000
"""Nanosekunden. So grob merkt sich manches Dateisystem, wann eine Datei entstand."""


def shown_by(look: Look | None) -> Shown:
    def shown(texts: Iterable[str], given: Sequence[str], at: datetime | None) -> list[Json]:
        return [_exhibit(each, at) for each in look.exhibits(texts, given)] if look else []

    return shown


def looking(exhibiting: Exhibiting | None, office: str) -> Shown:
    """Sieht auf der Platte nach, also nur aus einem eigenen Thread."""
    return shown_by(exhibiting.look(office) if exhibiting else None)


def _exhibit(exhibit: Exhibit, at: datetime | None) -> Json:
    file = exhibit.file
    since = None if at is None else int(at.timestamp() * 1_000_000_000) + SLACK
    return {
        "id": file.id,
        "name": mended(file.name),
        "art": kind_of(file.path),
        "geaendert": _changed(file.changed_ns),
        "geschrieben": list(exhibit.written),
        "neuer": since is not None and not exhibit.gone and file.changed_ns > since,
        "fehlt": exhibit.gone,
    }


def standing_as_json(standing: Standing) -> Json:
    return {
        "eintrag": standing.entry,
        "aufnehmen": standing.can_join,
        "geaendert": _changed(standing.file.changed_ns),
    }


def mentions_as_json(mentions: Mentions) -> Json:
    return {
        "karten": [{"nummer": card.number, "titel": card.texts.title} for card in mentions.cards],
        "fragen": [
            {"nummer": each.number, "frage": each.text, "karte": each.card}
            for each in mentions.questions
        ],
    }


def _changed(nanoseconds: int) -> str:
    """Wie in der Mediathek, aber auf die Mikrosekunde: Daran erkennt der Browser eine neue
    Fassung."""
    return datetime.fromtimestamp(nanoseconds / 1_000_000_000, UTC).isoformat()
