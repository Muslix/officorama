"""Die Suche des Nutzers am Board: was sie findet und welche Stelle sie nennt."""

from pathlib import Path

import pytest

from officorama.board.domain.actors import USER
from officorama.board.domain.card import Card, Column, Texts
from officorama.board.domain.rules import Draft
from officorama.board.domain.searching import AFTER, BEFORE, Field, Place, excerpt, hit, wanted
from tests.unit.boards import ART, FOR_GAME, GAME, NOBODY, Desk, moved_out


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


def full(desk: Desk) -> int:
    """Eine Karte, an der in jedem Feld etwas anderes steht."""
    texts = Texts(
        "Der Kran hält",
        "Er ruft `bremse()` auf.\n\nDann fällt sie.",
        "50 Kisten liegen",
        ("game/hafen/kran.gd", "tests/probe.gd"),
        benefit="Weniger Ärger",
        first_step="Zuerst messen",
    )
    number = desk.board.create(desk.office, Draft(texts, Column.NEXT, meant_for=FOR_GAME), USER)
    desk.board.move(desk.office, number, Column.RUNNING, GAME)
    desk.board.comment(desk.office, number, "Es fällt die dritte Kiste.", ART)
    desk.board.comment(desk.office, number, "Ich baue ihn um.", GAME)
    desk.board.hand_over(desk.office, number, "Es fehlt der Greifer.", GAME)
    return number


def found(desk: Desk, words: str) -> dict[int, list[Place]]:
    return {each.number: list(each.places) for each in desk.board.search(desk.office, words)}


@pytest.mark.parametrize(
    ("words", "place"),
    [
        ("KISTEN liegen", Place(Field.DONE_WHEN, "50 Kisten liegen")),
        ("bremse()", Place(Field.DESCRIPTION, "Er ruft `bremse()` auf. Dann fällt sie.")),
        ("hafen/KRAN.gd", Place(Field.FILES, "game/hafen/kran.gd")),
        ("ärger", Place(Field.BENEFIT, "Weniger Ärger")),
        ("messen", Place(Field.FIRST_STEP, "Zuerst messen")),
        ("greifer", Place(Field.HANDOVER, "Es fehlt der Greifer.", GAME)),
        ("dritte kiste", Place(Field.COMMENT, "Es fällt die dritte Kiste.", ART, 0)),
        ("umbau baue", None),
        ("baue", Place(Field.COMMENT, "Ich baue ihn um.", GAME, 1)),
    ],
)
def test_every_field_is_found_and_named(desk: Desk, words: str, place: Place | None) -> None:
    number = full(desk)
    desk.add("Etwas anderes")
    assert found(desk, words) == ({number: [place]} if place else {})


def test_what_the_card_shows_needs_no_place(desk: Desk) -> None:
    number = full(desk)
    assert found(desk, "kran HÄLT") == {number: []}
    assert found(desk, f"{number} kran") == {number: []}


def test_words_in_different_fields_and_one_word_in_several(desk: Desk) -> None:
    number = full(desk)
    [both] = found(desk, "bremse() greifer").values()
    assert [place.field for place in both] == [Field.DESCRIPTION, Field.HANDOVER]
    # „fällt“ steht in der Beschreibung und in einem Kommentar: eine Karte, eine Stelle.
    assert [place.field for place in found(desk, "fällt")[number]] == [Field.DESCRIPTION]
    # Der Kommentar hat beide Wörter, also genügt er.
    assert [place.field for place in found(desk, "fällt dritte")[number]] == [Field.COMMENT]
    assert found(desk, "bremse() möwe") == {}


def test_percent_and_underscore_mean_themselves(desk: Desk) -> None:
    percent, underscore, neither = desk.add("a"), desk.add("b"), desk.add("c")
    desk.board.comment(desk.office, percent, "Zu 90% fertig", GAME)
    desk.board.comment(desk.office, underscore, "Siehe alt_neu", GAME)
    desk.board.comment(desk.office, neither, "Zu 905 fertig, altXneu", GAME)
    assert list(found(desk, "90%")) == [percent]
    assert list(found(desk, "%")) == [percent]
    assert list(found(desk, "alt_neu")) == [underscore]
    assert list(found(desk, "_")) == [underscore]


def test_a_piece_of_a_commit_or_file_in_an_older_comment(desk: Desk) -> None:
    number = desk.add()
    first = "Behoben mit 71cb61c0de, Bild kranhaus_probe2_nah.png"
    desk.board.comment(desk.office, number, first, GAME)
    for turn in range(3):
        desk.board.comment(desk.office, number, f"Runde {turn}", ART)
    for words in ("71cb61c", "kranhaus_probe2"):
        assert found(desk, words) == {number: [Place(Field.COMMENT, first, GAME, 0)]}
    # Von mehreren Kommentaren zählt der neueste.
    assert found(desk, "runde") == {number: [Place(Field.COMMENT, "Runde 2", ART, 3)]}


def test_only_the_handover_that_counts(desk: Desk) -> None:
    number = full(desk)
    desk.board.hand_over(desk.office, number, "Alles fertig.", GAME)
    assert found(desk, "greifer") == {}
    assert found(desk, "alles") == {number: [Place(Field.HANDOVER, "Alles fertig.", GAME)]}
    # Eine ohne Karte steht an keiner.
    desk.board.hand_over(desk.office, None, "Halde aufgeräumt", NOBODY)
    assert found(desk, "halde") == {}


def test_a_number_with_and_without_a_hash(desk: Desk) -> None:
    for _ in range(12):
        desk.add()
    desk.board.comment(desk.office, 3, "Wie bei Karte 12", GAME)
    assert list(found(desk, "12")) == list(found(desk, "#12")) == [3, 12]
    assert found(desk, "#kran") == {}
    assert wanted(" #12  Kran KRAN 12 ") == ("12", "kran")


def test_hidden_cards_stay_hidden_and_nothing_finds_nothing(desk: Desk) -> None:
    number = full(desk)
    assert found(desk, "  ") == {}
    desk.board.hide_card(desk.office, number, USER, hidden=True)
    assert found(desk, "greifer") == {}
    desk.board.hide_card(desk.office, number, USER, hidden=False)
    assert list(found(desk, "greifer")) == [number]
    moved_out(desk.folder)
    assert found(desk, "greifer") == {}


def test_two_offices_never_mix(tmp_path: Path) -> None:
    harbour, club = Desk(tmp_path), Desk(tmp_path, "verein")
    full(harbour)
    number = club.add("Fest")
    club.board.comment("verein", number, "Der Greifer kommt auch", ART)
    assert [place.field for place in found(harbour, "greifer")[1]] == [Field.HANDOVER]
    assert [place.field for place in found(club, "greifer")[1]] == [Field.COMMENT]
    assert club.board.search("unbekannt", "greifer") == ()


def test_an_excerpt_is_short_and_shows_the_words() -> None:
    filler = "Wort " * 40
    said = excerpt(f"{filler}die dritte Kiste\nfällt {filler}", ("dritte", "kiste"))
    assert said.startswith("… Wort Wort")
    assert said.endswith("Wort …")
    assert "die dritte Kiste fällt" in said
    assert len(said) <= BEFORE + AFTER + 4
    # Wo beide beieinanderstehen, nicht, wo zuerst eines steht.
    assert "dritte Kiste" in excerpt(f"Kiste {filler} dritte Kiste", ("dritte", "kiste"))


def test_words_far_apart_in_one_field_get_an_excerpt_each(desk: Desk) -> None:
    far = "Er ruft bremse() auf. " + "Wort " * 80 + "Es fehlt der Greifer."
    number = desk.add("Kran")
    desk.board.comment(desk.office, number, far, GAME)
    first, second = found(desk, "greifer bremse()")[number]
    assert (first.field, first.comment, second.comment) == (Field.COMMENT, 0, 0)
    assert first.excerpt.startswith("Er ruft bremse() auf. Wort")
    assert second.excerpt.endswith("Wort Es fehlt der Greifer.")
    # Zeigt ein anderer Kommentar beide auf einmal, genügt der.
    desk.board.comment(desk.office, number, "Der Greifer ruft bremse() auf.", ART)
    desk.board.comment(desk.office, number, far, GAME)
    assert [place.comment for place in found(desk, "greifer bremse()")[number]] == [1]
    # Zeigt keiner mehr als der andere, ist es der erste.
    everywhere = Card(1, Texts("Kran", far, far, benefit=far, first_step=far))
    hits = hit(everywhere, (), ("greifer", "bremse()"))
    assert hits
    assert [place.field for place in hits.places] == [Field.DONE_WHEN, Field.DONE_WHEN]


@pytest.mark.parametrize("gap", range(AFTER - 16, AFTER + 4))
@pytest.mark.parametrize("end", ["kiste", "kistenlager", "kiste."])
def test_every_word_searched_for_is_to_be_seen(gap: int, end: str) -> None:
    """Auch wenn das zweite genau dort endet, wo der Ausschnitt abgeschnitten wird."""
    text = f"{'vorn ' * 20}nebel {'x' * gap} {end} {'danach ' * 20}"
    card = Card(1, Texts("Kran", text))
    hits = hit(card, (), ("nebel", "kiste"))
    assert hits
    shown = [place.excerpt for place in hits.places]
    assert all(any(word in each for each in shown) for word in ("nebel", "kiste"))
    # Stehen beide nah genug beieinander, reicht einer.
    assert len(shown) == (1 if len("nebel ") + gap + len(" kiste") <= AFTER else 2)


def test_an_excerpt_of_one_endless_word() -> None:
    path = "a" * 100 + "/kran.gd/" + "b" * 100
    said = excerpt(path, ("kran.gd",))
    assert "kran.gd" in said
    assert (said[:3], said[-2:]) == ("… a", " …")
    long = "x" * 150
    assert excerpt(f"vorn {long} hinten", (long,)) == f"vorn {long} …"


def test_letters_that_grow_when_small_do_not_shift_the_excerpt() -> None:
    card = Card(1, Texts("Kran", "İ" * 60 + " hier steht Nebel " + "danach " * 20))
    found = hit(card, (), ("nebel",))
    assert found
    assert "hier steht Nebel danach" in found.places[0].excerpt
    # „Σ“ ist am Ende eines Worts klein ein anderer Buchstabe, hier aber derselbe.
    for word in ("ΟΔΟΣ", "οδος", "οδοσ"):
        assert hit(Card(1, Texts("Kran", "İ\nΟΔΟΣ")), (), wanted(word))
        assert hit(Card(1, Texts("Kran", "Zur ΟΔΟΣ")), (), wanted(word))
