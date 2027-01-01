"""Was der Nutzer am Board sucht (docs/adr/0076-suche-am-board.md)."""

from collections import defaultdict
from collections.abc import Sequence

from officorama.board.domain.history import Entry, What
from officorama.board.domain.searching import Hit, hit, wanted
from officorama.board.ports.store import Reader


def search_cards(store: Reader, office: str, words: str) -> Sequence[Hit]:
    """Jede Karte einmal, nach ihrer Nummer, ohne die ausgeblendeten."""
    looked_for = wanted(words)
    if not looked_for:
        return ()
    with store.reading(office) as sheet:
        cards = sheet.contents().cards
        said = sheet.every((What.COMMENTED, What.HANDED_OVER))
    entries: defaultdict[int, list[Entry]] = defaultdict(list)
    # Wie an der Karte: Was aus einer Sicherung kam, ist älter als seine Zeile.
    for entry in sorted(said, key=lambda entry: entry.at):
        entries[entry.number].append(entry)
    found = (
        hit(card, entries.get(number, ()), looked_for)
        for number, card in cards.items()
        if not card.hidden
    )
    return tuple(each for each in found if each)
