"""Was in `AUFGABEN.md` noch darauf wartet, dass der Nutzer es aufs Board holt
(docs/spec.md, Abschnitt 3.13)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache

from officorama.board.domain.tally import Known, Tally
from officorama.buero.domain.moving import shortened
from officorama.buero.domain.returning import stamp_of
from officorama.team.domain.inventory import Asked, Listed, Stock, placed_lines, take_stock
from officorama.team.domain.markdown import plain, words
from officorama.team.domain.tasks import without_reopened

_NO_TIME = datetime.min.replace(tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class Drift:
    left: int = 0
    """So viele Aufgaben, Ideen und Fragen stehen nur dort: Übernommen hat sie noch niemand."""
    pending: bool = False
    """Übernommen ist sie, aber im Projekt liegt sie noch wie zuvor."""


NONE = Drift()


def drift(board: Tally, sheet: str) -> Drift:
    return _drift(board.known, sheet)


@lru_cache(maxsize=32)
def _drift(known: Known, sheet: str) -> Drift:
    if not sheet:
        return NONE
    stamp = stamp_of(sheet)
    if known.before is None:
        issued = stamp is not None and not known.returned
        return Drift(left=len(only_in_file(take_stock(sheet, _NO_TIME), known, issued=issued)))
    # Bis die Leitung sie ersetzt, liegt noch die Datei von vor dem Übernehmen da, oder eine ältere
    # Version hat sie danach ausgegeben.
    issued = stamp not in (None, *map(stamp_of, known.filed))
    return Drift(pending=issued or _still_there(known, sheet))


def _still_there(known: Known, sheet: str) -> bool:
    """Ob in der Datei noch etwas steht, das jetzt am Board hängt."""
    moved = {*placed_lines(known.before or "")} - {*placed_lines(known.rest)}
    return not moved.isdisjoint(placed_lines(sheet))


def only_in_file(stock: Stock, known: Known, *, issued: bool) -> tuple[Listed | Asked, ...]:
    """Was weder am Board hängt noch beim Übernehmen dorthin kam. `issued`: Das Büro hat die Datei
    selbst ausgegeben, dann kann auch Ausgeblendetes darin stehen."""
    titles = known.titles | known.hidden if issued else known.titles
    # „Wieder offen“ liest das Büro in einer Tabelle nicht als Teil des Titels.
    names = {_name(each) for title in titles for each in (title, without_reopened(title))}
    arrived = _names_in(known.before or "")

    def is_alone(each: Listed | Asked) -> bool:
        title = _title(each)
        on_board = not names.isdisjoint((_name(title), _name(shortened(title))))
        return not on_board and _name(title) not in arrived

    return tuple(each for each in (*stock.listed, *stock.asked) if is_alone(each))


@lru_cache(maxsize=32)
def _names_in(sheet: str) -> frozenset[tuple[str, ...]]:
    stock = take_stock(sheet, _NO_TIME)
    return frozenset(_name(_title(each)) for each in (*stock.listed, *stock.asked))


def _title(each: Listed | Asked) -> str:
    return each.task.title if isinstance(each, Listed) else each.question.text


def _name(title: str) -> tuple[str, ...]:
    return words(plain(title)) or (title,)
