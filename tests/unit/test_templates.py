"""Eigene Vorlagen für den ersten Auftrag: was gespeichert wird und was nicht."""

from collections.abc import Callable
from dataclasses import replace

import pytest

from officorama.buero.domain.templates import (
    LONGEST_NAME,
    MOST_TEMPLATES,
    Template,
    TemplateRefusedError,
    fitting,
    kept,
    legible,
    with_role_names,
    without,
)
from officorama.steuerung.domain.models import ModelChoice
from officorama.steuerung.domain.post import LONGEST_TEXT
from tests.unit.language import german

SONNET = ModelChoice("sonnet", "medium")
NIGHT = Template("Nachts prüfen", "Tester", SONNET, "Spiel eine Nacht durch.")
ART = Template("Bilder ansehen", "Grafik", SONNET, "Sieh dir alle Bilder an.")


def refused(step: Callable[[], object]) -> str:
    with pytest.raises(TemplateRefusedError) as caught:
        step()
    return german(caught.value.why)


def test_a_template_is_added_changed_in_its_place_and_removed() -> None:
    both = kept(kept((), NIGHT), ART)
    assert both == (NIGHT, ART)
    renamed = replace(NIGHT, name="Bei Nacht prüfen", task="Spiel zwei Nächte durch.")
    assert kept(both, renamed, "Nachts prüfen") == (renamed, ART)
    assert without(both, "Nachts prüfen") == (ART,)
    assert without(both, "Gibt es nicht") == both


def test_name_role_and_task_are_tidied_but_the_task_keeps_its_lines() -> None:
    task = '\n  Prüf "alles":\n\n- Tür & Tor\n- 100 % 🚀  \n'
    [template] = kept((), Template("  Nachts \n prüfen\u202e ", " Tester ", SONNET, task))
    assert (template.name, template.role) == ("Nachts prüfen", "Tester")
    assert template.task == 'Prüf "alles":\n\n- Tür & Tor\n- 100 % 🚀'


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"name": " \n "}, "Name"),
        ({"name": "x" * (LONGEST_NAME + 1)}, str(LONGEST_NAME)),
        ({"role": "Ton & del"}, "Rolle"),
        ({"task": " \n "}, "Auftrag"),
        ({"task": "x" * (LONGEST_TEXT + 1)}, "Auftrag"),
    ],
)
def test_what_nobody_could_start_with_is_not_saved(change: dict[str, str], why: str) -> None:
    text = refused(lambda: kept((), replace(NIGHT, **change)))
    assert why in text
    assert text.endswith(".")


def test_no_template_replaces_another_by_accident() -> None:
    both = (NIGHT, ART)
    assert "nachts PRÜFEN" in refused(lambda: kept(both, replace(ART, name="nachts PRÜFEN")))
    taken = replace(ART, name="Nachts prüfen")
    assert "Nachts prüfen" in refused(lambda: kept(both, taken, "Bilder ansehen"))
    # Groß und klein in ihrem eigenen Namen darf sie ändern.
    [first, _] = kept(both, replace(NIGHT, name="nachts prüfen"), "Nachts prüfen")
    assert first.name == "nachts prüfen"
    assert "Weg" in refused(lambda: kept(both, NIGHT, "Weg"))


def test_there_is_an_end_to_the_row() -> None:
    full = tuple(replace(NIGHT, name=f"Nacht {number}") for number in range(MOST_TEMPLATES))
    assert str(MOST_TEMPLATES) in refused(lambda: kept(full, NIGHT))
    assert kept(full, NIGHT, "Nacht 3")[3] == NIGHT


def test_a_first_task_may_be_as_long_as_a_message() -> None:
    assert fitting(" \n ") == ""
    assert fitting(f" {'x' * LONGEST_TEXT} ") == "x" * LONGEST_TEXT
    assert "Auftrag" in refused(lambda: fitting("x" * (LONGEST_TEXT + 1)))
    # Gezählt wird wie im Browser: Dieses Zeichen zählt dort doppelt.
    refused(lambda: fitting("🚀" * (LONGEST_TEXT // 2 + 1)))


def test_from_a_file_comes_only_what_makes_sense() -> None:
    twice, nameless = replace(ART, name="nachts prüfen"), replace(ART, name="")
    assert legible([NIGHT, twice, nameless, ART]) == (NIGHT, ART)


def test_a_template_follows_its_renamed_role() -> None:
    called = {"Tester": "Probe"}
    renamed = with_role_names((NIGHT, ART), lambda role: called.get(role, role))
    assert [each.role for each in renamed] == ["Probe", "Grafik"]
