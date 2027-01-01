"""„Team einrichten“ sieht nach, was im Projekt liegt, und bleibt dabei darin."""

import subprocess
from pathlib import Path

import pytest

from officorama.team.adapters.project_ground import ProjectGround

pytestmark = pytest.mark.windows


def test_a_junction_does_not_lead_out_of_the_project(tmp_path: Path) -> None:
    """Sie sieht aus wie ein Ordner, und Windows legt sie ohne eigenes Recht an."""
    elsewhere, project = tmp_path / "anderswo", tmp_path / "Hafen"
    elsewhere.mkdir()
    project.mkdir()
    (elsewhere / "project.godot").write_bytes(b"")
    link = project / "verweis"
    made = ["cmd", "/c", "mklink", "/J", str(link), str(elsewhere)]
    subprocess.run(made, check=True, capture_output=True)
    assert ProjectGround(project).names() == ("verweis",)
