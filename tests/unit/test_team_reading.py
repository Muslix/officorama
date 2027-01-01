"""Was in den einzelnen Team-Dateien steht, soweit es die Beispieldateien nicht schon zeigen."""

from datetime import UTC, datetime

import pytest

from officorama.shared.language import Language
from officorama.team.domain.board import read_board
from officorama.team.domain.decisions import read_decisions
from officorama.team.domain.meeting import (
    read_checks,
    read_rounds,
)
from officorama.team.domain.procedure import Job, Procedure, Role, read_procedure
from officorama.team.domain.tasks import TaskList, counted_in, read_tasks
from officorama.team.domain.team import Check, Plan, Round, Stage, Task

NOON = datetime(2026, 12, 28, 12, tzinfo=UTC)
CHANGED = NOON


def task(number: str, title: str, stage: Stage = Stage.RUNNING, who: str = "") -> Task:
    return Task(number, title, who, "", "", stage)


def running(cell: str, other: str = "") -> Task:
    text = f"## In Arbeit\n|Aufgabe|Braucht|\n|---|---|\n|{cell}|{other}|"
    [found] = read_tasks(text, NOON).tasks
    return found


@pytest.mark.parametrize(
    ("cell", "title", "times"),
    [
        ("Kran", "Kran", 0),
        ("Kran wieder offen (2)", "Kran", 2),
        ("Kran – **wieder offen (2)**", "Kran", 2),
        ("Kran (wieder offen, 26.12.)", "Kran", 1),
        ("Kran (wieder offen 2 mal)", "Kran", 2),
        ("Kran (wieder offen (3)) am Kai", "Kran am Kai", 3),
        ("Wieder offen 2x: Kran", "Kran", 2),
        ("Kran, wieder offen", "Kran", 1),
    ],
)
def test_a_reopened_task_says_how_often(cell: str, title: str, times: int) -> None:
    found = running(cell)
    assert (found.title, found.reopened) == (title, times)


def test_reopened_may_stand_in_another_column_but_a_sentence_does_not_count() -> None:
    assert running("Kran", "12, wieder offen (4)").reopened == 4
    assert running("Kran", "bis 12 wieder offen ist").reopened == 0


@pytest.mark.parametrize(
    ("head", "number"),
    [
        ("Fertige Aufgaben seit dem letzten Rückblick: **4**", 4),
        ("- Fertige Aufgaben seit Rückblick: vier von fünf", 4),
        ("Fertige Aufgaben seit Rückblick 2: **4**", 4),
        ("Fertige Aufgaben seit dem letzten Rückblick (28.12.2026): **4**", 4),
        ("Fertige Aufgaben seit dem letzten Rückblick (Stand 14:30): **4**.", 4),
        ("Fertige Aufgaben seit dem letzten Rückblick (4)", 4),
        ("|Fertige Aufgaben seit dem letzten Rückblick|4|", 4),
        ("Fertige Aufgaben seit dem letzten Rückblick am 28.12.2026", None),
        ("Fertige Aufgaben seit dem letzten Rückblick: 28.12.2026", None),
        ("## Fertige Aufgaben seit Rückblick 2", None),
        ("Fertige Aufgaben seit dem letzten Rückblick: siehe unten", None),
        ("", None),
    ],
)
def test_a_line_that_counts_finished_tasks_is_known(head: str, number: int | None) -> None:
    assert counted_in(head) == number


def test_sections_without_a_table_are_empty() -> None:
    text = "# Aufgaben\n\n## Fragen an den Nutzer\n\nKeine.\n\n## In Arbeit\n\n## Als Nächstes"
    assert read_tasks(text, NOON) == TaskList()
    assert read_tasks("", NOON) == TaskList()


@pytest.mark.parametrize(
    "heading",
    [
        "Fragen",
        "Fragen (1)",
        "2. Fragen",
        "Offene Fragen",
        "3. Offene Fragen (1 offen)",
        "Fragen an dich",
        "Offene Fragen an den Nutzer: 1",
    ],
)
def test_questions_to_the_user_are_found(heading: str) -> None:
    text = f"## {heading}\n|Frage|\n|---|\n|Bei Sturm?|"
    assert [question.text for question in read_tasks(text, NOON).questions] == ["Bei Sturm?"]


@pytest.mark.parametrize(
    "heading", ["Fragen an die Leitung", "Offene Fragen an die Leitung", "Beantwortete Fragen"]
)
def test_questions_to_others_are_not_for_the_user(heading: str) -> None:
    assert read_tasks(f"## {heading}\n|Frage|\n|---|\n|Bei Sturm?|", NOON).questions == ()


TABLE = "|Frage|\n|---|\n"


@pytest.mark.parametrize(
    "text",
    [
        "**Fragen an den Nutzer:** bitte bald\n**Wichtig:** F1 zuerst.\n\n" + TABLE,
        "## Fragen an den Nutzer\n**Wichtig:** F1 zuerst.\n**Hafen:**\n" + TABLE,
        "## Fragen\n### Beantwortet\n|Frage|\n|---|\n|Alt?|\n### Zum Hafen\n" + TABLE,
        "## Fragen\n### Noch nicht beantwortet\n" + TABLE,
        "## Fragen\n**Beantwortet:** F3 mit ja.\n" + TABLE,
        "## Fragen\n**Beantwortet**\n|Frage|\n|---|\n|Alt?|\n\n**Offen**\n" + TABLE,
    ],
)
def test_a_remark_does_not_hide_a_question(text: str) -> None:
    found = read_tasks(f"{text}|Bei Sturm?|", NOON).questions
    assert [question.text for question in found] == ["Bei Sturm?"]


@pytest.mark.parametrize(
    "between",
    [
        "### Beantwortet",
        "### Beantwortet (2)\n#### Zum Hafen",
        "### Schon beantwortete Fragen",
        "### 2. Erledigt",
        "### Geklärt",
        "**Beantwortet:**",
        "**Bereits entschieden**",
    ],
)
def test_answered_questions_are_not_open(between: str) -> None:
    text = f"## Fragen an den Nutzer\n{TABLE}|Bei Sturm?|\n\n{between}\n\n{TABLE}|Bei Nebel?|"
    assert [question.text for question in read_tasks(text, NOON).questions] == ["Bei Sturm?"]


@pytest.mark.parametrize(
    ("before", "found"),
    [
        ("keine\n\n**Fragen an die Leitung:**", []),
        (f"\n{TABLE}|Bei Sturm?|\n\n**Fragen an die Leitung:** bis Freitag", ["Bei Sturm?"]),
    ],
)
def test_the_next_label_with_a_table_ends_the_questions(before: str, found: list[str]) -> None:
    text = f"**Fragen an den Nutzer:** {before}\n{TABLE}|Bei Nebel?|"
    assert [question.text for question in read_tasks(text, NOON).questions] == found


def test_only_questions_can_be_answered() -> None:
    text = "## In Arbeit\n### Erledigt\n|Aufgabe|\n|---|\n|Kran|"
    assert [task.title for task in read_tasks(text, NOON).tasks] == ["Kran"]


@pytest.mark.parametrize(
    ("heading", "found"),
    [
        ("Fertig", 1),
        ("Fertig (2)", 1),
        ("4. Fertig", 1),
        ("Fertig seit Rückblick 2", 1),
        ("Fertige Aufgaben seit Rückblick 2", 1),
        ("Fertig bis Rückblick 1", 0),
        ("Früher fertig", 0),
    ],
)
def test_done_tasks_are_found(heading: str, found: int) -> None:
    text = f"## {heading}\n|Aufgabe|\n|---|\n|Kran|"
    assert [task.stage for task in read_tasks(text, NOON).tasks] == [Stage.DONE] * found


def planned(*rows: str, more: str = "") -> TaskList:
    """„In Arbeit“ je Person, dazu die Aufgaben 1, 1b und 12, und 9 ist schon fertig."""
    head = "|Nr.|Aufgabe|Wer|\n|---|---|---|\n"
    return read_tasks(
        "## In Arbeit\n|Wer|Läuft|Danach|\n|---|---|---|\n"
        + "".join(f"|{row}|\n" for row in rows)
        + f"\n{more}\n## Als Nächstes\n{head}|1|Kran|Spiel|\n|1b|Haken|Spiel|\n|12|Turm||\n"
        + f"\n## Fertig\n{head}|9|Kai|Spiel|",
        NOON,
    )


def on(found: TaskList, stage: Stage) -> list[tuple[str, str]]:
    return [(task.number, task.who) for task in found.tasks if task.stage is stage]


@pytest.mark.parametrize(
    ("cell", "numbers"),
    [
        ("1", ["1"]),
        ("**1**", ["1"]),
        ("1.", ["1"]),
        ("#12", ["12"]),
        ("Nr. 12, Branch von `main`", ["12"]),
        ("Aufgabe 1B: der Haken", ["1b"]),
        ("1 (eigene Skripte, dann 12)", ["1"]),
        ("1 – nur die Probe", ["1"]),
        ("1 und 12", ["1", "12"]),
        ("Aufgaben 12, 1b und danach 1", ["12", "1b"]),
        ("1 + 99", ["1"]),
        ("~~1~~ 12", ["12"]),
        ("99", []),
        ("1c", []),
        ("1.5 Stunden Pause", []),
        ("12:30 Uhr weiter", []),
        ("1-mal durchatmen", []),
        ("Pause, weil 12 noch fehlt", []),
        ("–", []),
        ("", []),
    ],
)
def test_the_number_in_front_says_which_task_runs(cell: str, numbers: list[str]) -> None:
    found = planned(f"Grafik|{cell}|")
    assert on(found, Stage.RUNNING) == [(number, "Grafik") for number in numbers]
    assert sorted(number for number, _ in on(found, Stage.NEXT)) == sorted(
        {"1", "1b", "12"} - set(numbers)
    )


@pytest.mark.parametrize(
    ("cell", "plan"),
    [
        ("Pause, weil **12** fehlt", Plan("Grafik", "", "Pause, weil 12 fehlt", "")),
        ("99", Plan("Grafik", "", "99", "")),
        ("nichts", Plan("Grafik", "", "", "")),
        ("–", Plan("Grafik", "", "", "")),
        ("12 und 1", Plan("Grafik", "12", "Turm", "")),
    ],
)
def test_without_a_known_number_the_text_counts(cell: str, plan: Plan) -> None:
    assert planned(f"Grafik|{cell}|noch nichts").plans == (plan,)


def test_a_task_of_two_stands_there_once_with_both() -> None:
    found = planned("Spiel|1|", "Grafik|1|", "Grafik|1|", "|12|")
    # Fehlt „Wer“, bleibt es bei dem, der bei der Aufgabe steht.
    assert on(found, Stage.RUNNING) == [("1", "Spiel, Grafik"), ("12", "")]
    assert [plan.who for plan in found.plans] == ["Spiel", "Grafik", "Grafik"]


def test_a_finished_task_stays_finished_although_somebody_looks_at_it() -> None:
    found = planned("Tester|9|1")
    assert (on(found, Stage.DONE), on(found, Stage.RUNNING)) == ([("9", "Spiel")], [])
    assert found.plans == (Plan("Tester", "9", "Kai", "1"),)


def test_both_ways_of_writing_may_stand_below_each_other() -> None:
    more = "|Nr.|Aufgabe|Wer|\n|---|---|---|\n|3|Boot|Tester|\n|1|Kran|Spiel|\n"
    found = planned("Grafik|1|", more=more)
    assert on(found, Stage.RUNNING) == [("3", "Tester"), ("1", "Grafik")]
    assert [number for number, _ in on(found, Stage.NEXT)] == ["1b", "12"]


def test_two_tasks_with_the_same_number_do_not_swallow_each_other() -> None:
    table = "## Als Nächstes\n|Nr.|Aufgabe|\n|---|---|\n|1|Kran|\n|1|Turm|\n"
    text = f"{table}## In Arbeit\n|Wer|Läuft|\n|---|---|\n|Spiel|1|"
    assert [(task.title, task.stage) for task in read_tasks(text, NOON).tasks] == [
        ("Turm", Stage.NEXT),
        ("Kran", Stage.RUNNING),
    ]


def test_since_when_a_task_runs_is_not_what_runs() -> None:
    text = "## In Arbeit\n|Nr.|Aufgabe|Wer|Läuft seit|\n|---|---|---|---|\n|1|Kran|Spiel|12:30|"
    found = read_tasks(text, NOON)
    assert (on(found, Stage.RUNNING), found.plans) == ([("1", "Spiel")], ())


HEAD = "|Nr.|Aufgabe|Wer|\n|---|---|---|\n"


@pytest.mark.parametrize(
    ("text", "unread"),
    [
        ("## In Arbeit\n|Person|Gerade|\n|---|---|\n|Grafik|1|", ("In Arbeit",)),
        # Ohne „Wer“ weiß niemand, wer da Pause macht.
        ("## In Arbeit\n|Rolle|Läuft|\n|---|---|\n|Grafik|Pause|", ("In Arbeit",)),
        (f"## In Arbeit\n{HEAD}|1||Grafik|", ("In Arbeit",)),
        ("## In Arbeit\n|Wer|Läuft|\n|Grafik|1|", ("In Arbeit",)),
        (
            "## Fragen\n|Nr.|Worum|\n|---|---|\n|1|Sturm|\n"
            "## Als Nächstes\n|Was|\n|---|\n|Kran|\n## Fertig\n|Was|\n|---|\n|Kai|",
            ("Fragen an den Nutzer", "Als Nächstes", "Fertig seit dem letzten Rückblick"),
        ),
        ("## Fragen\n|Nr.|Aufgabe|\n|---|---|\n|1|Sturm|", ("Fragen an den Nutzer",)),
        ("## Als Nächstes\n|Wer|Läuft|\n|---|---|\n|Grafik|Turm|", ("Als Nächstes",)),
        # Eine verstandene daneben hilft der anderen nicht.
        (f"## In Arbeit\n{HEAD}|1|Kran|Spiel|\n\n|Was|\n|---|\n|Turm|", ("In Arbeit",)),
        (f"## In Arbeit\n{HEAD}|1|Kran|Spiel|\n|2||Grafik|", ()),
        (f"## In Arbeit\n{HEAD}|–|keine|–|\n||||", ()),
        (f"## In Arbeit\n{HEAD}|1|||", ()),
        (f"## In Arbeit\n{HEAD}|1|~~Kran~~|Spiel|", ()),
        (f"## In Arbeit\n{HEAD}", ()),
        ("## In Arbeit\n|Wer|Läuft|\n|---|---|\n|Grafik||", ()),
        ("## In Arbeit\n|Person|Gerade|\n|---|---|\n| – | |", ()),
        ("## In Arbeit\n|Pause bis morgen|", ()),
        ("## In Arbeit\nGrafik | Kran\nSpiel | Turm", ()),
        ("## Regeln\n|Was|\n|---|\n|Leise sein|", ()),
    ],
)
def test_a_filled_table_that_says_nothing_to_us_is_named(
    text: str, unread: tuple[str, ...]
) -> None:
    assert read_tasks(text, NOON).unread == unread


@pytest.mark.parametrize(
    ("cell", "answers", "further"),
    [
        ("Ja, löschen / Nein, behalten", ("Ja, löschen", "Nein, behalten"), ()),
        ("**Ja** / `docs/spiel` und/oder nichts", ("Ja", "docs/spiel und/oder nichts"), ()),
        ("Ja", ("Ja",), ()),
        ("Keine / Eine", ("Keine", "Eine"), ()),
        ("Ja / Nein / Ja / ", ("Ja", "Nein"), ()),
        ("A / B / C / D", ("A", "B", "C", "D"), ()),
        ("A / B / C / D / E / F", ("A", "B", "C", "D"), ("E", "F")),
        ("–", (), ()),
        ("keine", (), ()),
        ("", (), ()),
        (" / ", (), ()),
    ],
)
def test_a_question_offers_the_answers_of_its_column(
    cell: str, answers: tuple[str, ...], further: tuple[str, ...]
) -> None:
    text = f"## Fragen\n|Frage|Antworten|Empfehlung|\n|---|---|---|\n|Weg damit?|{cell}|Ja|"
    [question] = read_tasks(text, NOON).questions
    assert (question.answers, question.further) == (answers, further)
    assert question.recommendation == "Ja"


@pytest.mark.parametrize("recommendation", ["", "–", "keine"])
def test_without_the_column_nothing_is_guessed_from_the_question(recommendation: str) -> None:
    text = f"## Fragen\n|Frage|Empfehlung|\n|---|---|\n|Rot / Blau oder Grün?|{recommendation}|"
    [question] = read_tasks(text, NOON).questions
    assert (question.answers, question.further, question.recommendation) == ((), (), "")


def test_a_note_needs_a_technique() -> None:
    assert read_board("|Technik|Von|\n|---|---|\n| keine | Spiel |") == ()
    assert read_board("Noch leer.") == ()


@pytest.mark.parametrize(
    ("heading", "language"),
    [
        ("Nummer 2, 23.12.2026", Language.GERMAN),
        ("Rückblick 2 (23.12.2026)", Language.GERMAN),
        ("**Runde 2** – 23.12.2026 (abends)", Language.GERMAN),
        ("Nr. 2, 2026-12-23", Language.GERMAN),
        ("Number 2, 2026-12-23", Language.ENGLISH),
        ("Review 2 (2026-12-23)", Language.ENGLISH),
    ],
)
def test_a_round_has_a_number_a_day_and_a_language(heading: str, language: Language) -> None:
    [found] = read_rounds(f"## {heading}\n", CHANGED)
    assert found == Round(2, datetime(2026, 12, 23, tzinfo=UTC), language=language)


@pytest.mark.parametrize(
    ("day", "held"),
    [
        ("28.12.2026", CHANGED),
        ("29.12.2026", CHANGED),  # verschrieben: Er kann nicht nach der Änderung gewesen sein
        ("23.12.2026", datetime(2026, 12, 23, tzinfo=UTC)),
        ("(3. 1. 2026)", datetime(2026, 1, 3, tzinfo=UTC)),
        ("2026-12-23, abends", datetime(2026, 12, 23, tzinfo=UTC)),
        ("31.02.2026", CHANGED),
        ("gestern", CHANGED),
    ],
)
def test_a_round_was_when_the_file_changed_or_on_the_day_it_says(day: str, held: datetime) -> None:
    [found] = read_rounds(f"## Nummer 2, {day}\n", CHANGED)
    assert found.held == held


@pytest.mark.parametrize(
    "heading", ["Rückblick 28.12.2026", "Rückblick 2026", "Änderung für Runde 3", "Regeln"]
)
def test_other_headings_are_no_round(heading: str) -> None:
    assert read_rounds(f"## {heading}\nText", CHANGED) == ()


def test_every_round_is_there_once_in_the_order_of_its_number() -> None:
    text = (
        "## Nummer 10, b\n### Änderung\nneu\n## Nummer 9, a\n### Änderung\nalt\n"
        "## Nummer 9, a\n### Lief gut\nDer Kran.\n### Änderung\ndoch anders\n"
    )
    found = read_rounds(text, CHANGED)
    assert [(each.number, each.good, each.change) for each in found] == [
        (9, "Der Kran.", "doch anders"),
        (10, "", "neu"),
    ]


def test_a_pending_verdict_is_none_yet() -> None:
    text = "|Rückblick|Änderung|Urteil|\n|---|---|---|\n|1|A|offen|\n|2|B|–|\n|3|C|nicht messbar|"
    assert [(each.round, each.verdict) for each in read_checks(text)] == [
        (1, ""),
        (2, ""),
        (3, "nicht messbar"),
    ]
    assert read_checks("|Urteil|\n|---|\n|wirkt|") == (Check(None, "", "", "", "", "wirkt"),)


@pytest.mark.parametrize(
    ("cell", "folder"),
    [
        ("docs/spiel/", "spiel"),
        ("docs\\spiel\\UEBERGABE.md", "spiel"),
        ("spiel", "spiel"),
        ("`docs/teams/spiel` und mehr", "teams/spiel"),
        ("[Spiel](../spiel/UEBERGABE.md#rueckblick)", "spiel"),
        ("[Spiel](<../mein spiel/UEBERGABE.md>)", "mein spiel"),
        ("[Spiel](../mein%20spiel/)", "mein spiel"),
        ("E:\\Hafen\\docs\\spiel", "spiel"),
        ("–", None),
        ("docs/", None),
        ("docs/../../geheim", "geheim"),
        ("docs/spiel/../../../geheim", None),
        ("C:\\Windows", None),
        ("https://beispiel.de/spiel", None),
        ("docs/<ordner>/", None),
    ],
)
def test_the_folder_of_an_old_handover_stays_inside_docs(cell: str, folder: str | None) -> None:
    found = read_procedure(f"|Rolle|Ordner|\n|---|---|\n|Kran|{cell}|")
    # Steht dort nichts, liegt sie vielleicht in dem Ordner, der wie die Rolle heißt.
    assert found.old_folders == {"Kran": tuple(dict.fromkeys((folder or "kran", "kran")))}
    # Für alles andere zählt nur noch der Name.
    assert found.roles == (Role("Kran", "kran"),)


def test_a_column_for_the_handover_goes_before_other_folders() -> None:
    text = "|Rolle|Ordner|Übergabe|\n|---|---|---|\n|Spiel|game/scripts|docs/spiel/UEBERGABE.md|"
    assert read_procedure(text).old_folders == {"Spiel": ("spiel",)}


def test_without_a_column_for_the_handover_the_table_with_the_tasks_counts() -> None:
    text = (
        "|Wann|Rolle|\n|---|---|\n|freitags|Gast|\n\n|Rolle|Aufgabe|\n|---|---|\n|Ton|macht Klänge|"
        "\n|Licht am Kai||\n\n|Aufgabe|Rolle|\n|---|---|\n|putzen|Gast|"
    )
    found = read_procedure(text)
    assert found.roles == (Role("Ton", "ton"), Role("Licht am Kai", "licht-am-kai"))
    assert found.jobs == (Job("Ton", "macht Klänge"), Job("Licht am Kai", ""))
    assert read_procedure("|Rolle|Wann|\n|---|---|\n|Gast|freitags|").roles == ()


@pytest.mark.parametrize("roles_first", [True, False])
@pytest.mark.parametrize(
    "other",
    [
        "|Ordner|Was dort liegt|\n|---|---|\n|docs/ton|Klänge|",
        "|Ordner im Projekt|Größe|\n|---|---|\n|docs/ton|klein|",
        "|Folder|What is in it|\n|---|---|\n|docs/ton|sounds|",
        "|Rolle|Übergabe an|\n|---|---|\n|Ton|Spiel|",
    ],
)
def test_a_column_for_a_folder_does_not_make_it_the_table_of_the_roles(
    other: str, roles_first: bool
) -> None:
    table = "|Rolle|Aufgabe|\n|---|---|\n|Ton|macht Klänge|\n|Spiel|baut|"
    found = read_procedure("\n\n".join((table, other) if roles_first else (other, table)))
    assert found.roles == (Role("Ton", "ton"), Role("Spiel", "spiel"))
    assert found.jobs == (Job("Ton", "macht Klänge"), Job("Spiel", "baut"))
    # „Übergabe an“ ist kein Ordner.
    assert found.old_folders == {"Ton": ("ton",), "Spiel": ("spiel",)}


def test_any_table_may_say_where_a_role_kept_its_handover() -> None:
    text = (
        "|Rolle|Aufgabe|\n|---|---|\n|Ton|macht Klänge|\n\n"
        "|Rolle|Übergabe|\n|---|---|\n|TON|docs/klang/UEBERGABE.md|\n|Gast|docs/gast/|"
    )
    found = read_procedure(text)
    assert found.roles == (Role("Ton", "ton"),)
    assert found.old_folders == {"Ton": ("klang", "ton"), "Gast": ("gast",)}


def test_a_role_counts_once() -> None:
    text = "|Rolle|Ordner|\n|---|---|\n|Spiel|a|\n|SPIEL|b|\n||c|"
    assert read_procedure(text) == Procedure(
        (Role("Spiel", "spiel"),), None, (Job("Spiel", ""),), {"Spiel": ("a", "b", "spiel")}
    )


@pytest.mark.parametrize("column", ["Aufgabe", "Zuständig für", "Was sie macht", "Wofür"])
def test_the_table_says_what_a_role_is_for(column: str) -> None:
    text = f"|Rolle|{column}|Ordner|\n|---|---|---|\n|**Ton**|macht *alle* Geräusche|–|"
    assert read_procedure(text).jobs == (Job("Ton", "macht alle Geräusche"),)


@pytest.mark.parametrize("cell", ["", "–", "hier eintragen, wofür sie da ist"])
def test_a_role_nobody_described_has_no_sentence(cell: str) -> None:
    text = f"|Rolle|Aufgabe|Ordner|\n|---|---|---|\n|Ton|{cell}|docs/ton|"
    assert read_procedure(text).jobs == (Job("Ton", ""),)


def test_only_the_table_of_the_roles_says_which_there_are() -> None:
    text = "|Rolle|Ordner|\n|---|---|\n|Ton|docs/ton|\n\n|Rolle|Wann|\n|---|---|\n|Gast|freitags|"
    assert read_procedure(text).jobs == (Job("Ton", ""),)


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("Nach sieben fertigen Aufgaben gibt es einen Rückblick.", 7),
        ("## Meeting\n\nAlle 4 Aufgaben.", 4),
        ("Rückblick: jeweils nach je acht erledigten Aufgaben", 8),
        ("Nach je drei Aufgaben gibt es einen Rückblick.", 3),
        ("Nach jeweils drei Aufgaben gibt es einen Rückblick.", 3),
        ("Rückblick nach spätestens 12 fertigen Aufgaben", 12),
        ("Rückblick nach 0 Aufgaben", None),
        (
            "Alle zwei Aufgaben räumt die Leitung das Brett auf, "
            "nach drei Aufgaben gibt es einen Rückblick.",
            3,
        ),
        ("Nach drei Aufgaben gibt es einen Rückblick, alle zwei Aufgaben wird aufgeräumt.", 3),
        ("Nach drei Aufgaben gibt es einen Rückblick und alle zwei Aufgaben Kuchen.", 3),
        ("Nach drei Aufgaben, meist freitags, ist Rückblick. Alle zwei Aufgaben Kuchen.", 3),
        ("Aufräumen: alle zwei Aufgaben, Rückblick: nach drei Aufgaben", 3),
        ("Alle zwei Aufgaben ist ein Meeting. Den Rückblick gibt es nach drei Aufgaben.", 3),
        ("## Rückblick\nNach drei Aufgaben. Kuchen gibt es alle zwei Aufgaben.", 3),
        ("Nach zwei Aufgaben ist Pause.", None),
        ("Rückblick nach vielen Aufgaben", None),
        ("", None),
    ],
)
def test_when_a_review_was_due(text: str, number: int | None) -> None:
    assert read_procedure(text).due == number


def test_what_the_user_decided_is_found_wherever_it_stands() -> None:
    text = """# Aufgaben
Entschieden: Der Hafen bleibt bei Sturm offen

Sonst: nichts
## Fragen an dich
| Nr. | Frage | Empfehlung |
| --- | --- | --- |
| F1 | Offen? | Ja |
## Entschieden
- Vier Kräne je Kai
- Vier Kräne je Kai
- –

| Frage | Antwort |
| --- | --- |
| Dürfen Schiffe hupen? | nur mittags |
| Farbe | blau |
### Möwen
Bleiben am Kai.
## Fertig
- Kran
"""
    assert read_decisions(text) == (
        "Der Hafen bleibt bei Sturm offen",
        "Vier Kräne je Kai",
        "Dürfen Schiffe hupen? nur mittags",
        "Farbe: blau",
        "Möwen: Bleiben am Kai.",
    )
    assert read_decisions("") == ()
