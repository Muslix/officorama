"""Das Programm heißt Officorama (ADR 0085). Den alten Namen kennt der Code nur noch, wo er etwas
von früher wiederfinden muss."""

from pathlib import Path

REPO = Path(__file__).parents[2]
OLD = "Teambüro"
MAY = {
    "src/officorama/buero/adapters/windows_autostart.py",  # die Verknüpfung im Autostart
    "src/officorama/buero/domain/returning.py",  # der Verweis in `AUFGABEN.md`
    "src/officorama/programm/domain/window.py",  # ein offenes Fenster
    "src/officorama/team/domain/old_handovers.py",  # die Vorlagen für `UEBERGABE.md`
}


def test_the_old_name_is_only_where_it_finds_something_from_before() -> None:
    files = (each for name in ("src", "vorfuehrung") for each in (REPO / name).rglob("*"))
    texts = {".py", ".mjs", ".html", ".css", ".json", ".svg", ".md"}
    found = {
        file.relative_to(REPO).as_posix()
        for file in files
        if file.suffix in texts and OLD in file.read_text(encoding="utf-8")
    }
    assert found == MAY
