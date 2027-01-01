# Officorama

**See your Claude Code sessions as a team in an animated office: who is working on what, who is talking to whom, who is waiting for you, and what each session costs your PC.**

[![ci](https://github.com/Muslix/officorama/actions/workflows/ci.yml/badge.svg)](https://github.com/Muslix/officorama/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
![platform: Windows](https://img.shields.io/badge/platform-Windows-0078d4)
![status: early](https://img.shields.io/badge/status-early-orange)

English · [Deutsch](README.de.md) · [Website](https://officorama.mwolfer.de)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/office-en-dark.webp">
  <img alt="An isometric office. Six people sit at their desks, each is one Claude Code session. One has raised a hand and asks: Should the lighthouse be red or white? Below, CPU, GPU and RAM per session." src="docs/images/office-en-light.webp">
</picture>

> [!IMPORTANT]
> **Early, and for Windows only so far.** Officorama is used every day, but so far by one person on one PC. There is no installer yet: you start it from this folder. Linux shows nothing but the demo today; both are [planned](#where-it-stands). What is tested and what is only assumed on other PCs is listed in [docs/fremde-pcs.md](docs/fremde-pcs.md) (German).

## The problem

One Claude Code session fits in a terminal. With five or six on the same project, you lose track: one has been waiting for an answer for twenty minutes, two are changing the same file, and the fan is howling without you knowing whose fault it is. Meanwhile, tasks and handovers live in Markdown files that look different in every worktree.

Good tools exist for parts of this. What they say about themselves, read on 1 January 2027:

| Tool | See at a glance who waits | Start and write to sessions | One task board the whole team of sessions works from | CPU, GPU and RAM per session | Runs on |
| --- | --- | --- | --- | --- | --- |
| Terminal tabs | ❌ | ✅ | ❌ | ❌ | everywhere |
| [Pixel Agents](https://github.com/pixel-agents-hq/pixel-agents) | ✅ pixel-art office | ✅ | ❌ on its roadmap | ❌ not mentioned | Windows, Linux, macOS |
| [claude-code-kanban](https://github.com/NikiforovAll/claude-code-kanban) | ✅ also answers approvals | ✅ | ⚠️ shows each session's own tasks | ❌ not mentioned | wherever Node.js runs |
| [claude-view](https://github.com/tombelieber/claude-view) | ✅ with sounds | ✅ | ⚠️ shows sessions as cards | ⚠️ for the whole computer | macOS; gets no new features any more |
| **Officorama** | ✅ animated office | ✅ only sessions it started or resumed | ✅ | ✅ including the programs a session started | ⚠️ **Windows only** |

If you want pixel art, an office you furnish yourself, or Linux and macOS, take Pixel Agents. Officorama is for a team of sessions that shares one project over days.

## What it does

- **An office per project.** Every session is a person at a desk. They type, read, test, walk over to whoever they write to, and raise a hand when they need you.
- **"For you".** Everything that waits for you in one list: questions, approvals, ideas, stuck sessions. You answer questions with a click; approvals stay in the terminal.
- **A board for the whole team.** Cards, questions, decisions and handovers live in one local database instead of Markdown files. Sessions read and write it through their own tools, so a fresh session carries on where the last one stopped.
- **Talk to sessions.** Write to one or to everyone, drop in pictures, put them on hold, start a whole team with one click.
- **End the day.** Everyone finishes, writes a handover and goes home; before that, a short meeting on what to do differently.
- **The load per session.** CPU, GPU, RAM and video memory, including Godot, Blender or test runs that a session started, for the last hour.
- **Room for heavy programs.** You say how many Blender or Godot may run at once. The other sessions get in line and are woken when it is their turn.
- **Usage.** Tokens per person and per card. If your status line [passes on your weekly limit](docs/guide.md#load-and-usage), also whether it will last.
- **Git.** Branches, overlapping changes before they collide, pull requests from GitHub or Forgejo if you switch that on, and merging at the push of a button.
- **Media library.** Pictures, sounds, films and sprites of the project, with what is new and what changed.
- **English and German,** light and dark, usable with the keyboard alone.

## What it looks like

When work is done, everyone walks to the table for the meeting:

![Six people get up from their desks, walk through the office and sit down around the meeting table.](docs/images/meeting-en.webp)

| The board | Answering a question |
| --- | --- |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/board-en-dark.webp"><img alt="Board with the columns Questions, Ideas, Up next, In progress, Review and Done" src="docs/images/board-en-light.webp"></picture> | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/answer-en-dark.webp"><img alt="A person's card with the question Should the lighthouse be red or white, two answers and a message field" src="docs/images/answer-en-light.webp"></picture> |
| **The load of the last hour** | **Several offices** |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/load-en-dark.webp"><img alt="Charts for CPU, RAM, GPU and video memory, stacked by session, with a table of the programs below" src="docs/images/load-en-light.webp"></picture> | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/building-en-dark.webp"><img alt="Two offices side by side: Moon Harbour and Club Website" src="docs/images/building-en-light.webp"></picture> |

All pictures come from the built-in demo. Its projects are made up.

## Try it

You need Windows, [uv](https://docs.astral.sh/uv/) and [Git](https://git-scm.com/). In PowerShell:

```powershell
winget install astral-sh.uv    # once, then open a new PowerShell
git clone https://github.com/Muslix/officorama.git
cd officorama
uv run officorama start --demo --language en
.\start_officorama.bat          # the real thing, in a window of its own
```

The demo is at http://127.0.0.1:8787, needs no Claude Code and also runs on Linux. Everything else is in the **[guide](docs/guide.md)**: your first office, setting up a team, the board, updates and what to do when something does not work.

## What it reads and what leaves your PC

- **It reads** the session list and transcripts in `~/.claude`, your project's Git and the load figures of Windows. It never reads the keys in there.
- **It writes** only to its own folder, `%LOCALAPPDATA%\Officorama`. It changes your project only when you press a button for it, or switch on that it merges checked work by itself.
- **No telemetry, no account, no server.** It only answers on `127.0.0.1`, and nothing from transcripts leaves your PC through it. It goes online for three things: to ask GitHub for a new version of itself, which you can switch off; to read pull requests, if you switch that on; and to fetch and push when it merges for you, with the card's number and title in the commit message. Each connection is listed in [ADR 0002](docs/adr/0002-nur-dieser-rechner.md) (German).
- **Sessions it starts run in Claude Code's auto mode** (`--permission-mode auto`) and count towards your usage like any other.

## Where it stands

| Step | What | Status |
| --- | --- | --- |
| Office, board, messages, load, usage | everything above, on Windows | ✅ done, in daily use on one PC |
| First start without prior knowledge | checks for Claude Code and shows the way to the first office | ✅ done |
| The office takes over routine from the lead | hand-in with evidence, routes for checking, room for heavy programs | 🔨 in progress |
| Profiles for other kinds of projects | websites, apps, film, sound, texts, data | 📋 planned |
| Linux | sessions, load, terminals, messages | 📋 planned |
| Installer for Windows, one command for Linux | without uv and Git | 📋 planned |
| Codex as a team member | next to Claude | 📋 planned |
| macOS | | ❓ open |

A small [release](https://github.com/Muslix/officorama/releases) appears by itself after every five merges, with what is new and what is fixed.

## Contributing

Bugs and ideas are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md); please report security problems [privately](SECURITY.md). The interface exists in English and German, the design documents ([spec](docs/spec.md), [ADRs](docs/adr), [DESIGN.md](DESIGN.md)) and comments in the code are in German.

## License

[MIT](LICENSE). Fonts and packages by others are listed in [docs/lizenzen](docs/lizenzen/README.md).

Officorama is an independent project. It is not made, endorsed or supported by Anthropic; Claude and Claude Code are theirs.
