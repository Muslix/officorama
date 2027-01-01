"""Rollen dazunehmen, ändern, ausblenden, zurückholen: was dabei immer gelten muss."""

from collections.abc import Callable
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.buero.domain.crew import Added, Change, OfficeRoles
from officorama.buero.domain.models import OfficeModels
from officorama.buero.domain.offers import Crew, crew_of
from officorama.buero.domain.offices import with_model, with_outfit
from officorama.buero.domain.outfits import Outfit, outfit_of
from officorama.buero.domain.readings import Office
from officorama.buero.domain.recasting import (
    CrewRefusedError,
    as_roster,
    taken_over,
    with_change,
    with_checking,
    with_founded,
    with_role,
    with_role_back,
    with_roster,
    with_rows,
    without_role,
)
from officorama.buero.domain.slimming import OfficeSlim
from officorama.buero.domain.squads import Squad, SquadMember
from officorama.buero.domain.templates import Template
from officorama.steuerung.domain.models import PRESET, ModelChoice
from officorama.steuerung.domain.slim import Extra, Kind
from officorama.team.domain.founding import MOST_ROLES, RolesRefusedError
from officorama.team.domain.team import Job, Role, Team
from tests.unit.language import german

GAME = ("Leitung", "Spiel", "Grafik", "Test", "Prüfer")
EMPTY = Office("hafen", "Hafen", "D:\\Hafen", proposed=GAME)
SONNET, HAIKU = ModelChoice("sonnet", "medium"), ModelChoice("haiku", "low")


def filed(*names: str) -> Team:
    """Ein Team mit `ABLAUF.md`; jede Rolle macht, wie sie heißt."""
    return Team(
        roles=tuple(Role(name, name.casefold()) for name in names),
        jobs=tuple(Job(name, f"macht {name}") for name in names),
    )


TEAM = filed("Leitung", "Spiel", "Ton")


def crew(office: Office, team: Team | None = None) -> Crew:
    return crew_of(office, team)


def names(office: Office, team: Team | None = None, *taken: str) -> list[str]:
    return [offer.role for offer in crew(office, team).offers(taken)]


def add(office: Office, team: Team | None, job: Job) -> Office:
    return with_role(taken_over(office, team), job)


def change(office: Office, team: Team | None, role: str, job: Job) -> Office:
    return with_change(taken_over(office, team), role, job)


def refused(step: Callable[[], object]) -> str:
    with pytest.raises(CrewRefusedError) as caught:
        step()
    return german(caught.value.why)


@pytest.mark.parametrize("name", ["Ton", "ton", " TON ", "die Leitung"])
@pytest.mark.parametrize("own", [True, False])
def test_no_role_is_there_twice(name: str, own: bool) -> None:
    team = None if own else TEAM
    office = add(EMPTY, None, Job("Ton", "macht Klänge")) if own else EMPTY
    assert "gibt es hier schon" in refused(lambda: add(office, team, Job(name, "x")))
    office = without_role(office, team, "Ton", taken=False)
    if name != "die Leitung":
        assert "nur ausgeblendet" in refused(lambda: add(office, team, Job(name, "x")))
        assert "nur ausgeblendet" in refused(lambda: change(office, team, "Spiel", Job(name, "x")))


@pytest.mark.parametrize("name", ["Ton & del", "", "x" * 41, "Ton|Bild", "--resume"])
def test_only_names_that_the_founding_accepts_become_a_role(name: str) -> None:
    for team in (None, TEAM):
        with pytest.raises(RolesRefusedError):
            add(EMPTY, team, Job(name, "x"))
        with pytest.raises(RolesRefusedError):
            change(EMPTY, team, "Spiel", Job(name, "x"))
    with pytest.raises(RolesRefusedError):
        add(EMPTY, TEAM, Job("Bild", " "))


def test_a_sentence_that_stays_need_not_fit() -> None:
    for does in ("", "x" * 300):
        team = replace(TEAM, jobs=(Job("Leitung", ""), Job("Spiel", does)))
        office = change(EMPTY, team, "Spiel", Job("Bau", does))
        assert office.roles.own == (Job("Leitung", ""), Job("Bau", does))
        assert office.roles.changed == (Change("Spiel", "Bau", does),)
    with pytest.raises(RolesRefusedError):
        change(EMPTY, TEAM, "Spiel", Job("Spiel", ""))


def test_model_and_effort_go_along_with_the_role() -> None:
    office = replace(EMPTY, models=OfficeModels(roles={"Spiel": SONNET, "Ton": HAIKU}))
    for team in (None, TEAM):
        renamed = change(office, team, "Spiel", Job("Bau", "baut"))
        assert renamed.models.roles == {"Bau": SONNET, "Ton": HAIKU}
        # Eine neue mit dem alten Namen erbt nichts.
        assert add(renamed, team, Job("Spiel", "macht Neues")).models == renamed.models
    [later] = with_model((renamed,), "hafen", "Bau", HAIKU)
    assert later.models.of("Bau") == HAIKU
    # Von einer früheren Rolle dieses Namens bleibt nichts.
    plain = change(office, None, "Grafik", Job("Ton", "macht Klänge"))
    assert plain.models.of("Ton") == PRESET


def test_what_a_role_keeps_goes_along_with_it() -> None:
    blender = Extra(Kind.SERVER, "blender")
    office = replace(EMPTY, slim=OfficeSlim(True, frozenset(), {"Spiel": frozenset({blender})}))
    renamed = change(office, TEAM, "Spiel", Job("Bau", "baut"))
    assert renamed.slim.roles == {"Bau": {blender}}
    # Eine neue Rolle erbt nichts von einer früheren dieses Namens.
    left = replace(EMPTY, slim=OfficeSlim(True, frozenset(), {"Ton": frozenset({blender})}))
    assert add(left, None, Job("Ton", "macht Klänge")).slim.of("Ton") == set()


def test_what_is_only_written_differently_is_the_same_role() -> None:
    small = filed("Leitung", "ton und bild")
    office = change(EMPTY, small, "ton und bild", Job("Ton und Bild", "macht ton und bild"))
    assert names(office) == ["Leitung", "Ton und Bild"]


def test_the_lead_keeps_the_name_but_may_get_another_task() -> None:
    for team in (None, TEAM):
        change(EMPTY, team, "Leitung", Job("Leitung", "führt"))
        why = refused(lambda team=team: change(EMPTY, team, "Leitung", Job("Chef", "führt")))
        assert "muss so heißen" in why


def test_an_office_without_files_has_its_own_list() -> None:
    office = add(EMPTY, None, Job("Ton", "macht Klänge"))
    assert names(office) == [*GAME, "Ton"]
    office = change(office, None, "Spiel", Job("Bau", "baut"))
    office = change(office, None, "Bau", Job("Kran", "hebt"))
    assert names(office)[:3] == ["Leitung", "Kran", "Grafik"]
    assert {name: crew(office).names[name] for name in ("Spiel", "Bau", "Kran")} == dict.fromkeys(
        ("Spiel", "Bau", "Kran"), "Kran"
    )
    # Der alte Name ist wieder frei, und ab dann meint er die neue Rolle.
    office = add(office, None, Job("Spiel", "baut neu"))
    assert crew(office).names["Spiel"] == "Spiel"
    # Auch wenn später jemand eine Tabelle schreibt: Sie zählt nicht.
    assert names(office, TEAM) == names(office)


def test_there_and_back_again_is_the_same_role() -> None:
    office = change(EMPTY, None, "Spiel", Job("Bau", "baut"))
    office = change(office, None, "Bau", Job("Spiel", "baut"))
    assert crew(office).names["Bau"] == "Spiel"
    assert names(office) == list(GAME)


@pytest.mark.parametrize("team", [None, TEAM])
def test_a_hidden_role_is_gone_until_somebody_has_it_or_it_is_brought_back(
    team: Team | None,
) -> None:
    office = without_role(EMPTY, team, "Spiel", taken=False)
    assert "Spiel" not in names(office, team)
    assert "Spiel" in names(office, team, "Spiel")
    assert "Spiel" in crew(office, team).names
    assert without_role(office, team, "Spiel", taken=True) == office  # Zwei schnelle Klicks.
    back = with_role_back(office, team, "Spiel")
    assert names(back, team) == names(EMPTY, team)
    assert with_role_back(back, team, "Spiel") == back


def test_whoever_is_there_keeps_the_role_visible() -> None:
    why = "„Spiel“ hat gerade jemand. Ausblenden geht, sobald die Rolle frei ist."
    assert refused(lambda: without_role(EMPTY, TEAM, "Spiel", taken=True)) == why


@pytest.mark.parametrize("team", [None, TEAM])
def test_a_hidden_role_stays_hidden_under_its_new_name(team: Team | None) -> None:
    office = without_role(EMPTY, team, "Spiel", taken=False)
    office = change(office, team, "Spiel", Job("Bau", "baut"))
    assert "Bau" not in names(office, team)
    # Danach gibt es wieder ein „Spiel“: Das ist eine andere Rolle.
    office = add(office, team, Job("Spiel", "baut neu"))
    assert names(office, team)[-1] == "Spiel"
    assert "Bau" not in names(office, team)


def test_one_role_always_stays() -> None:
    two = filed("Leitung", "Spiel")
    office = without_role(EMPTY, two, "Spiel", taken=False)
    assert "Eine Rolle muss" in refused(lambda: without_role(office, two, "Leitung", taken=False))
    # Nimmt jemand die letzte aus der Datei, zählt das Ausblenden nicht mehr.
    assert names(office, filed("Spiel")) == ["Spiel"]


def test_no_more_roles_than_fit() -> None:
    full = filed("Leitung", *(f"Rolle {number}" for number in range(MOST_ROLES - 1)))
    why = f"Mehr als {MOST_ROLES} Rollen passen nicht in ein Büro. Blende zuerst eine aus."
    assert refused(lambda: add(EMPTY, full, Job("Ton", "x"))) == why
    office = add(without_role(EMPTY, full, "Rolle 1", taken=False), full, Job("Ton", "x"))
    assert refused(lambda: with_role_back(office, full, "Rolle 1")) == why


def test_a_role_that_is_not_there_is_refused() -> None:
    steps: list[Callable[[], object]] = [
        lambda: change(EMPTY, TEAM, "Grafik", Job("Bau", "baut")),
        lambda: without_role(EMPTY, TEAM, "Grafik", taken=False),
        lambda: with_role_back(EMPTY, TEAM, "Grafik"),
    ]
    for step in steps:
        assert refused(step) == "Die Rolle „Grafik“ gibt es hier nicht mehr."


def test_a_circle_written_by_hand_ends() -> None:
    circle = (Change("A", "B", ""), Change("B", "A", ""))
    found = crew(replace(EMPTY, roles=OfficeRoles(changed=circle)), TEAM)
    assert (found.called("A"), "A" in found.names) == ("A", False)


_STEPS = st.lists(
    st.tuples(
        st.sampled_from(["dazu", "ändern", "aus", "zurück"]),
        st.sampled_from(["Spiel", "Ton", "Bau", "Kran", "Licht"]),
        st.sampled_from(["Spiel", "ton", "Bau", "Kran", "Licht"]),
    ),
    max_size=12,
)


@given(st.sampled_from([None, TEAM]), _STEPS)
def test_whatever_he_does_the_list_stays_whole(
    team: Team | None, steps: list[tuple[str, str, str]]
) -> None:
    office = EMPTY
    for step, role, name in steps:
        try:
            match step:
                case "dazu":
                    office = add(office, team, Job(name, "x"))
                case "ändern":
                    office = change(office, team, role, Job(name, "y"))
                case "aus":
                    office = without_role(office, team, role, taken=False)
                case _:
                    office = with_role_back(office, team, role)
        except CrewRefusedError:
            continue
        now = crew(office, team)
        roles = [row.role.casefold() for row in now.rows]
        assert 0 < len(now.offers()) <= MOST_ROLES
        assert len(set(roles)) == len(roles)
        assert set(now.names.values()) == {row.role for row in now.rows}
        assert with_roster(office, as_roster(office.roles)) == office or not office.roles.adopted


def test_a_founded_team_knows_only_how_its_roles_were_called_before() -> None:
    office = change(EMPTY, None, "Spiel", Job("Bau", "baut"))
    office = change(office, None, "Bau", Job("Werft", "baut"))
    office = change(office, None, "Test", Job("Prüfstand", "prüft"))
    office = without_role(office, None, "Grafik", taken=False)

    def founded(*roles: str) -> tuple[Crew, OfficeRoles]:
        new = with_founded(office, filed(*roles).jobs)
        found = crew(new, Team())
        assert [offer.role for offer in found.offers()] == list(roles)
        assert not any(row.hidden for row in found.rows)
        return found, new.roles

    # Wer noch „Spiel“ oder „Bau“ heißt, hat die gewählte „Werft“.
    werft, _ = founded("Leitung", "Werft", "Grafik")
    assert [werft.called(name) for name in ("Spiel", "Bau", "Test")] == [
        "Werft",
        "Werft",
        "Test",
    ]
    # „Spiel“ ist wieder selbst gewählt, von früher bleibt nichts.
    assert founded("Leitung", "Spiel", "Test")[1].changed == ()


def test_whether_a_role_checks_along_goes_along_with_it() -> None:
    office = with_checking(EMPTY, "Spiel", on=False)
    renamed = change(office, TEAM, "Spiel", Job("Bau", "baut"))
    assert renamed.dispatch.spared == {"Bau"}
    assert with_checking(renamed, "Bau", on=True).dispatch.spared == set()
    # Eine neue Rolle erbt nichts von einer früheren dieses Namens.
    left = with_checking(EMPTY, "Ton", on=False)
    assert add(left, None, Job("Ton", "macht Klänge")).dispatch.spared == set()
    for name in ("Prüfer", "Examiner"):
        with pytest.raises(CrewRefusedError):
            with_checking(EMPTY, name, on=True)


def test_what_stands_on_the_desk_goes_along_with_a_new_name() -> None:
    def shown(office: Office, *roles: str) -> list[Outfit | None]:
        return [outfit_of(role, office.outfits) for role in roles]

    team = filed("Leitung", "Spiel", "Regatten")
    office = replace(EMPTY, outfits={"Regatten": Outfit.TEXTS})
    renamed = change(office, team, "Regatten", Job("Rennen", "x"))
    assert renamed.outfits == {"Rennen": Outfit.TEXTS}
    [chosen] = with_outfit((renamed,), "hafen", "Rennen", Outfit.SOUND)
    assert shown(chosen, "Rennen") == [Outfit.SOUND]
    [plain] = with_outfit((renamed,), "hafen", "Rennen", None)
    assert plain.outfits == {}
    [another] = with_outfit((renamed,), "hafen", "Segel", Outfit.SOUND)
    assert another.outfits == {**renamed.outfits, "Segel": Outfit.SOUND}
    # Eine neue Rolle mit diesem Namen fängt neu an.
    assert add(office, filed("Leitung"), Job("Regatten", "x")).outfits == {}
    # Auch der Tisch einer eingebauten bleibt, wie er ist; eine bekannte hat ihren eigenen.
    assert shown(change(EMPTY, team, "Spiel", Job("Bau", "x")), "Bau") == [Outfit.GAME]
    assert change(office, team, "Regatten", Job("Ton", "x")).outfits == {}


@pytest.mark.parametrize("typed", ["Regatten", "die Ideen", "Testerin", " Bau  halle "])
def test_a_new_role_gets_what_was_chosen_for_it_however_it_was_typed(typed: str) -> None:
    team = filed("Leitung")
    office = add(EMPTY, team, Job(typed, "x"))
    added = office.roles.own[-1]
    [chosen] = with_outfit((office,), "hafen", typed, Outfit.TEXTS)
    assert chosen.outfits == {added.role: Outfit.TEXTS}


def test_squads_follow_a_role_to_its_new_name() -> None:
    squad = Squad("Alle", (SquadMember("Spiel"), SquadMember("Test", resume=True)))
    office = replace(EMPTY, squads=(squad,))

    def called(office: Office, team: Team | None = None) -> list[str]:
        [squad] = office.squads
        return [crew(office, team).called(member.role) for member in squad.members]

    renamed = change(office, None, "Test", Job("Abnahme", "prüft"))
    assert called(renamed) == ["Spiel", "Abnahme"]
    # „Test“ ist jetzt jemand Neues. Im Team bleibt gemeint, wer es war.
    again = add(renamed, None, Job("Test", "testet"))
    assert called(again) == ["Spiel", "Abnahme"]
    again = change(again, None, "Abnahme", Job("Lektor", "liest"))
    assert called(again) == ["Spiel", "Lektor"]
    # Ausgeblendet bleibt sie im Team: Die Seite sagt es und bietet an, sie zurückzuholen.
    assert called(without_role(again, None, "Lektor", taken=False)) == ["Spiel", "Lektor"]


def test_templates_follow_a_role_to_its_new_name() -> None:
    template = Template("Klänge sammeln", "Ton", SONNET, "Such drei Klänge.")
    office = change(replace(EMPTY, templates=(template,)), TEAM, "Ton", Job("Musik", "x"))
    assert office.templates == (replace(template, role="Musik"),)


# --- Übernehmen ------------------------------------------------------------------------------


def adopted(roles: OfficeRoles, *names: str) -> OfficeRoles:
    return taken_over(replace(EMPTY, roles=roles), filed(*names)).roles


def test_the_table_becomes_the_own_list_and_does_not_count_any_more() -> None:
    office = taken_over(EMPTY, TEAM)
    assert office.roles == OfficeRoles(own=TEAM.jobs, adopted=True)
    assert taken_over(office, filed("Leitung", "Bau")) == office
    assert crew(office, filed("Leitung", "Bau")) == crew(office)


def test_open_wishes_come_along() -> None:
    wishes = OfficeRoles(
        added=(Added("Putzkraft", "räumt weg"), Added("ton", "gibt es schon")),
        changed=(
            Change("Spiel", "Bau", "baut", "macht Spiel"),
            Change("Ton", "Ton", "macht Klänge", "macht Ton"),
            Change("Leitung", "Leitung", "von früher", "etwas anderes"),
        ),
        hidden=("Spiel",),
    )
    found = adopted(wishes, "Leitung", "Spiel", "Ton")
    assert found.own == (
        Job("Leitung", "macht Leitung"),
        Job("Bau", "baut"),
        Job("Ton", "macht Klänge"),
        Job("Putzkraft", "räumt weg"),
    )
    assert (found.added, found.changed) == ((), (Change("Spiel", "Bau", "baut"),))
    assert found.hidden == ("Bau",)


def test_what_the_lead_had_entered_already_is_only_an_earlier_name() -> None:
    wishes = OfficeRoles(changed=(Change("Spiel", "Bau", "baut"), Change("Bau", "Werft", "baut")))
    found = adopted(wishes, "Leitung", "Werft")
    assert found.own == filed("Leitung", "Werft").jobs
    assert [(each.role, each.name) for each in found.changed] == [
        ("Spiel", "Werft"),
        ("Bau", "Werft"),
    ]


def test_a_wish_for_a_name_somebody_else_has_is_left_out() -> None:
    wishes = OfficeRoles(changed=(Change("Spiel", "ton", "x"),))
    assert adopted(wishes, "Leitung", "Spiel", "Ton").own == TEAM.jobs


def test_what_was_chosen_for_a_wished_name_goes_before_the_old_one() -> None:
    wishes = OfficeRoles(changed=(Change("Spiel", "Bau", "baut"),))
    both = OfficeModels(roles={"Spiel": SONNET, "Bau": HAIKU})
    office = taken_over(replace(EMPTY, roles=wishes, models=both), TEAM)
    assert office.models.roles == {"Bau": HAIKU}


def test_another_table_adds_and_changes_but_removes_nothing() -> None:
    office = taken_over(EMPTY, TEAM)
    new = with_rows(office, (Job("Ton", "macht Krach"), Job("Licht", "leuchtet")))
    assert new.roles.own == (*TEAM.jobs[:2], Job("Ton", "macht Krach"), Job("Licht", "leuchtet"))
    many = [Job(f"Rolle {number}", "x") for number in range(MOST_ROLES)]
    assert "Mehr als" in refused(lambda: with_rows(office, many))
