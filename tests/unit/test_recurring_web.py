"""Wiederkehrende Karten über echtes HTTP: wie die Ansicht sie benutzt, und wie das Büro sie mit
seinem eigenen Takt ans Board legt, ohne eine Sitzung zu starten oder jemandem zu schreiben."""

import logging
from collections.abc import Generator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.board.application.recurring import RecurringCards
from officorama.board.domain.card import Column
from officorama.board.domain.recurring import Every, Schedule, Wanted
from officorama.board.domain.refusals import BoardError
from officorama.shared.language import sentence
from tests.unit.test_board_web import Site
from tests.unit.test_dispatch_web import Harbour
from tests.unit.test_wire import differences, example

ROUTE = "/api/bueros/<id>/wiederkehrend"
CARD = {"titel": "Abhängigkeiten prüfen", "jeden": "woche", "tag": 1}
LONG_AGO = "2026-01-01T12:00:00+01:00"


def clicked(card: dict[str, Any]) -> dict[str, Any]:
    return {"seit": card["seit"], "fassung": card["fassung"]}


@pytest.fixture
def harbour(tmp_path: Path) -> Harbour:
    return Harbour(tmp_path)


@pytest.fixture
def site(harbour: Harbour) -> Generator[Site]:
    with harbour.open():
        yield Site(harbour.office.client, harbour.id)


def test_the_user_brings_one_all_the_way(site: Site) -> None:
    assert site.get("wiederkehrend") == {"karten": []}
    new = site.post("wiederkehrend", CARD)
    assert new.status_code == 201
    [card] = new.json()["karten"]
    assert (card["um"], card["angehalten"], card["offen"], card["karte"]) == (
        "08:00",
        False,
        False,
        None,
    )
    changed = {
        **CARD,
        "jeden": "tag",
        "tag": None,
        "um": "18:30",
        "rolle": "Spiel",
        **clicked(card),
    }
    [card] = site.post("wiederkehrend/1", changed).json()["karten"]
    assert [card[key] for key in ("jeden", "tag", "um", "rolle")] == ["tag", None, "18:30", "Spiel"]
    [card] = site.post("wiederkehrend/1/anhalten", {"an": True, **clicked(card)}).json()["karten"]
    assert (card["angehalten"], card["naechste"]) == (True, None)
    assert site.post("wiederkehrend/1/entfernen", clicked(card)).json() == {"karten": []}


def test_it_looks_like_the_example_in_the_spec(site: Site) -> None:
    site.post("wiederkehrend", {**CARD, "rolle": "Tester"})
    found = site.get("wiederkehrend")
    assert list(differences(example(ROUTE), found)) == []
    copied = [
        {key: value for key, value in each.items() if key != "offen"} for each in found["karten"]
    ]
    assert site.get("board/kopie?art=json")["wiederkehrend"] == copied


@pytest.mark.parametrize(
    ("path", "body", "status"),
    [
        ("", CARD, 409),
        ("", {**CARD, "titel": " "}, 422),
        ("", {**CARD, "tag": None}, 422),
        ("/1", {**CARD, "titel": "Neu", "seit": LONG_AGO, "fassung": 1}, 409),
        ("/9", {**CARD, "titel": "Neu", "seit": LONG_AGO, "fassung": 1}, 404),
        ("/1/anhalten", {"an": True, "seit": LONG_AGO, "fassung": 1}, 409),
        ("/1/entfernen", {"seit": LONG_AGO, "fassung": 1}, 409),
        ("/9/entfernen", {"seit": LONG_AGO, "fassung": 1}, 404),
    ],
)
def test_a_refusal_says_why(site: Site, path: str, body: object, status: int) -> None:
    site.post("wiederkehrend", CARD)
    refused = site.post(f"wiederkehrend{path}", body)
    assert refused.status_code == status, refused.text
    assert refused.json()["detail"].endswith(".")


@pytest.mark.parametrize("wrong", [{"um": "24:00"}, {"um": "8:00"}, {"jeden": "jahr"}])
def test_what_no_form_sends_is_refused(site: Site, wrong: dict[str, str]) -> None:
    assert site.post("wiederkehrend", {**CARD, **wrong}).status_code == 422


def overdue(harbour: Harbour) -> None:
    """Seit einer Woche eingetragen, also jetzt fällig."""
    now = harbour.board.recurring._now()  # pyright: ignore[reportPrivateUsage]
    store = harbour.board.recurring._store  # pyright: ignore[reportPrivateUsage]
    before = RecurringCards(store, lambda: now - timedelta(days=8))
    before.add(harbour.id, Wanted("Abhängigkeiten prüfen", Schedule(Every.WEEK, 1)))


def test_the_office_lays_it_and_starts_nothing(harbour: Harbour) -> None:
    overdue(harbour)
    with harbour.open():
        shown = harbour.until(lambda office: bool(office["board"]["als_naechstes"]))
        assert len(shown["personen"]) == 1, "wer da war, ist da, und niemand kommt dazu"
        # „Nächste Aufgabe von selbst“ ist aus: Niemand bekommt etwas geschrieben.
        assert harbour.post.boxes["k-a"].letters == ()
    [card] = harbour.board.look(harbour.id).contents.cards.values()
    assert (card.column, card.holder) == (Column.NEXT, None)


def test_a_board_that_is_busy_is_asked_again(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    overdue(harbour)
    lay, failed = RecurringCards.lay, list[str]()

    def busy_once(cards: RecurringCards, office: str) -> bool:
        if not failed:
            failed.append(office)
            raise BoardError(sentence("cards.file_unusable"))
        return lay(cards, office)

    monkeypatch.setattr(RecurringCards, "lay", busy_once)
    with caplog.at_level(logging.WARNING), harbour.open():
        harbour.until(lambda office: bool(office["board"]["als_naechstes"]))
    assert failed == [harbour.id]
    assert "nicht zu beschreiben" in caplog.text
