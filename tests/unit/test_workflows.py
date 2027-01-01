"""Was in der CI immer gelten muss, seit das Repo öffentlich ist (ADR 0078)."""

import re
from pathlib import Path

import pytest

FOLDER = Path(__file__).parents[2] / ".github" / "workflows"
WORKFLOWS = {path.name: path.read_text(encoding="utf-8") for path in FOLDER.glob("*.yml")}
JOBS = {
    f"{name}: {job.partition(':')[0]}": job
    for name, text in WORKFLOWS.items()
    for job in re.split(r"^  (?=[\w-]+:$)", text.partition("\njobs:\n")[2], flags=re.MULTILINE)[1:]
}


def test_every_job_is_seen() -> None:
    assert sorted(JOBS) == [
        "ci.yml: abnahme",
        "ci.yml: changelog",
        "ci.yml: schnell",
        "ci.yml: tests",
        "windows.yml: windows",
    ]


@pytest.mark.parametrize("job", JOBS)
def test_every_job_runs_at_github(job: str) -> None:
    """Auf einem eigenen Rechner liefe sonst der Code von Fremden."""
    [runs_on] = re.findall(r"^    runs-on: (.+)$", JOBS[job], re.MULTILINE)
    assert re.fullmatch(r"(ubuntu|windows)-[\w.]+", runs_on)


@pytest.mark.parametrize("job", JOBS)
def test_a_job_may_only_read_and_never_writes_in_a_pull_request(job: str) -> None:
    [rights] = re.findall(r"^    permissions:\n((?:      .+\n)+)", JOBS[job], re.MULTILINE)
    if rights != "      contents: read\n":
        assert (job, rights) == ("ci.yml: changelog", "      contents: write\n")
        assert "github.event_name == 'push'" in JOBS[job]


@pytest.mark.parametrize("name", WORKFLOWS)
def test_nothing_foreign_can_change_under_us(name: str) -> None:
    text = WORKFLOWS[name]
    assert "\npermissions: {}\n" in text
    assert "pull_request_target" not in text
    used = re.findall(r"uses: (\S+)", text)
    assert used
    assert [each for each in used if not re.fullmatch(r"[\w/-]+@[0-9a-f]{40}", each)] == []
    assert text.count("actions/checkout@") == text.count("persist-credentials: false")
