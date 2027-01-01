"""Aus den Knöpfen und dem Feld im Büro wird die Antwort, wie Claude Code sie erwartet."""

import pytest

from officorama.steuerung.domain.inquiry import Option, Question, Reply, UnfitReplyError, answers

COLOUR = Question("Rot oder weiß?", options=(Option("Rot"), Option("Weiß")))
LAMPS = Question("Wohin?", options=(Option("Tür"), Option("Treppe"), Option("Dach")), multiple=True)


def test_every_question_gets_its_answer() -> None:
    given = answers([COLOUR, LAMPS], [Reply((1,)), Reply((2, 0, 2), "und in den Garten")])
    assert given == {"Rot oder weiß?": "Weiß", "Wohin?": "Tür, Dach, und in den Garten"}
    assert answers([COLOUR], [Reply(text="Gestreift")]) == {"Rot oder weiß?": "Gestreift"}


@pytest.mark.parametrize(
    "replies",
    [
        [],
        [Reply((0,))],
        [Reply((0,)), Reply((0,)), Reply((0,))],
        [Reply((0,)), Reply()],
        [Reply((2,)), Reply((0,))],
        [Reply((-1,)), Reply((0,))],
        [Reply((0, 1)), Reply((0,))],
        [Reply((0,), "oder doch blau"), Reply((0,))],
    ],
    ids=["keine", "eine fehlt", "zu viele", "leer", "gibt es nicht", "negativ", "zwei", "beides"],
)
def test_half_an_answer_is_none(replies: list[Reply]) -> None:
    with pytest.raises(UnfitReplyError):
        answers([COLOUR, LAMPS], replies)
