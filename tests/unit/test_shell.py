"""Was ein Befehl tut: Soll ist, was die Figur im Büro zeigen soll (docs/spec.md, Abschnitt 2)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.sitzungen.domain.activity import Activity
from officorama.sitzungen.domain.shell import shell_activity, shell_program, shell_tidies


@pytest.mark.parametrize(
    "command",
    [
        '"E:\\Werkzeuge\\Godot_v4.6-stable_win64_console.exe" --headless --path game',
        "cd game && timeout 120 godot --headless -s tests/run.gd 2>&1 | tail -20",
        '"$GODOT" --path .',
        "& 'C:\\Programme\\Godot\\godot.exe' --path game",
        "for i in 1 2; do godot --path game; done",
        "uv run --locked pytest -q",
        "python -m pytest tests/unit",
        "python tools/run_tests.py",
        "bash scripts/ci.sh tests",
        "npm test",
        "npm run test:unit",
        "node --test tests/browser/*.test.mjs",
        "npx playwright test",
        "CI=1 cargo test",
        "Start-Process godot -ArgumentList '--path game'",
        "flutter test",
        "fvm flutter test --coverage",
        "./gradlew test",
        ".\\gradlew.bat :app:testDebugUnitTest --info",
        "gradle connectedAndroidTest",
        "./gradlew clean check",
        "mvn -q -Dtest=TorTest test",
        "./mvnw verify",
        "mvn verify -DskipTests=false",
        "./gradlew check -x lint",
        "xcodebuild test -scheme Hafen -destination 'platform=iOS Simulator,name=iPhone 16'",
        "xcodebuild -scheme Hafen test-without-building",
        "swift test --filter Tor",
        "bundle exec rspec spec/tor_spec.rb",
        "vendor/bin/phpunit",
        "dotnet test",
        "bun test",
        "'C:\\Unity\\6000.1\\Editor\\Unity.exe' -batchmode -runTests -projectPath .",
        'UnrealEditor-Cmd.exe Hafen.uproject -ExecCmds="Automation RunTests Hafen; Quit"',
    ],
)
def test_tests(command: str) -> None:
    assert shell_activity(command) is Activity.TESTING


@pytest.mark.parametrize(
    "command",
    [
        "blender -b szene.blend -o bild -f 1",
        '& "C:\\Program Files\\Blender Foundation\\Blender 5.1\\blender.exe" -b tor.blend -P r.py',
        "godot --version; blender -b tor.blend -f 1 > render.log",
        "ffmpeg -y -framerate 30 -i bild_%04d.png -c:v libx264 film.mp4",
        "ls bilder && C:\\Werkzeuge\\ffmpeg.exe -i film.mp4 film.webm",
    ],
)
def test_renders(command: str) -> None:
    assert shell_activity(command) is Activity.RENDERING


@pytest.mark.parametrize(
    "command",
    [
        "cat > game/tor.gd <<'EOF'\nextends Node\nEOF",
        "echo 'fertig' >> notiz.md",
        "sed -i 's/alt/neu/' game/tor.gd",
        "git add -A && git commit -m \"$(cat <<'EOF'\nTor: cat und grep im Text\nEOF\n)\"",
        "git -C game push",
        "python - <<'EOF'\nprint('pytest')\nEOF",
        "mkdir -p game/tore",
        "Set-Content -Path a.txt -Value b",
        "python werkzeug.py 2>/dev/null",
        "flutter build apk",
        "./gradlew assembleDebug",
        "mvn -DskipTests package",
        "mvn verify -DskipTests",
        "./mvnw -Dmaven.test.skip=true verify",
        "./gradlew build -x test",
        "gradle assemble --exclude-task :app:testDebugUnitTest",
        "cargo check",
        "xcodebuild build-for-testing -scheme Hafen",
        "bundle install",
        "Unity.exe -batchmode -buildTarget Win64",
    ],
)
def test_writes(command: str) -> None:
    assert shell_activity(command) is Activity.WRITING


@pytest.mark.parametrize(
    "command",
    [
        "cat game/tor.gd",
        "cat godot.log | grep -v pytest",
        "ls -la 2>/dev/null",
        "grep -rn 'a > b; rm x' src 2>&1 | head -5",
        "sed -n '1,40p' game/tor.gd",
        "git -C game log --oneline -5",
        "git status --porcelain",
        "ffprobe -v error film.mp4",
        "git merge-base main HEAD",
        "Test-Path game/tor.gd",
        "ls | while read f; do cat $f; done",
        "Get-ChildItem -Recurse *.gd | Select-String tor",
        "cd game",
        "test -f a.txt && echo da",
        "sleep 30",
        "",
    ],
)
def test_reads(command: str) -> None:
    assert shell_activity(command) is Activity.READING


def test_only_the_beginning_of_a_huge_command_is_examined() -> None:
    assert shell_activity("cat " + "x" * 5000 + "; blender -b a.blend") is Activity.READING


@pytest.mark.parametrize(
    ("command", "program"),
    [
        ("cd game && FOO=1 uv run werkzeug.py --an", "werkzeug.py"),
        ("python -", "python"),
        ("cd game", "cd"),
        ("  ", ""),
        ("> datei", ""),
    ],
)
def test_names_the_program_that_does_the_work(command: str, program: str) -> None:
    assert shell_program(command) == program


@pytest.mark.parametrize(
    "command",
    [
        "rm -rf bilder/alt",
        "cd game && rm alt.png",
        "Remove-Item bilder\\alt.png",
        "del alt.png",
        "git rm -r alt",
        "find . -name '*.tmp' -delete",
        "find . -name '*.tmp' -exec rm {} +",
        "git branch --merged | xargs -n 1 git branch -d",
        "git -C ../hafen branch -D nebel",
        "git push origin --delete nebel",
        "git push origin :nebel",
        "git worktree remove ../nebel",
        "git clean -fd",
    ],
)
def test_who_deletes_files_or_branches_tidies(command: str) -> None:
    assert shell_tidies(command)


@pytest.mark.parametrize(
    "command",
    [
        "",
        "ls bilder",
        "git branch",
        "git push origin nebel",
        'git push origin ""',
        "git worktree list",
        "git rm --cached geheim.txt",
        "git clean --dry-run",
        "git status",
        "find . -name '*.tmp'",
        "find . -name '*.tmp' -exec",
        "find . -name '*.tmp' -exec cat {} +",
        "ls | xargs -0",
        "echo 'rm alt.png'",
        'git commit -m "rm alt.png"',
    ],
)
def test_who_only_looks_or_writes_does_not_tidy(command: str) -> None:
    assert not shell_tidies(command)


@given(st.text(alphabet="ab \"'<>&|;$={}-\\/\nEOF"))
def test_any_command_has_an_activity(command: str) -> None:
    assert shell_tidies(command) in {True, False}
    assert shell_activity(command) in set(Activity)
    assert isinstance(shell_program(command), str)
