# Development

For everyone who changes code here, people and agents alike. [Back to the README](../README.md)

Officorama is Python 3.14 with FastAPI and SQLite, and a page in plain ES modules with Canvas 2D, without a build step. It runs on Windows and is developed on Linux.

## Set up

You need [uv](https://docs.astral.sh/uv/) and Node.js 22 or later.

| Purpose | Command |
| --- | --- |
| Set up | `scripts/agent-setup.sh` |
| The demo with made-up data, on any system | `uv run officorama start --demo --language en` |
| The demo stopped at one moment, for pictures and tests | `uv run officorama start --demo --zeit 62` |
| Before every push | `scripts/ci.sh pruefungen tests` |
| Acceptance tests in the browser (Playwright) | `scripts/ci.sh abnahme` |
| All tests including the real measurements, Windows only | `scripts/ci.sh windows` |
| The office with a console, Windows only | `uv run officorama start` |
| Numbers for a period | `uv run officorama pruefen --von 2026-12-28` |
| New pictures for README and guide | `uv run python scripts/pictures.py` |

## Where things are written down

| What | Where | Language |
| --- | --- | --- |
| What the program does, binding | [spec.md](spec.md) | German |
| What it looks like | [DESIGN.md](../DESIGN.md) | German |
| Why it is the way it is | [adr/](adr) | German |
| Traps that other projects have already found | [vorbilder.md](vorbilder.md) | German |
| What works on which PC | [fremde-pcs.md](fremde-pcs.md) | German |

The project began in German, and around 90 decision records stay that way. Issues and pull requests are welcome in English or German. A change that touches the spec or the design updates it in the same pull request; if you do not write German, describe it in the pull request and we add it.

## Rules that always apply

- **It only watches by itself.** The program never writes to `~/.claude`, and to a project only at the push of a button or when the user has switched it on. Its own data is in `%LOCALAPPDATA%\Officorama`.
- **Never read `~/.claude/sessions/*.key`.** Those are the keys sessions use to write to each other.
- **Only this computer** ([ADR 0002](adr/0002-nur-dieser-rechner.md)). The server listens on `127.0.0.1`, fonts and pictures are in the repository. Every connection to the outside has a line in that ADR.
- **Nothing private in the repository** ([ADR 0078](adr/0078-offenes-repo.md)). No real transcripts, names, paths or projects, also not in commits, pictures and pull requests. Examples in `vorfuehrung/` and in tests are made up. `scripts/check_private.py` looks for it.
- **Frugal.** Idle, under 1 % CPU and 150 MB of RAM. Transcripts can be 700 MB, so never read them whole, only from the last position.
- **Motion is the point.** The office moves even when the system asks for reduced motion; its own switch in the top bar turns it off.

## Windows behind ports

- Whatever needs Windows lives behind a port, in files called `adapters/windows*.py`. Tests for it carry the marker `windows` and run after the merge.
- Everything else has to run there too: open text files with `encoding="utf-8"`, and with `newline="\n"` where line endings matter.
- Anything new on the page also goes into the demo ([ADR 0004](adr/0004-stand-aus-quellen.md)), otherwise nobody without Windows can see it.
- Name what can only be seen on a real PC in the pull request, with the exact steps.

## Structure

Each feature is a package under `src/officorama`, with `domain/`, `ports/`, `application/` and `adapters/` inside. A feature uses another one only through its `application` or `domain` types. The contracts are in `pyproject.toml` and are checked; new packages have to be added there.

`src/teambuero` only bridges calls from before the rename ([ADR 0088](adr/0088-bruecke-vom-alten-namen.md)). Nothing new belongs there.

The page is in `src/officorama/buero/adapters/static/`. Pure logic is kept apart from drawing and tested with `node --test` in `tests/browser/*.test.mjs`.

## Language and texts

- Identifiers are in English; feature packages and field names of the interface are in German, like comments and docs.
- The interface speaks English and German ([ADR 0024](adr/0024-zwei-sprachen.md)). New texts go into both catalogues, `static/texts/` for the page and `shared/texts/` for the server, never into the code.
- What is sent to a session follows the language of the office, not of the interface ([ADR 0061](adr/0061-sprache-je-buero.md)).
- Everything that can be set is declared in `buero/domain/known_settings.py`; saving, checking and the line under "Settings" follow from it ([ADR 0046](adr/0046-einstellungen-an-einem-ort.md)).

## Tests

Coverage is 100 % of lines and branches for Python except `adapters/windows*.py`. The CI runs the same `scripts/ci.sh` and uploads no artifacts.

## Pull requests and releases

- **The title goes into the release notes word for word.** In English, starting with `feat:` or `fix:`, one sentence about what the user gets out of it.
- **Every five merges** a small release appears by itself ([ADR 0001](adr/0001-schlankes-geruest.md)), made by `scripts/changelog.py` and `scripts/publish.py`.
