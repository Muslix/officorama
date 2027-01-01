# Contributing

Good to have you here. Report bugs and ideas as an [issue](https://github.com/Muslix/officorama/issues/new/choose), in English or German. Please report security problems privately, see [SECURITY.md](SECURITY.md).

**Nothing private:** everyone can read this. Do not post transcripts from `~/.claude`, keys, or pictures that show names, paths or conversations from your projects. Many bugs can be shown in the demo, which only has made-up data.

## Changing code

For anything larger than a few lines, please ask in an issue first. The program is meant to stay small, and not every idea fits.

1. Install [uv](https://docs.astral.sh/uv/) and Node.js 22 or later, then run `scripts/agent-setup.sh`.
2. `uv run officorama start --demo --language en` shows the office with made-up data, also without Windows and without Claude Code.
3. The rules for the code are in [docs/development.md](docs/development.md).
4. Before the pull request: `scripts/ci.sh pruefungen tests`. New code needs tests, coverage stays at 100 %.
5. The title of the pull request says in one English sentence what someone gets out of it and starts with `feat:` or `fix:`. It goes into the release notes word for word.

Your pull request is checked once someone approves the run. What you contribute is under the [MIT License](LICENSE) like the rest.

## Auf Deutsch

Issues und Pull Requests gern auch auf Deutsch, nur der Titel eines Pull Requests steht auf Englisch. Bitte nie Protokolle aus `~/.claude`, Schlüssel oder Bilder mit Namen, Pfaden oder Gesprächen aus deinen Projekten schicken. Bei allem, was größer ist als ein paar Zeilen, frag zuerst in einem Issue.
