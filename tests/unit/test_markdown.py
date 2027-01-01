"""Menschen schreiben diese Dateien: Alles hier kommt so oder ähnlich wirklich vor."""

import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.team.domain.markdown import (
    LONGEST,
    Title,
    chapters,
    content,
    paragraphs,
    plain,
    prose,
    rows,
    says_nothing,
    sections,
    words,
)
from officorama.team.domain.numbers import NUMBER, count

GOOD = Title("Lief gut", "Lief gut")
CHANGE = Title("Änderung für die nächste Runde", "Änderung", ("Die Änderung",))


@pytest.mark.parametrize(
    ("written", "read"),
    [
        ("**fett**, *schräg*, __fett__ und _schräg_", "fett, schräg, fett und schräg"),
        ("***beides***", "beides"),
        ("[Wetter](../hafen/WETTER.md) und [x](a_(b).md)", "Wetter und x"),
        ("![Bild](kran.png) [Verweis][1]", "Bild Verweis"),
        ("<https://beispiel.de/a_b_c>", "https://beispiel.de/a_b_c"),
        ("`game/__init__.py` und **`a*b*c`**", "game/__init__.py und a*b*c"),
        ("kran_links_oben.gd", "kran_links_oben.gd"),
        ("3 * 4 * 5 und *.gd", "3 * 4 * 5 und *.gd"),
        (r"\*kein\* Stern", "*kein* Stern"),
        ("~~alt~~ neu", "neu"),
        ("oben<br>unten &amp; mehr&nbsp;Platz", "oben unten & mehr Platz"),
        ("FPS < 30 und <Rolle>", "FPS < 30 und <Rolle>"),
        ("  viel \t Platz ", "viel Platz"),
    ],
)
def test_plain_reads_like_a_human(written: str, read: str) -> None:
    assert plain(written) == read


def test_endless_text_is_cut() -> None:
    assert plain("a" * 3000) == "a" * (LONGEST - 1) + "…"
    assert len(prose(["b" * 1500, "", "c" * 1500])) == LONGEST


@given(st.text(alphabet=st.sampled_from("ab1 \n|-*_`~[]()<>#:\\&;\ue000\ue001.")) | st.text())
def test_no_text_makes_the_reader_fail(text: str) -> None:
    lines = content(text)
    for row in rows(lines):
        row.text("a", "Nr")
    for found in chapters(sections(lines), (GOOD, CHANGE)).values():
        assert "\n" not in prose(found)
    assert "\n" not in plain(text)


def test_words_ignore_case_umlauts_and_punctuation() -> None:
    assert words("**Für wen?**") == words("fuer wen") == ("fuer", "wen")
    assert words("Na\u0308chstes") == ("naechstes",)


@pytest.mark.parametrize(
    "text", ["", "–", "keine", "Noch keine Fragen.", "*nichts Neues*", "(leer)", "Keine offenen"]
)
def test_says_nothing(text: str) -> None:
    assert says_nothing(text)


@pytest.mark.parametrize("text", ["Nichts geht mehr", "Neue Aufgabe", "Keine Kiste verlieren"])
def test_says_something(text: str) -> None:
    assert not says_nothing(text)


def table(text: str, *columns: str) -> list[tuple[str, ...]]:
    return [tuple(row.text(name) for name in columns) for row in rows(text.split("\n"))]


def test_columns_are_found_by_their_name() -> None:
    text = "| Wer prüft | Wer | Fertig, wenn … |\n|---|---|---|\n| A | B | C |"
    assert table(text, "Wer", "Fertig wenn", "Nr") == [("B", "C", "")]
    assert table("Wer prüft | Wer\n---|---\nA\\| | \nA |", "Wer") == [("",), ("",)]


def test_short_rows_and_rows_that_are_too_long() -> None:
    text = "a | b\n--- | ---\n1\\|2\n1 |\n1 | 2 | 3"
    assert table(text, "a", "b") == [("1|2", ""), ("1", ""), ("1", "2")]


def test_a_gap_does_not_end_a_table_but_a_new_head_does() -> None:
    text = "|a|\n|---|\n|1|\n|---|\n|2|\n\n|3|\n\n|b|\n|:-:|\n|4|"
    assert table(text, "a", "b") == [("1", ""), ("2", ""), ("3", ""), ("", "4")]


def test_lines_with_a_bar_before_any_table_are_text() -> None:
    assert table("Kran | Kiste\n\nText", "Kran") == []


def test_examples_and_comments_do_not_count() -> None:
    text = "a\r\n<!-- b\r\nc -->\r\n```md\r\nd\r\n```\r\n~~~\r\ne\r\n~~~\r\nf"
    assert [line for line in content(text) if line] == ["a", "f"]
    assert content("a\n```\nnie geschlossen") == ["a", "```", "nie geschlossen"]


def chapter(text: str, title: Title) -> str:
    return prose(chapters(sections(text.split("\n")), (GOOD, CHANGE))[title])


@pytest.mark.parametrize(
    "text",
    [
        "### Lief gut\nDer Kran",
        "### 2. Lief gut (kurz) ##\nDer Kran",
        "### Lief gut\n#### Am Hafen\nDer Kran",
        "**Lief gut:** Der Kran",
        "**Lief gut: Der Kran**",
        "**Lief gut**\nDer Kran",
        "- __Lief gut__ – Der Kran",
        "Lief gut: Der Kran",
        "### Lief gut\nDer Kran\n### Sonst\nnicht dabei",
        "### Lief gut\nDer Kran\n**Änderung:** nicht dabei",
        "**Lief gut:** Der Kran\n**Nächster Schritt:** nicht dabei",
        "- **Lief gut:** Der Kran\n- **Nächster Schritt**: nicht dabei",
        "- Lief gut: Der Kran\n\n**Sonst:** nicht dabei",
    ],
)
def test_a_chapter_is_a_heading_or_starts_a_line(text: str) -> None:
    assert chapter(text, GOOD) == "Der Kran"


def test_a_sentence_with_a_colon_is_no_chapter() -> None:
    text = "### Lief gut\nÄnderung am Kran: hat geholfen\n**Achtung** Nebel"
    assert chapter(text, GOOD) == "Änderung am Kran: hat geholfen Achtung Nebel"
    assert chapter(text, CHANGE) == ""


@pytest.mark.parametrize(
    "text",
    [
        "**Lief gut:**\n- **Kran:** hält\n- **Turm:** steht",
        "- **Lief gut:**\n  - **Kran:** hält\n  - **Turm:** steht",
        "### Lief gut\n**Kran:** hält\n\n**Turm:** steht",
    ],
)
def test_bold_words_inside_a_chapter_belong_to_it(text: str) -> None:
    assert chapter(text, GOOD) == "Kran: hält. Turm: steht"


def test_what_follows_a_chapter_on_the_same_level_is_not_part_of_it() -> None:
    text = "## Lief gut\neins\n## Anderes\nzwei\n### Darunter\ndrei"
    assert chapter(text, GOOD) == "eins"


def test_paragraphs_join_wrapped_lines_and_split_lists() -> None:
    text = "Ein Satz\nüber zwei Zeilen.\n\n- [x] Punkt\n  mit Rest\n2) Zahl\n> Zitat\n---\n| a |"
    assert paragraphs(text.split("\n")) == [
        "Ein Satz über zwei Zeilen.",
        "Punkt mit Rest",
        "Zahl Zitat",
    ]


def test_prose_ends_every_point_with_a_full_stop() -> None:
    assert prose(["- eins", "- zwei!", "- drei"]) == "eins. zwei! drei"
    assert prose(["Nichts Neues."]) == ""


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("nach 5 aufgaben", 5),
        ("nach fuenf aufgaben", 5),
        ("am 28.12.2026 zehn", 10),
        ("dreizehn, 2026, viele, 1.5", None),
    ],
)
def test_numbers_in_a_sentence(text: str, number: int | None) -> None:
    found = re.search(NUMBER, text)
    assert (count(found[1]) if found else None) == number
