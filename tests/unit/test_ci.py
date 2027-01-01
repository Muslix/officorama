"""Was der Tor-Job durchlässt (`scripts/ci.sh`)."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Diese Schritte laufen auf Linux")


def ci(*arguments: str) -> subprocess.CompletedProcess[str]:
    command = ["bash", str(ROOT / "scripts/ci.sh"), *arguments]
    return subprocess.run(command, capture_output=True, text=True, check=False)


@pytest.mark.parametrize(
    ("results", "code"),
    [
        (["success", "success"], 0),
        (["success", "failure"], 1),
        (["success", "cancelled"], 1),
        (["success", "skipped"], 1),
        ([], 1),
    ],
)
def test_the_gate_opens_only_when_all_are_green(results: list[str], code: int) -> None:
    assert ci("gate", *results).returncode == code
