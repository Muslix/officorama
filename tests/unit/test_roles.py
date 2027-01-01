import pytest

from officorama.buero.domain.roles import (
    FIRST_SENTENCES,
    known_role,
    only_names_role,
    role_by_name,
    role_by_words,
)


@pytest.mark.parametrize(
    ("name", "role"),
    [
        ("Spiel", "Spiel"),
        ("  grafik ", "Grafik"),
        ("die Leitung", "Leitung"),
        ("Testerin", "Tester"),
        ("Prüfer", "Prüfer"),
        ("Leitung (Mein Spiel)", "Leitung"),  # so nennt das Büro seine Sitzungen
        ("Weiter am Spiel", None),
        ("Spielplatz", None),
        ("Spiel 2", None),
        ("Programmierung", None),  # Dafür muss die Rolle im Team stehen.
        ("Test (Vereinsseite)", None),
        ("Tests", None),
        ("Ideen (Mondhafen)", "Ideen"),
        ("Durchsicht", "Durchsicht"),
        ("die Auskunft", "Auskunft"),
        ("Ideen sammeln", None),
        ("a1b2c3d4", None),
        ("", None),
    ],
)
def test_the_whole_name_has_to_be_a_role(name: str, role: str | None) -> None:
    assert role_by_name(name) == role


@pytest.mark.parametrize(
    ("name", "role"),
    [
        ("Ton und Musik", "Ton und Musik"),
        ("ton  und musik (Vereinsseite)", "Ton und Musik"),
        ("Bau (Halle)", "Bau (Halle)"),
        ("Ton", None),
        ("Weiter am Ton und Musik", None),
        ("Spiel", "Spiel"),  # Die bekannten gibt es außerdem.
        ("test (Vereinsseite)", "Test"),
        ("Programmierung", None),
    ],
)
def test_the_roles_of_the_team_count_too(name: str, role: str | None) -> None:
    assert role_by_name(name, ["Ton und Musik", "Bau (Halle)", "Test"]) == role


@pytest.mark.parametrize(
    ("name", "role", "only"),
    [
        ("Spiel", "Spiel", True),
        ("Spiel (Mondhafen)", "Spiel", True),
        ("Spiel", None, True),
        ("Spiel", "Grafik", True),  # Auch eine fremde Rolle ist keine Aufgabe.
        ("ton  1", "Ton 1", True),
        ("Ton 1", None, False),
        ("Weiter am Spiel", "Spiel", False),
    ],
)
def test_a_name_may_say_nothing_but_the_role(name: str, role: str | None, only: bool) -> None:
    assert only_names_role(name, role) is only


@pytest.mark.parametrize(
    ("text", "role"),
    [
        ("Du bist die Leitung.", "Leitung"),
        ("Hallo! Du bist Grafik, lies zuerst die Übergabe.", "Grafik"),
        ("du bist der Tester", "Tester"),
        ("Du  bist\nIndustrie", "Industrie"),
        ("Du bist **Performance**.", "Performance"),
        ("Du bist „Spiel“ und baust das Tor", "Spiel"),
        ("Du bist **die Leitung**.", "Leitung"),
        ("Du bist „die Leitung“ und planst", "Leitung"),
        ("Du bist die **Leitung**", "Leitung"),
        ("Du bist _die Leitung_ heute", "Leitung"),
        ("Du bist „Gestaltung“. Lies zuerst docs/team/ABLAUF.md.", None),
        ("Du bist die Testerin", "Tester"),
        ("Du bist Test", None),
        ("Du bist Testfahrer", None),
        ("Du bist Grafik_2", None),
        ("Du bist die Prüferin in diesem Team", "Prüfer"),
        ("Du bist nicht die Leitung", None),
        ("Bist du die Leitung?", None),
        ("Du bist Spielentwickler", None),
        ("Du bist Spiel-Tester", None),
        ("Du bist schnell", None),
        ("Bau ein Tor", None),
    ],
)
def test_the_user_says_who_somebody_is(text: str, role: str | None) -> None:
    assert role_by_words([text]) == role


def test_what_a_team_calls_a_role_counts_only_there() -> None:
    said = ["Du bist „Gestaltung“. Lies zuerst docs/team/ABLAUF.md."]
    assert role_by_words(said, ["Leitung", "Gestaltung"]) == "Gestaltung"
    assert role_by_words(said, ["Leitung", "Test"]) is None


def test_only_the_first_sentences_count() -> None:
    before = "Lies das. " * (FIRST_SENTENCES - 1)
    assert role_by_words([before + "Du bist Grafik."]) == "Grafik"
    assert role_by_words([before, "Du bist Grafik."]) == "Grafik"
    assert role_by_words([before + "Und das. Du bist Grafik."]) is None
    assert role_by_words([]) is None


def test_a_role_the_user_makes_up_stays_as_written() -> None:
    assert (known_role(" grafik "), known_role("Ton  und Musik")) == ("Grafik", "Ton und Musik")
