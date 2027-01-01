# Guide

How to get from nothing to a team at work. [Deutsch](anleitung.md) · [Back to the README](../README.md)

- [Install](#install)
- [Your first office](#your-first-office)
- [Set up a team](#set-up-a-team)
- [The board](#the-board)
- [Talk to sessions](#talk-to-sessions)
- [End the day](#end-the-day)
- [Load and usage](#load-and-usage)
- [Git and pull requests](#git-and-pull-requests)
- [New versions](#new-versions)
- [When something does not work](#when-something-does-not-work)
- [Keys and commands](#keys-and-commands)
- [Remove it](#remove-it)

## Install

Officorama runs on Windows. An installer is planned; until then:

1. Install [Claude Code](https://code.claude.com/docs/en/setup) and sign in once by running `claude` in a terminal.
2. In PowerShell, install what is missing, then open a new PowerShell so that it is found:

   ```powershell
   winget install astral-sh.uv
   winget install Git.Git
   winget install GitHub.cli   # only for updates and pull requests, then once: gh auth login
   ```

3. Get the program and start it:

   ```powershell
   git clone https://github.com/Muslix/officorama.git
   cd officorama
   .\start_officorama.bat
   ```

The first start loads what it needs and takes about a minute. Then the office opens in a window of its own, or as a browser tab if you have neither Edge, Brave nor Chrome. From then on, double-click `start_officorama.bat`.

At the first start, the office tells you whether Claude Code is there and you are signed in, what it reads and where it keeps its own things. If something is missing, it shows the command for it. "See the demo" opens a made-up day beside it.

**Shortcut on the desktop:** `powershell -ExecutionPolicy Bypass -File scripts\verknuepfung.ps1`. Add `-Autostart` and the office opens whenever you sign in. You can switch that on and off later: gear at the top right, "Start with Windows".

**Just looking?** `uv run officorama start --demo --language en` shows a made-up day in two offices at http://127.0.0.1:8787. It needs neither Claude Code nor Windows.

## Your first office

An office is a folder. Press **Open an office**, or the `+` next to the office names, and choose your project's folder; folders where Claude Code ran recently are suggested.

- **Sessions you already have** in this folder sit down by themselves. You can watch them, but not write to them: the office can only reach sessions it started or resumed itself. To change that, end the session in its terminal and continue it in the office.
- **Start someone:** click the `+` above an empty desk, choose a role and start fresh, or carry on with an earlier session. A first task is optional.
- **Claude Code asks whether you trust the folder?** Answer that in the terminal once. The office tells you and shows the window.

Sessions started by the office run in Claude Code's auto mode (`--permission-mode auto`), by default in the background without a visible window. "Show terminal" on a person's card brings it up at any time. What still needs your approval is answered there, never in the office.

## Set up a team

One session is fine to start with. If you want several, press **Set up team …** at the top. The office looks at the names of files in the folder and suggests roles for a game, a website or program, or texts. You can change everything:

- **Roles:** what each one does, in one sentence. The lead hands out work and merges, the tester checks, the examiner looks back at the day.
- **Rules to start with:** a few sentences every session reads before it begins.
- **Size:** each role is a session of its own with its own usage. "Start with two" is a good beginning.

Roles and rules are kept on the board. No file is created in your project. Change them later under **Team**, and start everyone at once with **Start team**.

To save usage, **Lean sessions** lets you choose which plugins, MCP servers, skills and tools new sessions load at all.

## The board

Press `A` or click the board on the wall. Cards move from **Ideas** through **Up next**, **In progress** and **Review** to **Done**, and questions for you have a column of their own.

- **You** write cards, answer questions and decide on ideas. One sentence is enough; the lead fills in the rest and assigns it.
- **Sessions** work on the board through tools the office gives them: take a card, report, hand it in with evidence, ask you, write a handover.
- **Handovers** stay on the card. A fresh session with the same role reads them and carries on.
- **"Next task by itself"** gives a free person the next card for their role. It is off until you switch it on, never starts a session, and has limits for how many work at once and for your weekly limit.

Everything is in one database on your PC, backed up by itself. Under "Backup" you can put a readable copy into your project.

## Talk to sessions

Click a person or press their number. Their card shows what they are doing, your conversation and a message field.

- **Message:** if the session is working, it reads your message after the current step, otherwise at once. Until then you can withdraw it.
- **Pictures and files:** paste them with `Ctrl+V` or drop them into the field.
- **Hold:** stops a session as soon as its current step is done; **Resume** lets it carry on. "Hold everyone" does so in all offices.
- **To everyone here:** one message for the whole office. It tells you beforehand who can be reached.
- **Hand over and continue fresh:** when a conversation has grown long, the session writes its handover and a fresh one takes its place.

**For you** (key `F`) lists everything that is waiting for you, in all offices.

## End the day

**End the day** asks everyone to finish up, save their work and write a handover, and then sends them home. If you like, there is a meeting first: everyone says what held them up, and one change is tried out. Whether the PC can be turned off is shown at the top.

## Load and usage

- **Slots for heavy programs** (Settings, "How many may run at once"): one line per program, for example `Blender: 2`. When all slots are taken, sessions get in line and the office wakes them when it is their turn; next to "Computer" and on the person's card you see who is waiting. Sessions use their tool `platz` for this. In a script, put the command in front of what you want to start:

  ```powershell
  uv run --project C:\path\to\officorama officorama platz blender -- blender --background scene.blend
  uv run --project C:\path\to\officorama officorama platz godot --count 2 -- .\network_test.bat
  ```

  It waits, starts the command and frees the slot afterwards. What runs without asking is counted too. The office never ends a program, and if it is closed, scripts go on without a slot and say so.
- **Warning before the PC is full:** when the processor, memory or video memory has been at 90 % for a minute, "For you" names the biggest consumer. Both numbers are in the settings.
- **Load** (key `L`): CPU, GPU, RAM and video memory for each session and the programs it started, for the last hour.
- **Usage** (key `V`): tokens today, per person, and how full each conversation is.
- **Your weekly limit** is only known to the office if your own status line in Claude Code writes it to a file. Claude Code hands it to status line scripts as `rate_limits`. Write it to `%LOCALAPPDATA%\ClaudeDeck\usage.json` like this, with `ts` in milliseconds and `resets_at` in seconds:

  ```json
  {"ts": 1798804800000, "seven_day": {"used_percentage": 42, "resets_at": 1799200000}, "five_hour": {"used_percentage": 27, "resets_at": 1798815600}}
  ```

  Without that file everything else still works; "Usage" says that the limit is unknown.

## Git and pull requests

The office shows your branches and warns when two people change the same lines. It can also merge checked work for you, at the push of a button or by itself if you switch that on. It merges in a separate folder, runs your check command and never pushes with force.

Pull requests are off at first. Switch them on per office: for GitHub it uses your `gh` sign-in, for Forgejo a token that it keeps in the Windows Credential Manager.

## New versions

When there is a new version, a line above the room says what is new. **Update now** saves your data, sets up the new version next to the old one, tries it out and restarts the office. Your sessions keep running. If something fails, the old version stays.

- You need `gh`, signed in to any GitHub account.
- To go back: gear, "About". It tells you beforehand if anything would be lost.
- Versions live in `%LOCALAPPDATA%\Officorama\fassungen`. The folder you cloned stays as it is, so you do not need `git pull`.

## When something does not work

- **Nothing appears:** look for a console window in the taskbar, it says what went wrong. Then read `%LOCALAPPDATA%\Officorama\programm.log`, the latest entries are at the bottom.
- **A browser tab instead of a window of its own:** the window needs Edge, Brave or Chrome.
- **"Port 8787 is in use":** either an old office hangs; then end `pythonw.exe` in the Task Manager under "Details". Or another program has the port; then start with `.\start_officorama.bat --port 8790`.
- **A message does not arrive:** the person's card says why. Most often the session was started in a terminal and not by the office.
- **A session stands still and says something is selected in the terminal:** press "Clear selection" on the card. To copy from a terminal the office opened, right-click the title bar, "Edit", "Mark".
- **A session runs hidden and the office does not start:** `uv run officorama fenster` shows all terminals again. `uv run officorama weiter` resolves every "Hold".
- **Claude Code is newer than tested:** the office says so and only watches until it is adapted.
- **Anything else:** open "Diagnosis" at the bottom left. Its report contains no conversations; copy it into an [issue](https://github.com/Muslix/officorama/issues/new/choose).

Projects inside WSL do not work. What is tested on other PCs and what is only assumed is listed in [fremde-pcs.md](fremde-pcs.md) (German).

## Keys and commands

| Key | Opens |
| --- | --- |
| `0` | all offices side by side |
| `1` to `9` | a person's card |
| `F` | For you |
| `A` | the board |
| `L` / `V` | load / usage |
| `T` | timeline of the day, with search |
| `M` | media library |
| `E` | settings |
| `Esc` | closes what is open |

The commands are still named in German, like parts of the code:

```powershell
uv run officorama start      # with a console, at http://127.0.0.1:8787
uv run officorama messen     # load per session as a table
uv run officorama weiter     # resolves every "Hold", even if the office is not running
uv run officorama fenster    # shows all hidden terminals
uv run officorama platz blender -- <command>   # waits for a slot, then starts it
```

**Close it** with "Close the office" at the top right. If you only close the window, the office keeps running and recording; a double-click brings the window back.

## Remove it

Close the office, then delete the folder you cloned, `%LOCALAPPDATA%\Officorama` with your board and history, and the shortcut. To delete the one that starts it with Windows, press `Win`+`R` and enter `shell:startup`. Your projects and Claude Code stay as they are.
