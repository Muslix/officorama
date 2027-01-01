"""Was in der CI immer gelten muss, seit das Repo öffentlich wird (ADR 0078)."""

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
def test_the_own_runners_only_work_for_a_private_repo(job: str) -> None:
    [runs_on] = re.findall(r"^    runs-on: (.+)$", JOBS[job], re.MULTILINE)
    chosen = re.fullmatch(
        r"\$\{\{ fromJSON\(github\.event\.repository\.private && (\S+|\(.+\)) "
        r"\|\| '\"(.+)\"'\) \}\}",
        runs_on,
    )
    assert chosen, runs_on
    assert re.fullmatch(r"(ubuntu|windows)-[\w.]+", chosen[2])


def test_windows_at_github_costs_nothing() -> None:
    """Solange das Repo privat ist, berechnet GitHub jede Minute (ADR 0001). Ohne den PC läuft dort
    dann nichts, statt auf einem Rechner von GitHub."""
    assert [job for job, text in JOBS.items() if "windows-" in text] == ["windows.yml: windows"]
    [when] = re.findall(
        r"^    if: >-\n((?:      .+\n)+)", JOBS["windows.yml: windows"], re.MULTILINE
    )
    assert when.split("&&")[0].split() == [
        "(vars.RUNS_ON_WINDOWS",
        "||",
        "!github.event.repository.private)",
    ]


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
