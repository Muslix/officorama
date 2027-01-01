"""Ein Projekt auf Englisch führen, vom Eröffnen bis zum Rückblick (ADR 0061). Was für deutsche
Projekte gilt, prüfen die übrigen Tests: Dort hat sich nichts geändert."""

import json
import re
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any, cast

import pytest

from officorama.board.adapters import mcp, mcp_server, role_file
from officorama.board.application.board import Before
from officorama.board.application.tools import ToolDesk
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Card, Column, Contents, Texts
from officorama.board.domain.rules import Draft
from officorama.buero.adapters.office_folders import OfficeFolders
from officorama.buero.application.taking_over import in_files
from officorama.buero.domain.moving import Aspect, Moved, Wishes, move
from officorama.buero.domain.outfits import Outfit, outfit_of
from officorama.buero.domain.readings import Office
from officorama.buero.domain.responsible import is_meant
from officorama.buero.domain.returning import as_reference, as_task_file, staying, without_unread
from officorama.buero.domain.roles import as_filed, role_by_name, role_by_words
from officorama.buero.domain.starting import first_task, task_to_come
from officorama.shared.language import Language, sentence, speaking
from officorama.shared.roles import Part, as_here, is_lead
from officorama.steuerung.adapters.mailbox_folders import MailboxFolders
from officorama.steuerung.domain.enclosures import with_enclosures, without_enclosures
from officorama.steuerung.domain.post import introduced_in, introduction
from officorama.team.adapters.project_files import ProjectFiles
from officorama.team.adapters.project_texts import texts_of
from officorama.team.application.following import Look, TeamFollower
from officorama.team.domain.founding import suggested
from officorama.team.domain.inventory import take_stock
from officorama.team.domain.projects import Kind
from officorama.team.domain.starters import starters
from officorama.team.domain.tasks import read_tasks
from officorama.team.domain.team import Leftover, Note, Stage
from officorama.team.domain.tongue import tongue_of
from tests.unit.boards import GAME, Desk
from tests.unit.offices import NOON, person
from tests.unit.proposing import proposing
from tests.unit.test_settings_web import Desktop, view_of

ENGLISH = Language.ENGLISH
GERMAN_LETTERS = re.compile(r"[äöüßÄÖÜ„]")
IN_GERMAN = "Das ist die Seite für den Hafen. Sie ist nicht fertig und wird von der Leitung gebaut."
IN_ENGLISH = "This is the page for the harbour. It is not done and will be built by the lead."


def look(project: Path) -> Look:
    files = ProjectFiles(project, lambda path: path.open("rb"))
    return TeamFollower(files, now=lambda: NOON).look()


def no_german(text: str) -> bool:
    return not GERMAN_LETTERS.search(text.replace("[Büro", ""))


# --- Rollen ----------------------------------------------------------------------------------


@pytest.mark.parametrize("part", [Part.LEAD, Part.GAME, Part.PROGRAMMING, Part.EXAMINER])
@pytest.mark.parametrize("language", list(Language))
def test_a_role_is_known_in_both_languages(part: Part, language: Language) -> None:
    german, english = part.value
    mine = part.named(language)
    for said in (f"Du bist die {german}.", f"You are the {english.lower()}. Read the files."):
        assert role_by_words([said], [mine]) == mine
    for name in (german, english, f"The {english} (Harbour)"):
        assert role_by_name(name, [mine]) == mine


@pytest.mark.parametrize(
    "words",
    ["If you are the lead, stop.", "You are the lead developer.", "You are testing.", "The lead?"],
)
def test_who_is_only_mentioned_gets_no_role(words: str) -> None:
    assert role_by_words([words], ["Lead", "Test"]) is None


def test_a_german_project_does_not_get_english_roles_by_accident() -> None:
    german = ("Leitung", "Spiel")
    assert role_by_name("Review", german) is None
    assert role_by_words(["You are the examiner."], german) is None
    # Wo jemand die Rolle hat, ist sie gemeint.
    assert role_by_words(["You are the lead."], german) == "Leitung"


def test_in_a_mixed_project_the_name_that_is_there_wins() -> None:
    here = ("Leitung", "Design", "Gestaltung")
    assert [as_here(role, here) for role in ("lead", "Design", "gestaltung", "Koch")] == [
        "Leitung",
        "Design",
        "Gestaltung",
        None,
    ]
    assert (is_lead("Lead"), is_lead("Leitung"), is_lead("Spiel")) == (True, True, False)


def test_a_desk_somebody_chose_before_the_name_was_known_stays() -> None:
    assert outfit_of("Design", {}) is Outfit.DESIGN
    assert outfit_of("Design", {"Design": Outfit.SOUND}) is Outfit.SOUND


# --- Eröffnen und umschalten -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("files", "language"),
    [
        ({"README.md": IN_ENGLISH}, ENGLISH),
        ({"README.md": IN_GERMAN}, Language.GERMAN),
        # Regeln zählen vor dem, was Besucher lesen.
        ({"README.md": IN_ENGLISH, "CLAUDE.md": IN_GERMAN}, Language.GERMAN),
        # Sagt eine nichts, zählt die nächste.
        ({"CLAUDE.md": "@AGENTS.md", "README.md": IN_ENGLISH}, ENGLISH),
        ({"README.md": f"```\n{IN_ENGLISH}\n```\n"}, None),
        ({"README.md": f"{IN_ENGLISH} {IN_GERMAN}"}, None),
        ({}, None),
    ],
)
def test_the_files_of_a_project_say_which_language_it_speaks(
    tmp_path: Path, files: dict[str, str], language: Language | None
) -> None:
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    assert tongue_of(texts_of(tmp_path, lambda path: path.open("rb"))) is language


def test_an_office_keeps_what_it_read_when_it_opened(tmp_path: Path) -> None:
    desktop, project = Desktop(tmp_path), tmp_path / "harbour"
    project.mkdir()
    pc = desktop.pc
    spoken = [ENGLISH]
    folders = OfficeFolders(
        pc.settings, pc.folders, proposing(), lambda: (), None, lambda _: spoken[0]
    )
    new = folders.open(str(project))
    spoken[0] = Language.GERMAN
    assert folders.open(str(project)) == new

    def office() -> Office:
        return next(each for each in pc.settings.offices() if each.id == new)

    assert (office().language, office().roles.language) == (ENGLISH, ENGLISH)
    [old, row] = desktop.saved()["bueros"]
    assert (row["sprache"], row["rollen"]) == ("en", {"sprache": "en"})
    assert "sprache" not in old  # Ein Büro von früher bleibt deutsch und seine Datei, wie sie war.

    with view_of(desktop.sources()) as view:

        def shown() -> dict[str, object]:
            state = view.client.get("/api/stand").json()["bueros"]
            return next(each for each in state if each["id"] == new)

        def names() -> list[str]:
            rows = shown()["rollen"]
            assert isinstance(rows, list)
            return [each["name"] for each in rows]  # pyright: ignore[reportUnknownVariableType]

        assert shown()["sprache"] == "en"
        before = names()
        assert before[0] == "Lead"
        assert view.choose("sprache_im_projekt", "de", new) == (200, None)
        assert office().language is Language.GERMAN
        # Der Wechsel benennt niemanden um.
        assert (names(), office().roles.language) == (before, ENGLISH)
        assert view.choose("sprache_im_projekt", "fr", new)[0] == 422
        assert view.choose("sprache_im_projekt", "en", new) == (200, None)
        taken = view.client.get("/api/einstellungen/datei").json()
    assert [each["sprache"] for each in taken["bueros"]] == ["de", "en"]


# --- Team-Dateien ----------------------------------------------------------------------------


TEAM = Path("docs", "team")


def test_the_first_rules_are_in_the_language_of_the_project() -> None:
    for kind in Kind:
        for rule in starters(suggested(ENGLISH)[kind], ENGLISH):
            assert no_german(rule.text)


def test_an_english_review_of_old_is_read_in_english(tmp_path: Path) -> None:
    """Aus der Zeit, als ein Team seine Runden noch in Dateien schrieb."""
    team = tmp_path / TEAM
    team.mkdir(parents=True)
    (team / "RUECKBLICK.md").write_text(
        "# Reviews\n\n## Number 2, 2026-12-28\n\n### Went well\n\nThe crane.\n\n"
        "### Went badly\n\nLoading.\n\n### Change for the next round\n\nLoad twice.\n",
        encoding="utf-8",
    )
    (team / "PRUEFUNG.md").write_text(
        "# Examination\n\n| Review | Change | Measured by | Before | After | Verdict |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| 1 | Listen first. | Bugs | 3 | 1 | It works. |\n"
        "| 2 | Load twice. | Bugs | 1 | | pending |\n",
        encoding="utf-8",
    )
    seen = look(tmp_path)
    assert (seen.unreadable, seen.unread) == ((), ())
    [found] = seen.team.former.rounds
    assert (found.number, found.good, found.bad, found.change, found.language) == (
        *(2, "The crane.", "Loading.", "Load twice."),
        ENGLISH,
    )
    assert [(each.round, each.verdict) for each in seen.team.former.checks] == [
        (1, "It works."),
        (2, ""),
    ]


def test_german_and_english_files_may_stand_side_by_side(tmp_path: Path) -> None:
    """Ein deutsches Team, dessen neue Dateien englisch sind."""
    (tmp_path / TEAM).mkdir(parents=True)
    (tmp_path / TEAM / "AUFGABEN.md").write_text(
        "# Tasks\n\n## In progress\n\n| No. | Task | Who | Done when … | Needs |\n"
        "| --- | --- | --- | --- | --- |\n| 1 | Crane | Sound | it turns | |\n\n"
        "## Als Nächstes\n\n| Nr. | Aufgabe | Wer | Fertig, wenn … | Braucht |\n"
        "| --- | --- | --- | --- | --- |\n| 2 | Mole | Leitung | sie steht | 1 |\n\n"
        "## Questions for the user\n\nNone yet.\n",
        encoding="utf-8",
    )
    seen = look(tmp_path)
    assert (seen.unreadable, seen.unread) == ((), ())
    left = read_tasks(seen.team.leftover.sheet, NOON)
    assert left.unread == ()
    tasks = [(each.number, each.title, each.who) for each in left.tasks]
    assert sorted(tasks) == [("1", "Crane", "Sound"), ("2", "Mole", "Leitung")]
    assert left.questions == ()


# --- Aufs Board holen ------------------------------------------------------------------------


def test_an_english_file_comes_to_the_board() -> None:
    lead = Actor("p1", "Lead (Harbour)", "Lead")
    text = (
        "# Tasks\n\n## In progress\n\n| No. | Task | Who | Done when … | Needs |\n"
        "| --- | --- | --- | --- | --- |\n| 1 | Crane, reopened (2) | Lead | it turns | |\n\n"
        "## Up next\n\n| No. | Task | Who | Done when … | Needs |\n"
        "| --- | --- | --- | --- | --- |\n| 2 | Pier | Nobody known | it stands | 1, paint |\n\n"
        "## Ideas of the user\n\n- **Snow:** In winter.\n\n## Questions for the user\n\n"
        "| No. | Question | Answers | Recommendation | Found in |\n"
        "| --- | --- | --- | --- | --- |\n| F1 | Music? | Yes / No | Yes | docs/a.md |\n"
    )
    people = [person("p1", name=lead.name, role="Lead")]
    empty = Before(Contents())
    done = move(take_stock(text, NOON), empty, people, ("Lead",), Wishes(), ENGLISH)
    by_title = {each.item.texts.title: each.item for each in done.cards}
    crane, pier, snow = (by_title[title] for title in ("Crane", "Pier", "Snow"))
    assert (crane.column, crane.reopened, crane.texts.title) == (Column.RUNNING, 2, "Crane")
    assert (pier.column, snow.column) == (Column.NEXT, Column.IDEAS)
    assert (pier.meant_for and pier.meant_for.name) == "Nobody known"
    assert "Needs: 1, paint" in pier.texts.description
    [music] = (each.item for each in done.questions)
    assert (music.text, music.answers, music.recommendation) == ("Music?", ("Yes", "No"), "Yes")
    assert "Found in: docs/a.md" in music.background

    contents = Contents(
        cards={each.number: each for each in (crane, pier, snow)},
        questions={music.number: replace(music, answer="Yes", answered_at=NOON)},
    )
    back = as_task_file(contents, 7, ENGLISH)
    assert no_german(back)
    assert "Exported from the board, state 7" in back
    assert "reopened (2)" in back
    assert as_reference((), ENGLISH) == (
        "# Tasks\n\nThe tasks and questions of this project are on the board in Officorama, "
        "not here.\n"
    )
    again = take_stock(back, NOON)
    # Was das Büro selbst dazuschrieb, hält es beim nächsten Mal nicht für einen Text des Nutzers.
    assert staying(without_unread(again.rest, contents), contents) == ()
    assert {each.task.title for each in again.listed} == {"Crane", "Pier", "Snow"}


# --- Texte an die Sitzungen ------------------------------------------------------------------


def moved_pier(who: str, needs: str, roles: tuple[str, ...] = ("Lead", "Sound")) -> Moved[Card]:
    """Der Steg neben drei Karten, eine davon mit einem Wort als Nummer."""
    row = "| {} | {} | {} | it stands | {} |\n".format
    text = (
        "# Tasks\n\n## Up next\n\n| No. | Task | Who | Done when … | Needs |\n"
        "| --- | --- | --- | --- | --- |\n"
        f"{row('1', 'Crane', 'Lead', '')}{row('2', 'Mole', 'Lead', '')}"
        f"{row('Task-7', 'Snow', 'Lead', '')}{row('4', 'Pier', who, needs)}"
    )
    empty = Before(Contents())
    done = move(take_stock(text, NOON), empty, (), roles, Wishes(), ENGLISH)
    return next(each for each in done.cards if each.item.texts.title == "Pier")


@pytest.mark.parametrize(
    "needs",
    ["1 and 2", "1, 2", "1, and 2", "tasks 1 and 2", "Task 1 & card 2", "no. 1 and No 2", "#1, #2"],
)
def test_what_a_card_needs_may_be_listed_in_english(needs: str) -> None:
    pier = moved_pier("Lead", needs)
    assert (pier.item.texts.needs, pier.doubts) == ((1, 2), ())


def test_a_number_that_begins_like_a_word_stays_whole() -> None:
    pier = moved_pier("Lead", "Task-7")
    assert (len(pier.item.texts.needs), pier.doubts) == (1, ())


@pytest.mark.parametrize("who", ["Lead and Sound", "Lead, and Sound", "Lead / Sound"])
def test_a_card_for_two_goes_to_the_first(who: str) -> None:
    pier = moved_pier(who, "")
    assert pier.item.meant_for == Meant("Lead")
    assert [aspect for aspect, _ in pier.doubts] == [Aspect.ROLE]


def test_a_role_with_an_and_in_its_name_is_one_role() -> None:
    pier = moved_pier("Sound and Music", "", ("Lead", "Sound and Music"))
    assert (pier.item.meant_for, pier.doubts) == (Meant("Sound and Music"), ())


def test_a_note_for_two_roles_reaches_both() -> None:
    note = Note("28.12.2026", "Lead", "Load twice", "", "Lead, Sound, and Game and Graphics")
    [found_] = in_files(Leftover(notes=(note,)), NOON)
    assert found_.draft.roles == ("Lead", "Sound", "Game", "Graphics")


@pytest.mark.parametrize("audience", ["Spiel und Grafik", "Spiel, und Grafik", "Spiel/Grafik"])
def test_a_german_note_reaches_both_as_before(audience: str) -> None:
    [note] = in_files(Leftover(notes=(Note("", "Leitung", "Erst drehen", "", audience),)), NOON)
    assert note.draft.roles == ("Spiel", "Grafik")


def test_two_tasks_with_a_comma_before_the_and_are_both_meant(tmp_path: Path) -> None:
    """In „Läuft“ nennt eine Person, woran sie sitzt."""
    (tmp_path / TEAM).mkdir(parents=True)
    (tmp_path / "docs" / "team" / "AUFGABEN.md").write_text(
        "# Tasks\n\n## In progress\n\n| Who | Running | Next |\n| --- | --- | --- |\n"
        "| Sound | 1, 2, and 3 | |\n\n## Up next\n\n| No. | Task | Who | Done when … | Needs |\n"
        "| --- | --- | --- | --- | --- |\n| 1 | Crane | | | |\n| 2 | Pier | | | |\n"
        "| 3 | Snow | | | |\n",
        encoding="utf-8",
    )
    team = look(tmp_path).team
    assert [each.stage for each in read_tasks(team.leftover.sheet, NOON).tasks] == [
        Stage.RUNNING
    ] * 3


def test_who_a_row_means_with_a_comma_before_the_and() -> None:
    assert is_meant("Lead, Game, and Sound", person("p1", name="x", role="Sound"))


@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("part", list(Part))
def test_a_role_filed_with_its_article_is_that_role(part: Part, language: Language) -> None:
    name = part.named(language)
    article = "Die" if language is Language.GERMAN else "The"
    if part in (Part.SOUND, Part.RESEARCH, Part.TEXTS):
        assert as_filed(f"{article} {name}") is None, "Nur ein Vorschlag, keine bekannte Rolle"
    else:
        assert as_filed(f"{article} {name}") == name


def test_what_the_office_writes_is_english_and_still_its_own() -> None:
    hello = introduction("geheim", ENGLISH)
    assert "[Büro geheim]" in hello  # Daran erkennt das Büro seine Nachricht in jeder Sprache.
    assert not set('"&%\n') & set(hello)
    assert (introduced_in(hello), introduced_in(introduction("x"))) == (ENGLISH, Language.GERMAN)
    texts = [
        hello,
        first_task("Lead", ENGLISH),
        task_to_come(None, ENGLISH),
        task_to_come("Lead", ENGLISH),
        *(speaking(ENGLISH)(sentence(key)) for key in ("to_session.there", "to_session.back")),
    ]
    assert [text for text in texts if not no_german(text)] == []


@pytest.mark.parametrize("language", list(Language))
def test_enclosures_are_found_again_in_either_language(language: Language) -> None:
    text = with_enclosures("Look at this.", ["C:\\1767-ab12.png"], language)
    assert without_enclosures(text) == ("Look at this.", ("1767-ab12.png",))


def test_a_mailbox_knows_which_language_its_session_was_greeted_in(tmp_path: Path) -> None:
    boxes = MailboxFolders(tmp_path)
    for language in Language:
        boxes.create(language.value, "geheim", {}, language=language)
        assert boxes.language(language.value) is language
    assert boxes.language("gibt-es-nicht") is Language.GERMAN


# --- Das Board -------------------------------------------------------------------------------


def fields_of(name: str, schema: dict[str, Any]) -> dict[str, Any]:
    """Auch die Angaben in einer Liste."""
    found: dict[str, Any] = {}
    for key, each in schema.get("properties", {}).items():
        found |= {f"{name}.{key}": each, **fields_of(f"{name}.{key}", each.get("items", {}))}
    return found


def described(language: Language) -> dict[str, str]:
    """Je Werkzeug und Angabe, was alle zusammen zu lesen bekommen."""
    found: dict[str, str] = {}
    for leads, examines in ((True, False), (False, True)):
        for tool in mcp.offered(language, leads=leads, examines=examines, chairs=examines):
            name = str(tool["name"])
            fields = fields_of(name, cast("dict[str, Any]", tool["inputSchema"]))
            texts = {
                key: each["description"] for key, each in fields.items() if "description" in each
            }
            found |= {name: str(tool["description"]), **texts}
    return found


def test_every_tool_is_described_in_english_under_its_old_name() -> None:
    german, english = described(Language.GERMAN), described(ENGLISH)
    assert german.keys() == english.keys()
    assert [key for key in german if german[key] == english[key]] == []
    assert [key for key, text in english.items() if not no_german(text)] == []
    # Keine Beschreibung ist übrig.
    assert english == json.loads(mcp.IN_ENGLISH.read_text(encoding="utf-8"))


def failing(*_: object, **__: object) -> None:
    raise FileNotFoundError


def test_without_the_board_the_session_hears_it_in_its_language(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "board").mkdir()
    monkeypatch.setattr(mcp_server.subprocess, "run", failing)
    ask = partial(
        mcp_server.handed_on, [str(tmp_path), "hafen", "p-1"], b'{"id": 1, "method": "initialize"}'
    )
    german = json.loads(ask())["error"]["message"]
    assert german == mcp_server.GONE
    for language, words in ((ENGLISH, mcp_server.IN_ENGLISH[german]), (Language.GERMAN, german)):
        role_file.note_role(tmp_path / "board", "p-1", "Lead", "leads", language)
        assert role_file.spoken_with(tmp_path / "board", "p-1") is language
        assert json.loads(ask())["error"]["message"] == words


def test_an_english_session_begins_and_works_in_english(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    texts = Texts("Crane", "It should turn.", "50 crates are loaded", ("game/crane.gd",))
    lead = replace(GAME, name="Kai", role="Lead")
    desk.board.create(desk.office, Draft(texts, Column.NEXT), USER)
    tools = ToolDesk(desk.board, desk.office, lead, speaking(ENGLISH), desk.clock, "leads")
    assert "Du" not in tools.begin()
    # „Lead“ darf am Board, was die Leitung darf.
    assert lead.leads
    desk.board.take(desk.office, 1, lead)
    assert no_german(tools.begin())
    assert no_german(tools.hand_over(None, "Done: the grabber."))
    assert "Done: the grabber." in tools.begin()
