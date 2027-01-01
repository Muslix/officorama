"""Karten speichern, die für eine andere rücken."""

from collections.abc import Iterable
from dataclasses import replace

from officorama.board.domain.card import Card
from officorama.board.ports.store import Sheet


def save_row(sheet: Sheet, row: Iterable[Card]) -> None:
    """`row` kommt aus `placed`. Was `Sheet.laid_aside` nennt, sieht darin ausgeblendet aus und muss
    bleiben, wie es dalag: Sonst fände das Übernehmen es nicht wieder."""
    aside, left = sheet.laid_aside(), sheet.as_left().cards
    sheet.save_cards(
        replace(each, hidden=left[each.number].hidden) if each.number in aside else each
        for each in row
    )
