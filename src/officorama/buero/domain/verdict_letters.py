"""Was in der Nachricht mit den Urteilen aus der Mediathek steht (docs/spec.md, 3.11).

Der Nutzer schreibt hier einer Sitzung, also in der Sprache des Büros (ADR 0061).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from officorama.mediathek.domain.details import Made
from officorama.mediathek.domain.verdicts import Opinion, Verdict
from officorama.shared.language import Say, Sentence, sentence
from officorama.steuerung.domain.enclosures import MOST
from officorama.steuerung.domain.post import LONGEST_TEXT, text_length

_LONGEST_PATH = 300
_SHORT_COMMIT = 8


@dataclass(frozen=True, slots=True)
class Judgement:
    entry: str
    """Kennung des Eintrags."""
    name: str
    path: str
    files: int
    """So viele Dateien gehören dazu."""
    made: Made | None
    uncommitted: bool
    verdict: Verdict
    spot: str = ""
    """Name der Datei, auf der die Stelle liegt."""

    @property
    def picture(self) -> bytes:
        return self.verdict.spot.picture if self.verdict.spot else b""


@dataclass(frozen=True, slots=True)
class Parcel:
    text: str
    judgements: tuple[Judgement, ...]

    @property
    def pictures(self) -> tuple[tuple[str, bytes], ...]:
        """In der Reihenfolge, in der die Nachricht sie nennt."""
        return tuple(("stelle.png", each.picture) for each in self.judgements if each.picture)


def parcels(judgements: Iterable[Judgement], say: Say, *, to_lead: bool) -> list[Parcel]:
    """So wenige Nachrichten wie möglich: Jede kommt ganz an und hat höchstens `MOST` Anhänge."""
    packed: list[Parcel] = []
    together: list[Judgement] = []
    for each in judgements:
        more = [*together, each]
        pictures = sum(1 for judgement in more if judgement.picture)
        fits = pictures <= MOST and text_length(letter(more, say, to_lead=to_lead)) <= LONGEST_TEXT
        if together and not fits:
            packed.append(_parcel(together, say, to_lead=to_lead))
            more = [each]
        together = more
    if together:
        packed.append(_parcel(together, say, to_lead=to_lead))
    return packed


def _parcel(judgements: Sequence[Judgement], say: Say, *, to_lead: bool) -> Parcel:
    return Parcel(letter(judgements, say, to_lead=to_lead), tuple(judgements))


def letter(
    judgements: Sequence[Judgement], say: Say, *, to_lead: bool, attached: bool = True
) -> str:
    """`attached`: Die Ausschnitte hängen an. Fügt der Nutzer den Text selbst ein, gibt es keine."""
    lines = [say(sentence("to_session.verdicts")), ""]
    enclosure = 0
    for each in judgements:
        if attached and each.picture:
            enclosure += 1
            lines += _lines(each, enclosure, say)
        else:
            lines += _lines(each, None, say)
    closing = "to_session.verdicts_lead" if to_lead else "to_session.verdicts_maker"
    return "\n".join((*lines, "", say(sentence(closing))))


def _lines(judgement: Judgement, enclosure: int | None, say: Say) -> Iterable[str]:
    verdict = judgement.verdict
    liked = verdict.opinion is Opinion.LIKED
    says = "to_session.verdict_liked" if liked else "to_session.verdict_change"
    yield f"- {say(sentence(says, name=_short(judgement.name)))}"
    if verdict.words:
        yield f"  {' '.join(verdict.words.split())}"
    if spot := verdict.spot:
        where = {"x": str(spot.x), "y": str(spot.y), "file": _short(judgement.spot)}
        seen = sentence("to_session.verdict_spot", **where)
        if enclosure:
            seen = sentence("to_session.verdict_spot_attached", **where, number=str(enclosure))
        yield f"  {say(seen)}"
    path, others = _short(judgement.path), judgement.files - 1
    file = sentence("to_session.verdict_file", path=path)
    if others:
        file = sentence("to_session.verdict_files", path=path, others=str(others))
    yield f"  {say(file)}"
    state = sentence("to_session.verdict_state", state=_state(judgement))
    yield f"  {say(state)}"


def _state(judgement: Judgement) -> Sentence:
    made, changed = judgement.made, judgement.uncommitted
    if made is None:
        # Ohne Git oder außerhalb des Projekts weiß das Büro es nicht.
        return sentence(
            "to_session.verdict_uncommitted" if changed else "to_session.verdict_unknown"
        )
    key = "to_session.verdict_commit_changed" if changed else "to_session.verdict_commit"
    return sentence(key, commit=made.commit[:_SHORT_COMMIT], title=_short(made.title))


def _short(text: str) -> str:
    """Aus einer Datei oder einem Commit: eine Zeile, und nie so lang, dass sie den Rest
    verdrängt."""
    line = " ".join(text.split())
    return line if len(line) <= _LONGEST_PATH else f"…{line[1 - _LONGEST_PATH :]}"
