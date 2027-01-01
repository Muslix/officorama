"""Ohne Suchindex, solange das schnell genug ist (docs/adr/0076-suche-am-board.md)."""

from datetime import timedelta
from pathlib import Path
from statistics import median
from time import perf_counter

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.domain.actors import USER
from officorama.board.domain.card import Card, Column, Texts
from officorama.board.domain.history import Entry, What
from tests.unit.boards import GAME, NOON, Clock

CARDS = 1000
COMMENTS = 6
SENTENCE = "Der Greifer hält die Kiste auch beim Drehen, siehe `game/hafen/kran.gd` ab Zeile 40. "


def fill(store: BoardFile) -> None:
    """Je Karte rund 2.000 Zeichen Beschreibung und sechs Kommentare mit je 500."""
    with store.changing("hafen") as sheet:
        sheet.save_cards(
            Card(
                number,
                Texts(
                    f"Karte über den Kran {number}",
                    SENTENCE * 24,
                    SENTENCE * 2,
                    ("game/hafen/kran.gd", f"tests/test_{number}.gd"),
                    benefit=SENTENCE,
                    first_step=SENTENCE,
                ),
                column=Column.DONE,
                place=number,
            )
            for number in range(1, CARDS + 1)
        )
        for number in range(1, CARDS + 1):
            at = NOON + timedelta(minutes=number)
            sheet.add(Entry(number, at, USER, What.CREATED))
            for turn in range(COMMENTS):
                text = SENTENCE * 6 + f"Runde {turn}"
                sheet.add(Entry(number, at, GAME, What.COMMENTED, text))
            sheet.add(Entry(number, at, GAME, What.HANDED_OVER, SENTENCE * 10))


def test_a_board_with_a_thousand_cards_answers_at_once(tmp_path: Path) -> None:
    store = BoardFile(tmp_path)
    fill(store)
    board = Board(store, Clock())
    took: dict[str, float] = {}
    # Auf jeder Karte, auf einer, auf keiner, und ein Buchstabe, der überall tausendmal steht.
    for words, count in {"greifer runde": 1000, "test_777.gd": 1, "möwe": 0, "e": 1000}.items():
        times: list[float] = []
        for _ in range(7):
            start = perf_counter()
            found = board.search("hafen", words)
            times.append((perf_counter() - start) * 1000)
            assert len(found) == count
        took[words] = median(times)
    print("\n" + ", ".join(f"„{words}“ {time:.0f} ms" for words, time in took.items()))
    # Der Wert für den Alltag ist 100 ms. Hier arbeiten andere Tests daneben.
    assert max(took.values()) < 500
