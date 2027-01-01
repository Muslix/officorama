from pathlib import Path

import pytest

from officorama import __main__ as command_line


@pytest.fixture
def own_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Ein leerer Ordner, in dem die Git-Einstellungen dieses Rechners nicht gelten."""
    folder = tmp_path.resolve()  # Unter Windows steht darin sonst ein gekürzter Name.
    (folder / "gitconfig").touch()
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(folder / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    return folder


@pytest.fixture
def german_pc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ein deutsches Windows, und die Einstellungen dieses PCs gelten nicht."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setattr(command_line, "system_language", lambda: "de_DE")
