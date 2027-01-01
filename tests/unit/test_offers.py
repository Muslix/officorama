"""Mit welchen Rollen startet ein Büro jemanden?"""

from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.buero.domain.crew import Change, OfficeRoles
from officorama.buero.domain.offers import Crew, Offer, crew_of, crews_of
from officorama.buero.domain.readings import Office
from officorama.buero.domain.roles import ROLES, TEAM_ROLES, role_by_name, role_by_words
from officorama.shared.language import Language
from officorama.team.domain.founding import MOST_ROLES, Kind, roles_from, suggested
from officorama.team.domain.team import Job, Team

HARBOUR = Office("hafen", "Hafen", "D:\\Hafen")


def team(*jobs: tuple[str, str]) -> Team:
    return Team(jobs=tuple(Job(*job) for job in jobs))


def crew(
    roles: OfficeRoles | None, team: Team | None, language: Language = Language.GERMAN
) -> Crew:
    return crew_of(replace(HARBOUR, roles=roles or OfficeRoles(), language=language), team)


def offered(team: Team | None) -> tuple[Offer, ...]:
    return crew(None, team).offers()


SUGGESTED = [(language, kind) for language in Language for kind in Kind]


@pytest.mark.parametrize(
    "nobody", [None, Team(), team(("", "")), team(("Ton & Licht", "macht Krach"), ("a|b", ""))]
)
@pytest.mark.parametrize(("language", "kind"), SUGGESTED)
def test_without_a_role_that_may_be_it_offers_what_the_founding_suggests(
    language: Language, kind: Kind, nobody: Team | None
) -> None:
    roles = suggested(language)[kind]
    found = crew_of(replace(HARBOUR, proposed=roles, roles=OfficeRoles(language=language)), nobody)
    assert [offer.role for offer in found.offers()] == list(roles)
    assert found.seated() == ()  # Noch gehört keiner ein Tisch.


@pytest.mark.parametrize(
    ("language", "roles"),
    [
        (Language.GERMAN, ["Leitung", "Programmierung", "Test", "Prüfer"]),
        (Language.ENGLISH, ["Lead", "Programming", "Test", "Examiner"]),
    ],
)
def test_before_the_office_has_looked_it_offers_what_fits_everywhere(
    language: Language, roles: list[str]
) -> None:
    assert [offer.role for offer in crew(OfficeRoles(language=language), None).offers()] == roles


WEBSITE = suggested(Language.GERMAN)[Kind.SOFTWARE]


@pytest.mark.parametrize("role", ["Industrie", "Performance", "Tester", "Recherche"])
def test_who_already_works_with_a_role_that_is_not_offered_keeps_it(role: str) -> None:
    found = crew_of(replace(HARBOUR, proposed=WEBSITE), None)
    assert role not in [offer.role for offer in found.offers()]
    assert [offer.role for offer in found.offers({role, "Leitung"})] == [*WEBSITE, role]
    assert role_by_name("Industrie (Hafen)", found.names) == "Industrie"
    assert role_by_words(["Du bist der Tester."], found.names) == "Tester"


def test_a_role_with_another_name_here_is_not_there_twice() -> None:
    found = crew_of(replace(HARBOUR, proposed=WEBSITE), None)
    for role in ("Lead", "Regatten", "Ideen"):  # Die Vorlagen bringen ihre selbst mit.
        assert found.including([role]) == found


def test_an_office_with_its_own_roles_gets_none_on_top() -> None:
    """Wer sein Team selbst eingerichtet hat, behält genau dieses."""
    own = team(("Leitung", ""), ("Industrie", ""))
    for office, table in (
        (replace(HARBOUR, proposed=WEBSITE), own),
        (replace(HARBOUR, proposed=WEBSITE, roles=OfficeRoles(own=own.jobs, adopted=True)), None),
    ):
        found = crew_of(office, table)
        assert [offer.role for offer in found.offers({"Performance"})] == ["Leitung", "Industrie"]


def test_a_role_hidden_before_it_was_offered_no_more_stays_hidden() -> None:
    roles = OfficeRoles(hidden=("Industrie",))
    found = crew_of(replace(HARBOUR, proposed=WEBSITE, roles=roles), None)
    assert "Industrie" not in [offer.role for offer in found.including(["Industrie"]).offers()]
    assert "Industrie" in [offer.role for offer in found.offers({"Industrie"})]


def test_the_roles_come_from_the_table_in_its_order() -> None:
    found = offered(team(("Prüfer", "misst"), ("Ton  und Musik", "macht Krach"), ("Spiel", "")))
    assert found == (
        Offer("Prüfer", "misst"),
        Offer("Ton und Musik", "macht Krach"),
        Offer("Spiel"),
    )


def test_a_known_role_is_known_however_it_is_written() -> None:
    found = offered(team(("Spiel (Godot)", "baut"), ("die Leitung", ""), ("SPIEL", "zweimal")))
    assert found == (Offer("Spiel", "baut"), Offer("Leitung"))


def test_a_file_cannot_fill_the_screen() -> None:
    many = team(*((f"Rolle {number}", "") for number in range(MOST_ROLES + 5)))
    assert [offer.role for offer in offered(many)] == [f"Rolle {n}" for n in range(MOST_ROLES)]


def test_what_team_founding_suggests_is_offered_as_it_is() -> None:
    roles = suggested(Language.GERMAN)[Kind.SOFTWARE]
    assert set(TEAM_ROLES) < set(roles)
    assert [offer.role for offer in offered(team(*((r, "") for r in roles)))] == list(roles)


def test_only_known_roles_have_desks_but_every_office_has_names() -> None:
    offices = (Office("hafen", "Hafen", "D:\\Hafen"), Office("neu", "Neu", "D:\\Neu"))
    crews = crews_of(offices, {"hafen": team(("Ton", "")), "zu": team()})
    assert {office: crew.names for office, crew in crews.items()} == {
        "hafen": {"Ton": "Ton"},
        "neu": {role: role for role in ("Leitung", "Programmierung", "Test", "Prüfer")},
    }
    assert {office: crew.seated() for office, crew in crews.items()} == {
        "hafen": ("Ton",),
        "neu": (),
    }
    assert crew(None, team()).seated() == ()  # Die Datei steht da, nennt aber keine.


def test_a_hidden_role_has_no_desk_unless_somebody_has_it() -> None:
    found = crew(OfficeRoles(own=(Job("Leitung", ""), Job("Ton", "")), hidden=("Ton",)), None)
    assert (found.seated(), found.seated({"Ton"})) == (("Leitung",), ("Leitung", "Ton"))


@given(st.lists(st.text(max_size=50), max_size=20))
def test_whatever_the_file_says_only_checked_roles_are_offered(names: list[str]) -> None:
    offers = [offer.role for offer in offered(team(*((name, "") for name in names)))]
    assert 0 < len(offers) <= MOST_ROLES
    assert all(role in ROLES or roles_from([role]) == (role,) for role in offers)


def test_who_has_a_renamed_role_keeps_it_while_the_team_does_not_name_it() -> None:
    roles = OfficeRoles(changed=(Change("Spiel", "Bau", ""), Change("Bau", "Werft", "")))
    gone = crew(roles, None)
    assert gone.names_for("Werft")["Spiel"] == gone.names_for("Werft")["Bau"] == "Werft"
    # Wer erst jetzt kommt, ist, was seine Sitzung sagt.
    for role in (None, "Grafik"):
        assert gone.names_for(role).get("Spiel", "Spiel") == "Spiel"
    # Steht „Spiel“ wieder in der Datei, ist damit auch „Spiel“ gemeint.
    settled = OfficeRoles(own=(Job("Spiel", ""),), changed=roles.changed, adopted=True)
    assert crew(settled, None).names_for("Werft")["Spiel"] == "Spiel"


ENGLISH = Language.ENGLISH
OPENED_IN_ENGLISH = OfficeRoles(language=ENGLISH)
WITHOUT_A_LEAD = team(("Backend", ""), ("Frontend", ""))


@pytest.mark.parametrize("words", ["You are the lead.", "Du bist die Leitung."])
def test_an_english_office_knows_the_lead_even_if_its_file_names_none(words: str) -> None:
    names = crew(OPENED_IN_ENGLISH, WITHOUT_A_LEAD, ENGLISH).names
    assert role_by_words([words], names) == "Lead"
    assert role_by_name("Game (Harbour)", names) == "Game"
    # In einem deutschen bleibt es, wie es war.
    assert crew(None, WITHOUT_A_LEAD).names == {"Backend": "Backend", "Frontend": "Frontend"}


@pytest.mark.parametrize(
    ("mine", "words"), [("Leitung", "You are the lead."), ("lead", "Du bist die Leitung.")]
)
def test_the_name_in_the_file_wins_over_the_usual_one(mine: str, words: str) -> None:
    names = crew(OPENED_IN_ENGLISH, team((mine, ""), ("review", "")), ENGLISH).names
    assert role_by_words([words], names) == mine
    assert role_by_name("Review", names) == "review"


def test_an_office_that_was_always_english_calls_its_guests_in_english() -> None:
    names = crew(OPENED_IN_ENGLISH, WITHOUT_A_LEAD, ENGLISH).names
    assert [role_by_name(name, names) for name in ("Ideen", "Durchsicht")] == ["Ideas", "Review"]


def test_after_switching_to_english_nobody_is_called_differently() -> None:
    """Das Büro ist deutsch eröffnet, erst danach schreibt es Englisch."""
    before, after = (crew(None, WITHOUT_A_LEAD, language).names for language in Language)
    for name in (*ROLES, "Ideen", "Durchsicht", "Auskunft"):
        assert role_by_name(f"{name} (Hafen)", before) == name
        assert role_by_name(f"{name} (Hafen)", after) == name
    assert role_by_words(["You are the lead."], after) == "Leitung"


@pytest.mark.parametrize("guest", ["Ideas", "Review", "Guide"])
def test_what_a_template_starts_is_known_by_its_name_in_either_language(guest: str) -> None:
    switched = crew(None, WITHOUT_A_LEAD, ENGLISH).names
    back = crew(OPENED_IN_ENGLISH, WITHOUT_A_LEAD).names
    assert role_by_name(guest, switched) == role_by_name(guest, back) == guest
    assert role_by_name(guest, crew(None, WITHOUT_A_LEAD).names) is None


def test_an_old_name_still_means_the_role_of_today() -> None:
    roles = OfficeRoles(changed=(Change("Spiel", "Bau", ""),))
    names = crew(roles, team(("Bau", "")), ENGLISH).names
    assert (names["Spiel"], role_by_name("Game", names)) == ("Bau", "Spiel")
