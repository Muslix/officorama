"""Was zu welcher Aufgabe gehört, wenn jemand die Datei von Hand geschrieben hat
(docs/spec.md, Abschnitt 3.13)."""

from officorama.team.domain.inventory import Listed, Stock, joined, placed_lines, take_stock
from officorama.team.domain.markdown import LONGEST
from tests.unit.offices import NOON

HEAD = "| Nr. | Aufgabe | Wer | Fertig, wenn … | Braucht |\n| --- | --- | --- | --- | --- |\n"
CRANE = "## Als Nächstes\n\n" + HEAD + "| 12 | Kran dreht sich | Spiel | | |\n"


def stock(text: str) -> Stock:
    return take_stock(text, NOON)


def listed(found: Stock, title: str) -> Listed:
    return next(each for each in found.listed if each.task.title == title)


def about(found: Stock, title: str) -> str:
    """Alle Texte, die an dieser Aufgabe hängen."""
    return joined(listed(found, title).passages)


def rest(found: Stock) -> list[str]:
    return [each.text for each in found.rest]


def test_a_chapter_about_a_task_goes_with_it_whole() -> None:
    text = "\n### Zu 12: Kran dreht sich\n\nErst messen.\n\n#### Warum\n\n"
    text += "| Wind | Winkel |\n| --- | --- |\n| 3 | 7 |\n"
    found = stock(CRANE + text)
    assert about(found, "Kran dreht sich") == (
        "Erst messen.\n\n#### Warum\n\n| Wind | Winkel |\n| --- | --- |\n| 3 | 7 |"
    )
    assert rest(found) == []


def test_a_heading_that_says_more_than_the_title_is_kept() -> None:
    found = stock(CRANE + "\n### Zu 12: nur bei Wind\n\nErst messen.\n")
    assert about(found, "Kran dreht sich") == "**Zu 12: nur bei Wind**\n\nErst messen."
    # Hängt alles darunter an einer Karte, nennt die Überschrift sonst niemand mehr.
    assert rest(stock(CRANE + "\n### Für die Leitung\n\n**12:** Erst messen.\n")) == [
        "### Für die Leitung"
    ]
    assert rest(stock("# Aufgaben vom Hafen\n\n" + CRANE)) == []


def test_a_list_item_goes_with_all_its_paragraphs_and_lines_between_say_nothing() -> None:
    text = "\n## Notizen\n\n- 12: Erst messen.\n\n  Dann drehen.\n\n---\n\nNicht nachts.\n"
    found = stock(CRANE + text)
    assert about(found, "Kran dreht sich") == "- 12: Erst messen.\n\n  Dann drehen."
    assert rest(found) == ["Nicht nachts."]


def test_a_table_under_a_task_belongs_to_it() -> None:
    text = "\n### Zu 12\n\n**7:** gibt es nicht.\n\n| Wind |\n| --- |\n| --- |\n| 3 |\n"
    mixed = CRANE + "| 13 | Kai | | | |\n" + text + "\n**13:** Auch hier.\n"
    found = stock(mixed)
    assert "| Wind |\n| --- |\n| 3 |" in about(found, "Kran dreht sich")
    assert about(found, "Kai") == "**13:** Auch hier."


def test_a_blank_line_does_not_end_a_table() -> None:
    found = stock(CRANE + "\n| 13 | Kai | Spiel | | 12 |\n")
    assert (listed(found, "Kai").task.needs, rest(found)) == ("12", [])
    found = stock(CRANE + "\nDann noch:\n\n| 13 | Kai | Spiel | | 12 |\n")
    assert (listed(found, "Kai").task.needs, rest(found)) == ("12", ["Dann noch:"])


def test_a_question_without_a_number_still_arrives() -> None:
    head = "## Fragen an den Nutzer\n\n| Frage | Empfehlung |\n| --- | --- |\n"
    found = stock(head + "| Mit Musik? | Ja |\n\n12: gehört zu nichts.\n")
    assert [each.question.text for each in found.asked] == ["Mit Musik?"]
    assert rest(found) == ["12: gehört zu nichts."]


def test_what_a_cell_cannot_hold_is_added() -> None:
    long = "sehr " * (LONGEST // 5 + 1)
    found = stock(
        CRANE
        + f"| 13 | Kai | Spiel | {long} | |\n"
        + "| 14 | Möwe ~~Taube~~ | Spiel | siehe [Plan](docs/plan.md) <!-- alt --> | |\n"
        + "| ~~15~~ | ~~Verworfen~~ | | | |\n"
    )
    assert about(found, "Kai").strip() == long.strip()
    assert rest(found)[0].startswith("(14) ~~Taube~~; docs/plan.md; <!-- alt -->")
    assert "~~Verworfen~~" in rest(found)[1]


def test_ideas_in_a_table_and_as_text() -> None:
    text = (
        "## Ideen des Nutzers\n\n| Idee | Seit |\n| --- | --- |\n| Möwen | Montag |\n"
        "| Möwen | Montag |\n| | leer |\n\n"
        "- **Zug:** fährt ins Hinterland.\n\nDarf alt aussehen.\n\n**Nebel**\n"
    )
    found = stock(text)
    assert [(each.task.title, each.idea) for each in found.listed] == [
        ("Möwen", True),
        ("Zug", True),
        ("Nebel", True),
    ]
    assert about(found, "Möwen") == "(Möwen) Seit: Montag"
    assert "Darf alt aussehen." in about(found, "Zug")
    assert [each.sure for each in listed(found, "Zug").passages] == [True, False]
    assert any("leer" in each for each in rest(found))


def test_a_plan_only_adds_what_its_number_does_not_say() -> None:
    head = "\n## In Arbeit\n\n| Wer | Läuft | Danach |\n| --- | --- | --- |\n"
    assert about(stock(CRANE + head + "| Spiel | 12 | |\n"), "Kran dreht sich") == ""
    assert (
        about(stock(CRANE + head + "| Spiel | 12 | Pause |\n"), "Kran dreht sich")
        == "Danach: Pause"
    )
    more = stock(CRANE + head + "| Spiel | 12 (nur nachts) | |\n")
    assert about(more, "Kran dreht sich") == "Läuft: 12 (nur nachts)"


def test_two_versions_are_compared_by_what_they_say() -> None:
    assert placed_lines("# Titel\r\n\r\n|  a  | b |\r\n| --- | --- |\n- Punkt\n") == (
        ("| a | b |", ""),
        ("- Punkt", ""),
    )
    row = "| 12 | Kran dreht sich | Spiel | | |"
    assert placed_lines(CRANE)[-1] == (row, "Als Nächstes")
