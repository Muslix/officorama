"""Was in den Dateien eines Teams als Arbeitsregel steht (docs/spec.md, Abschnitt 3.13). Kein Wort
davon darf verloren gehen, auch keines, das niemand als Regel erkennt."""

import re
from collections.abc import Callable
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.board.domain.guidelines import LONGEST
from officorama.team.adapters.project_files import ProjectFiles
from officorama.team.application.rule_files import RuleFiles
from officorama.team.application.sheet import SheetUnreadableError
from officorama.team.domain.rule_files import (
    LEAD_FILE,
    PROCEDURE_FILE,
    READING,
    TASK_FILE,
    Beside,
    Handled,
    RuleFile,
    RulePassage,
    beside,
    passages,
    unseen,
)

SAMPLE = Path(__file__).parents[1] / "team_files" / "regeln"


def found(text: str, name: str = PROCEDURE_FILE) -> tuple[RulePassage, ...]:
    return passages([RuleFile(name, text)], LONGEST)


def texts(text: str, name: str = PROCEDURE_FILE) -> list[str]:
    return [each.text for each in found(text, name)]


def reader(folder: Path) -> tuple[RuleFile, ...]:
    files = RuleFiles(lambda each: ProjectFiles(Path(each), lambda path: path.open("rb")))
    return files.read(str(folder))


def test_a_grown_project_says_what_it_says() -> None:
    all_of_it = passages(reader(SAMPLE), LONGEST)
    rules = [(each.text, each.places[0].headings[1:]) for each in all_of_it if not each.handled]
    assert rules == [
        (
            "**Branches:** Jede Aufgabe bekommt einen eigenen, benannt nach ihrer Nummer.",
            ("2. Arbeiten",),
        ),
        (
            "Vor dem Abgeben laufen diese Schritte:\n- `scripts/pruefen.sh`\n"
            "- den Hafen einmal starten Rot heißt: nicht abgeben.",
            ("2. Arbeiten",),
        ),
        ("Wer etwas zweimal vergeblich versucht hat, fragt.", ("2. Arbeiten",)),
        (
            "Commits schreiben wir auf Deutsch. Sie nennen die Nummer der Aufgabe am Anfang.",
            ("2. Arbeiten",),
        ),
        ("```\n12: Kran hält die Kiste\n```", ("2. Arbeiten",)),
        ("Was: Dreiecke je Modell; Grenze: 5.000", ("2. Arbeiten", "Nur für Grafik")),
        ("Was: Texturen; Grenze: 1024 px", ("2. Arbeiten", "Nur für Grafik")),
        ("Render laufen nacheinander.", ("2. Arbeiten", "Blender")),
        ("Nie direkt auf den Hauptbranch pushen", ()),
        ("Die Leitung baut nicht selbst.", ()),
        ("Grafik: Bilder sieht zuerst der Nutzer.", ()),
        ("Nie zwei Leute in derselben Szene.", ("Regeln für alle",)),
        ("Der Nutzer testet abends.", ("Absprachen",)),
    ]
    assert [(each.handled, each.text.split()[0]) for each in all_of_it if each.handled] == [
        (Handled.FILE, "Stand:"),
        (Handled.ROLES, "Rolle:"),
        (Handled.ROLES, "Rolle:"),
        (Handled.ROLES, "Rolle:"),
        (Handled.ROLES, "Eine"),
        (Handled.AT_ONCE, "Höchstens"),
        (Handled.COMMENT, "Früher:"),
        (Handled.HANDOVER, "Jeder"),
        (Handled.HANDOVER, "Jeder"),
        (Handled.MEETING, "Nach"),
        (Handled.BOARD, "`melden`,"),
    ]


def test_what_stands_in_two_files_comes_once_and_names_both() -> None:
    [push] = [each for each in passages(reader(SAMPLE), LONGEST) if "Hauptbranch" in each.text]
    assert [place.file for place in push.places] == [
        "docs/team/ABLAUF.md",
        "docs/team/AUFGABEN.md",
    ]


def test_without_headings_every_paragraph_and_point_counts() -> None:
    assert texts("Erst fragen.\nDann bauen.\n\n- Klein\n- Oft\n\nZuletzt aufräumen.\n") == [
        "Erst fragen. Dann bauen.",
        "Klein",
        "Oft",
        "Zuletzt aufräumen.",
    ]


@pytest.mark.parametrize("text", ["", "\n \n", "#\n", "---\n***\n", "<!-- -->\n"])
def test_an_empty_file_has_none(text: str) -> None:
    assert found(text) == ()


@pytest.mark.parametrize(
    ("text", "rules"),
    [
        ("| Was | Wie |\n| --- | --- |\n| Bild | groß | sehr |", ["Was: Bild; Wie: groß; sehr"]),
        ("| Was | Wie |\n| --- | --- |", ["Was; Wie"]),
        ("| | |\n| --- | --- |\n| | |\n| Bild | |", ["Bild"]),
        (
            "| Was | Wie |\n| --- | --- |\n| Bild |\n| Ton | |",
            ["Was: Bild; Wie: –", "Was: Ton; Wie: –"],
        ),
        (
            "| Was | Wie |\n| --- | --- |\n| Bild |\n| Ton | laut |",
            ["Was: Bild", "Was: Ton; Wie: laut"],
        ),
        ("| Was |\n| --- |\n| Bild |\nDanach.\n", ["Was: Bild", "Danach."]),
        ("| Was | Wie |\n| --- | --- |\n| a | b |\n\nSatz mit | Strich.", None),
    ],
)
def test_a_table_gives_one_for_every_row(text: str, rules: list[str] | None) -> None:
    assert texts(text) == (rules or ["Was: a; Wie: b", "Satz mit | Strich."])


LIMITS = "| Was | Grenze |\n| --- | --- |\n"


@pytest.mark.parametrize(
    "table",
    [
        LIMITS + "| Texturen <!-- früher 2048 px --> | 1024 px |",
        LIMITS + "<!-- früher 2048 px -->\n| Texturen | 1024 px |",
        "| Was | Grenze |\n| --- | --- | <!-- früher 2048 px -->\n| Texturen | 1024 px |",
        "| Was <!-- früher 2048 px --> | Grenze |\n| --- | --- |\n| Texturen | 1024 px |",
    ],
)
def test_a_comment_in_a_table_stays_and_the_columns_are_no_rule(table: str) -> None:
    kept = found(f"{table}\n| Klänge | 3 s |\n")
    assert [(each.text, each.handled) for each in kept] == [
        ("früher 2048 px", Handled.COMMENT),
        ("Was: Texturen; Grenze: 1024 px", None),
        ("Was: Klänge; Grenze: 3 s", None),
    ]


def test_a_comment_in_a_heading_stays_too() -> None:
    kept = found("## Arbeiten <!-- gilt erst ab Mai -->\n- Erst fragen.\n")
    assert [(each.text, each.handled, each.places[0].headings) for each in kept] == [
        ("gilt erst ab Mai", Handled.COMMENT, ("Arbeiten",)),
        ("Erst fragen.", None, ("Arbeiten",)),
    ]


@pytest.mark.parametrize("below", ["", "###\n", "### <!-- -->\n"])
def test_a_comment_is_no_part_of_a_heading_that_is_the_sentence(below: str) -> None:
    kept = found(f"## Nie pushen <!-- außer am Freitag -->\n{below}")
    assert [(each.text, each.handled) for each in kept] == [
        ("außer am Freitag", Handled.COMMENT),
        ("Nie pushen", None),
    ]


def test_a_heading_is_read_plainly_unless_a_word_were_lost() -> None:
    text = "# **Arbeiten**\n- a\n# ~~Alt~~ Neu\n- b\n# [Wiki](hafen.md)\n- c\n"
    assert [each.places[0].headings for each in found(text)] == [
        ("Arbeiten",),
        ("~~Alt~~ Neu",),
        ("[Wiki](hafen.md)",),
    ]


@pytest.mark.parametrize(
    ("text", "handled"),
    [
        ("- ~~Freitags nie pushen.~~", Handled.STRUCK),
        ("- **~~Freitags nie pushen.~~**\n  - ~~Montags auch nicht.~~", Handled.STRUCK),
        ("Vor dem Commit:\n- ~~Lint~~", Handled.STRUCK),
        ("## ~~Freitags nie pushen~~", Handled.STRUCK),
        ("| Was | Grenze |\n| --- | --- |\n| ~~Texturen~~ | ~~1024 px~~ |", Handled.STRUCK),
        ("| Was | Grenze |\n| --- | --- |\n| ~~Texturen~~ | |", Handled.STRUCK),
        ("| Was | Grenze |\n| --- | --- |\n| Texturen | ~~1024 px~~ 2048 px |", None),
        ("- ~~Freitags~~ Nie pushen.", None),
        ("- `~~so~~` streicht man durch.", None),
        ("***\n\n- ...", None),
    ],
)
def test_what_is_struck_out_no_longer_counts(text: str, handled: Handled | None) -> None:
    assert [each.handled for each in found(text)] == [handled]


def test_a_column_is_read_plainly_unless_a_word_were_lost() -> None:
    table = "| **Was** | ~~Alt~~ Grenze | [Wer](rollen.md) |\n| --- | --- | --- |\n| a | b | c |"
    assert texts(table) == ["Was: a; ~~Alt~~ Grenze: b; [Wer](rollen.md): c"]


def test_a_heading_with_nothing_under_it_is_the_sentence_itself() -> None:
    kept = found("# Ablauf\n## Nie auf `main` pushen\n## Bilder\n### Erst fragen\n---\n")
    assert [(each.text, each.places[0].headings) for each in kept] == [
        ("Nie auf `main` pushen", ("Ablauf",)),
        ("Erst fragen", ("Ablauf", "Bilder")),
    ]
    assert found("## Rückblick\n")[0].handled is Handled.MEETING


def test_a_sentence_with_a_colon_stands_before_every_point_of_its_list() -> None:
    assert texts("Vor dem Commit:\n\n- Tests\n- Lint\n\nDanach:\n\nAufhören.") == [
        "Vor dem Commit: Tests",
        "Vor dem Commit: Lint",
        "Danach:",
        "Aufhören.",
    ]
    assert texts("Vor dem Commit:\n<!-- alt -->\n- Tests") == ["alt", "Vor dem Commit: Tests"]


def test_a_long_one_is_cut_between_sentences() -> None:
    sentence = "Dieser Satz hat genau vierzig Zeichen hier. "
    pieces = passages([RuleFile(PROCEDURE_FILE, sentence * 5)], 100)
    assert [len(each.text) for each in pieces] == [87, 43]  # Zweimal dieselben zwei.


def test_a_long_word_is_cut_too() -> None:
    [first, second, third] = passages([RuleFile(PROCEDURE_FILE, f"kurz {'x' * 14}")], 10)
    assert (first.text, second.text, third.text) == ("kurz", "x" * 10, "x" * 4)


@pytest.mark.parametrize(
    ("text", "handled"),
    [
        ("Never more than three sessions work at once.", Handled.AT_ONCE),
        ("Es arbeiten gleichzeitig nur zwei Leute.", Handled.AT_ONCE),
        ("Zwei Leute sehen sich jedes Bild an.", None),
        ("Aufgaben stehen in AUFGABEN.md.", Handled.BOARD),
        ("Die Leitung schreibt RUECKBLICK.md.", Handled.MEETING),
        ("| Rolle | Aufgabe |\n| --- | --- |\n| Ton | macht Klänge |", Handled.ROLES),
        ("| Role | Task |\n| --- | --- |\n| Sound | makes sounds |", Handled.ROLES),
        ("| Rolle | Farbe |\n| --- | --- |\n| Ton | blau |", None),
        ("## Roles\nThe lead hands out work.", Handled.ROLES),
        ("## Who does what\nThe lead hands out work.", Handled.ROLES),
        ("## Review\nAfter five tasks.", Handled.MEETING),
        ("## Handover\nWrite it down.", Handled.HANDOVER),
        ("## Notice board\nLook at it.", Handled.BOARD),
        ("## Review of pictures\nThe user looks first.", None),
        ("# Übergabe\n", Handled.HANDOVER),
        ("# Arbeiten\nKlein.\n# Übergaben\nAufschreiben.", Handled.HANDOVER),
    ],
)
def test_what_the_office_takes_care_of(text: str, handled: Handled | None) -> None:
    assert [each.handled for each in found(text)][-1:] == [handled]


@pytest.mark.parametrize(
    "text",
    [
        "Höchstens sechs Sitzungen arbeiten gleichzeitig.",
        "Nur eine Rolle arbeitet gleichzeitig.",
        "Höchstens vier arbeiten gleichzeitig.",
        "Es arbeiten höchstens vier gleichzeitig.",
        "Gleichzeitig arbeiten höchstens vier Leute.",
        "Es arbeiten nie gleichzeitig mehr als vier Sitzungen.",
        "Weil der Speicher nicht reicht, arbeiten höchstens vier Sitzungen gleichzeitig.",
        "Höchstens vier Sitzungen arbeiten gleichzeitig, sonst reicht der Speicher nicht.",
        "Never run more than four sessions at once.",
        "At most six sessions work at the same time.",
        "No more than four people at once.",
    ],
)
def test_how_many_work_at_once_is_up_to_the_office(text: str) -> None:
    assert [each.handled for each in found(text)] == [Handled.AT_ONCE]


@pytest.mark.parametrize(
    "text",
    [
        "Höchstens zwei Blender gleichzeitig.",
        "Eine Sitzung öffnet höchstens zwei Blender gleichzeitig.",
        "Zwei Sitzungen öffnen **höchstens** zwei Blender gleichzeitig.",
        "Sie wählt höchstens eine neue Änderung aus, auch bei mehreren gleichzeitig.",
        "Eine Rolle ändert nie zwei Szenen gleichzeitig.",
        "Zwei Sitzungen bearbeiten nie gleichzeitig dieselbe Szene.",
        "Gleichzeitig arbeiten nie zwei Leute an einer Szene.",
        "Two sessions never edit the same scene at the same time.",
        "No two sessions edit the same scene at once.",
        "At most two Blender windows at once.",
        "A session opens at most two Blender windows at the same time.",
    ],
)
def test_how_many_of_something_else_is_a_rule(text: str) -> None:
    assert [each.handled for each in found(text)] == [None]


@pytest.mark.parametrize(
    ("title", "check", "section"),
    [
        ("Übergabe: Leitung (Stand 12. März)", "So prüft die Leitung", "Übergaben"),
        ("Handover: lead (as of 12 March)", "How the lead checks", "Handovers"),
    ],
)
def test_the_name_of_a_file_says_nothing_about_what_is_in_it(
    title: str, check: str, section: str
) -> None:
    kept = found(f"# {title}\n\nKlein.\n\n## {check}\n- Oft.\n\n## {section}\n- Kurz.\n", LEAD_FILE)
    assert [(each.text, each.handled) for each in kept] == [
        ("Klein.", None),
        ("Oft.", None),
        ("Kurz.", Handled.HANDOVER),
    ]
    assert kept[1].places[0].headings == (title, check)


@pytest.mark.parametrize(
    ("title", "rule"),
    [
        ("Offene Absprachen", "Gilt weiter: nie nachts."),
        ("Noch offene Vereinbarungen (2)", "Für alle: nie nachts."),
        ("Open agreements", "Still applies: never at night."),
    ],
)
def test_what_is_still_open_is_often_only_a_note(title: str, rule: str) -> None:
    kept = found(f"# Aufgaben\n\n## {title}\n- Kran: Montag.\n- {rule}\n", TASK_FILE)
    assert [(each.text, each.handled) for each in kept] == [
        ("Kran: Montag.", Handled.OPEN),
        (rule, None),
    ]


@pytest.mark.parametrize(
    ("title", "label"),
    [("Offene Absprachen", "Gilt weiter, für alle"), ("Open agreements", "For everyone")],
)
def test_a_label_among_the_open_ones_says_what_is_a_rule(title: str, label: str) -> None:
    """Steht das Wort über „Offene Absprachen“, sagt es nichts über die einzelnen."""
    sheet = f"## Regeln\n### {title}\n- Kran: Montag.\n\n**{label}:**\n\n- Nie nachts.\n"
    assert [(each.text, each.handled) for each in found(sheet, TASK_FILE)] == [
        ("Kran: Montag.", Handled.OPEN),
        ("Nie nachts.", None),
    ]


HEADS = (
    """# Aufgaben

**Stand:** Der Kran ist in der Regel fertig.
**Gilt weiter, für alle:** Höchstens zwei Aufgaben je Rolle.
**Regel:** Nie nachts.

- Gelten weiterhin: die Farben.
- Der Kran quietscht.

**Für alle:**

- Klein bleiben.

**Notizen:**

- Möwen zählen.

## In Arbeit

**Für alle:**

- Kran

## Ideen

- Regeln für Möwen
""",
    """# Tasks

**State:** As a rule the crane is done.
**Still applies, for everyone:** At most two tasks per role.
**Rule:** Never at night.

- Always apply: the colours.
- The crane squeaks.

**For all:**

- Stay small.

**Notes:**

- Count gulls.

## In Arbeit

**For all:**

- Crane

## Ideen

- Rules for gulls
""",
)


@pytest.mark.parametrize("text", HEADS)
def test_what_calls_itself_a_rule_above_the_tasks_counts(text: str) -> None:
    """Und was dort sonst steht, nennt die Vorschau wenigstens."""
    kept = found(text, TASK_FILE)
    lines = text.splitlines()
    assert [each.text for each in kept] == [
        *lines[3:5],
        *(line.removeprefix("- ") for line in (lines[6], lines[11])),
    ]
    assert {(each.handled, each.reading) for each in kept} == {(None, READING)}
    files = [RuleFile(PROCEDURE_FILE, "Klein."), RuleFile(TASK_FILE, text)]
    assert beside(files) == Beside("docs/team/AUFGABEN.md", True, ("In Arbeit", "Ideen"))


def test_where_only_rules_are_nothing_stands_beside_them() -> None:
    assert beside([RuleFile(PROCEDURE_FILE, "# Ablauf\n\nVorweg.")]) is None
    assert beside([RuleFile(TASK_FILE, "# Aufgaben\n\n## Regeln\n- Klein.")]) is None
    tasks = RuleFile(TASK_FILE, "## In Arbeit\n- Kran")
    assert beside([tasks]) == Beside("docs/team/AUFGABEN.md", False, ("In Arbeit",))


def test_a_rule_also_said_elsewhere_was_always_there_to_see() -> None:
    sheet = "# Aufgaben\n\nFür alle: klein.\n\n## Regeln\n- Für alle: klein.\n- Oft.\n"
    assert [each.reading for each in found(sheet, TASK_FILE)] == [1, 1]


def test_said_for_the_team_and_somewhere_else_it_stays_a_rule() -> None:
    [one] = found("## Rollen\n- Erst fragen.\n\n## Arbeiten\n- Erst fragen.\n")
    assert one.handled is None
    assert len(one.places) == 2


def test_of_the_tasks_only_the_rules_count() -> None:
    sheet = "# Aufgaben\n\nVorweg.\n\n## Agreements\n- Ask first.\n\n## In Arbeit\n- Kran\n"
    assert texts(sheet, TASK_FILE) == ["Ask first."]
    assert texts(sheet, LEAD_FILE) == ["Vorweg.", "Ask first.", "Kran"]


def test_what_moves_or_wraps_differently_is_not_new() -> None:
    before = found("## Arbeiten\n- Erst fragen,\n  dann bauen.\n- Klein\n")
    after = found("## Anders\nErst fragen, dann  bauen.\n\n- Groß\n")
    assert [each.text for each in unseen(after, {each.key for each in before})] == ["Groß"]


def test_what_an_older_reading_missed_is_not_new() -> None:
    sheet = found("Für alle: klein.\n\n## Regeln\n- Oft.\n", TASK_FILE)
    assert [each.text for each in unseen(sheet, ())] == ["Für alle: klein.", "Oft."]
    assert [each.text for each in unseen(sheet, (), reading=1)] == ["Oft."]


@given(st.sampled_from(HEADS), st.data())
def test_every_word_of_the_tasks_is_shown_or_named(text: str, data: st.DataObject) -> None:
    """Was die Vorschau nicht zeigt, steht in einem Abschnitt, den sie nennt, oder im Kopf."""
    lines = [line for line in text.splitlines() if data.draw(st.booleans())]
    file = RuleFile(TASK_FILE, "\n".join(lines))
    shown = " ".join(each.text for each in passages([file], LONGEST))
    hidden = [line for line in lines if line.startswith("- ") and line[2:] not in shown]
    more = beside([file])
    assert not hidden or (more and (more.head or more.sections))


FRAGMENTS: tuple[Callable[[str], str], ...] = (
    lambda word: f"# {word}",
    lambda word: f"### {word} ###",
    lambda word: word,
    lambda word: f"{word}:",
    lambda word: f"**{word}:**",
    lambda word: f"- {word}",
    lambda word: f"  - {word}:",
    lambda word: f"   {word}",
    lambda word: f"1. {word}",
    lambda word: f"> {word}",
    lambda word: f"| {word} | b |",
    lambda word: f"a | {word}",
    lambda word: f"```\n{word}\n```",
    lambda word: f"<!-- {word} -->",
    lambda word: f"## {word} <!-- {word}verborgen -->",
    lambda word: f"**{word}<!-- {word}verborgen -->:**",
    lambda word: f"## ~~{word}~~ neu",
    lambda word: f"| Was | {word} |\n| --- | --- |\n| Bild <!-- {word}verborgen --> | b |",
    lambda word: f"| ~~{word}~~ neu | [b]({word}adresse) |\n| --- | --- |\n| c | d |",
    lambda word: f"| Was | Wie |\n| --- | --- |\n<!-- {word} -->\n| Bild | b |",
    lambda word: f"~~{word}~~ [x]({word}.md)",
    lambda _: "| --- | --- |",
    lambda _: "",
    lambda _: "---",
    lambda _: "```",
    lambda _: "<!--",
)


@given(st.lists(st.sampled_from(FRAGMENTS), max_size=14), st.integers(20, 60))
def test_no_word_is_lost(fragments: list[Callable[[str], str]], longest: int) -> None:
    """Jedes steht in einem Absatz oder in einer der Überschriften darüber."""
    text = "\n".join(make(f"wort{at}") for at, make in enumerate(fragments))
    kept = passages([RuleFile(PROCEDURE_FILE, text)], longest)
    titles = [title for each in kept for place in each.places for title in place.headings]
    said = " ".join([*titles, *(each.text for each in kept)])
    assert set(re.findall(r"wort\w+", text)) <= set(re.findall(r"wort\w+", said))
    assert all(0 < len(each.text) <= longest for each in kept)
    assert len({each.key for each in kept}) == len(kept)


def test_only_what_is_there_is_read(tmp_path: Path) -> None:
    assert reader(tmp_path) == ()
    file = tmp_path / "docs" / PROCEDURE_FILE
    file.parent.mkdir(parents=True)
    file.write_text("Erst fragen.", encoding="utf-8")
    assert reader(tmp_path) == (RuleFile(PROCEDURE_FILE, "Erst fragen."),)
    assert "Erst" not in repr(reader(tmp_path))  # Nichts davon gerät ins Protokoll.


def test_one_that_cannot_be_read_is_not_passed_over() -> None:
    def locked(path: Path) -> object:
        raise PermissionError(path)

    files = RuleFiles(lambda each: ProjectFiles(Path(each), locked))  # pyright: ignore[reportArgumentType]
    with pytest.raises(SheetUnreadableError):
        files.read(str(SAMPLE))
