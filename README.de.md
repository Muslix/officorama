# Officorama

**Deine Claude-Code-Sessions als Team in einem animierten Büro. Du siehst, wer woran arbeitet, wer mit wem spricht, wer auf dich wartet und wie viel Leistung jede Session auf deinem PC braucht.**

[English](README.md) · Deutsch · [Website](https://officorama.mwolfer.de/de/)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/office-de-dark.webp">
  <img alt="Ein Büro von schräg oben. Sechs Leute sitzen an ihren Tischen, hinter jedem steckt eine Session von Claude Code. Greta fragt: Soll der Leuchtturm rot oder weiß werden? Unten stehen CPU, GPU und RAM pro Session." src="docs/images/office-de-light.webp">
</picture>

> [!IMPORTANT]
> **Early Access, bisher nur für Windows.** Officorama ist jeden Tag im Einsatz, aber erst bei einer Person an einem PC. Einen Installer gibt es noch nicht, du startest es direkt aus dem Ordner. Unter Linux läuft bisher nur die Demo. Beides ist [geplant](#wo-es-steht). Was auf anderen PCs schon getestet ist und was nicht, steht in [docs/fremde-pcs.md](docs/fremde-pcs.md).

## Das Problem

Mit einer Session von Claude Code reicht ein Terminal. Bei fünf oder sechs am selben Projekt verlierst du den Überblick: Eine wartet seit zwanzig Minuten auf deine Antwort, zwei ändern dieselbe Datei, und der Lüfter dreht hoch, ohne dass du weißt, wer schuld ist. Aufgaben und Übergaben liegen in Markdown-Dateien, die in jedem Worktree anders aussehen.

Für einiges davon gibt es schon gute Tools. Das hier sagen sie über sich selbst (Stand 01.01.2027):

| Tool | Zeigt sofort, wer wartet | Sessions starten und anschreiben | Gemeinsames Board fürs ganze Team | CPU, GPU und RAM pro Session | Läuft auf |
| --- | --- | --- | --- | --- | --- |
| Reiter im Terminal | ❌ | ✅ | ❌ | ❌ | überall |
| [Pixel Agents](https://github.com/pixel-agents-hq/pixel-agents) | ✅ Büro in Pixelgrafik | ✅ | ❌ steht auf der Roadmap | ❌ nicht erwähnt | Windows, Linux, macOS |
| [claude-code-kanban](https://github.com/NikiforovAll/claude-code-kanban) | ✅ beantwortet auch Freigaben | ✅ | ⚠️ zeigt die Aufgaben der einzelnen Session | ❌ nicht erwähnt | wo Node.js läuft |
| [claude-view](https://github.com/tombelieber/claude-view) | ✅ mit Klängen | ✅ | ⚠️ zeigt Sessions als Karten | ⚠️ für den ganzen Rechner | macOS; wird nicht mehr weiterentwickelt |
| **Officorama** | ✅ animiertes Büro | ✅ nur Sessions, die es selbst gestartet oder fortgesetzt hat | ✅ | ✅ mit allen Programmen, die eine Session gestartet hat | ⚠️ **nur Windows** |

Du willst Pixelgrafik, dein Büro selbst einrichten oder brauchst Linux oder macOS? Dann nimm Pixel Agents. Officorama passt, wenn ein Team aus mehreren Sessions tagelang am selben Projekt arbeitet.

## Was es kann

- **Ein Büro pro Projekt.** Jede Session hat ihren Platz im Büro. Du siehst deine Leute tippen, lesen und testen. Schreibt jemand einem anderen, geht er zu ihm rüber, und wer dich braucht, meldet sich.
- **„Für dich“.** Alles, was auf dich wartet, in einer Liste: Fragen, Freigaben, Ideen und Sessions, die feststecken. Fragen beantwortest du mit einem Klick, Freigaben gibst du im Terminal.
- **Ein Board für das ganze Team.** Karten, Fragen, Entscheidungen und Übergaben liegen in einer Datenbank auf deinem PC statt in Markdown-Dateien. Die Sessions greifen selbst darauf zu, und eine neue macht da weiter, wo die letzte aufgehört hat.
- **Direkt anschreiben.** Schreib einer Session oder allen, zieh Bilder rein, halte sie an oder starte mit einem Klick das ganze Team.
- **Feierabend.** Alle machen ihre Arbeit fertig, schreiben eine Übergabe und gehen nach Hause. Vorher gibt es ein kurzes Meeting: Was soll sich ändern?
- **Auslastung pro Session.** CPU, GPU, RAM und Grafikspeicher der letzten Stunde, auch von Godot, Blender oder Testläufen, die eine Session gestartet hat.
- **Platz für schwere Programme.** Du sagst, wie viele Blender oder Godot zugleich laufen dürfen. Die übrigen Sessions stellen sich an und werden geweckt, wenn sie dran sind.
- **Verbrauch.** Tokens pro Person und pro Karte. Wenn deine Statuszeile [das Wochenlimit weitergibt](docs/anleitung.md#last-und-verbrauch), siehst du auch, ob es noch reicht.
- **Git.** Du siehst alle Branches und wo sich zwei in die Quere kommen, bevor es Konflikte gibt. Mergen geht per Knopfdruck, und Pull Requests von GitHub oder Forgejo kannst du dazuschalten.
- **Mediathek.** Alle Bilder, Sounds, Videos und Sprites des Projekts, und was davon neu oder geändert ist.
- **Deutsch und Englisch,** hell und dunkel, komplett per Tastatur bedienbar.

## So sieht es aus

Wenn die Arbeit erledigt ist, treffen sich alle zum Meeting:

![Sechs Leute stehen von ihren Tischen auf, gehen durchs Büro und setzen sich um den Besprechungstisch.](docs/images/meeting-en.webp)

| Das Board | Eine Frage beantworten |
| --- | --- |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/board-de-dark.webp"><img alt="Board mit den Spalten Fragen, Ideen, Als Nächstes, In Arbeit, Prüfen und Fertig" src="docs/images/board-de-light.webp"></picture> | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/answer-de-dark.webp"><img alt="Die Karte einer Person mit der Frage nach der Farbe des Leuchtturms, zwei Antworten und einem Feld für eine Nachricht" src="docs/images/answer-de-light.webp"></picture> |
| **Auslastung der letzten Stunde** | **Mehrere Büros** |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/load-de-dark.webp"><img alt="Kurven für CPU, RAM, GPU und Grafikspeicher, gestapelt nach Session, darunter eine Tabelle der Programme" src="docs/images/load-de-light.webp"></picture> | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/building-de-dark.webp"><img alt="Zwei Büros nebeneinander" src="docs/images/building-de-light.webp"></picture> |

Alle Bilder kommen aus der eingebauten Demo, die Projekte darin sind erfunden.

## Ausprobieren

Du brauchst Windows, [uv](https://docs.astral.sh/uv/) und [Git](https://git-scm.com/). In der PowerShell:

```powershell
winget install astral-sh.uv    # einmal, danach eine neue PowerShell öffnen
git clone https://github.com/Muslix/officorama.git
cd officorama
uv run officorama start --vorfuehrung
.\start_officorama.bat          # das echte Büro, in einem eigenen Fenster
```

Die Demo läuft unter http://127.0.0.1:8787, auch auf Linux und ganz ohne Claude Code. Alles andere steht in der **[Anleitung](docs/anleitung.md)**: dein erstes Büro, ein Team einrichten, das Board, Updates und was du tun kannst, wenn etwas nicht klappt.

## Was es liest und was deinen PC verlässt

- **Es liest** die Liste der Sessions und ihre Protokolle in `~/.claude`, das Git deines Projekts und die Auslastung, die Windows meldet. Die Schlüssel in `~/.claude` fasst es nie an.
- **Es schreibt** nur in seinen eigenen Ordner, `%LOCALAPPDATA%\Officorama`. An deinem Projekt ändert es nur etwas, wenn du auf einen Knopf dafür drückst oder das automatische Mergen geprüfter Arbeit einschaltest.
- **Keine Telemetrie, kein Konto, kein Server.** Officorama ist nur auf deinem PC unter `127.0.0.1` erreichbar und schickt nichts aus deinen Protokollen raus. Ins Netz geht es nur für drei Dinge: Es fragt bei GitHub nach einer neuen Version (abschaltbar), es liest Pull Requests, wenn du das einschaltest, und es holt und pusht, wenn es für dich mergt; in der Commit-Nachricht stehen dann Nummer und Titel der Karte. Jede Verbindung steht in [ADR 0002](docs/adr/0002-nur-dieser-rechner.md).
- **Sessions, die es startet,** laufen im Auto-Modus von Claude Code (`--permission-mode auto`) und verbrauchen dein Kontingent wie jede andere.

## Wo es steht

| Schritt | Was | Stand |
| --- | --- | --- |
| Büro, Board, Nachrichten, Auslastung, Verbrauch | alles oben, unter Windows | ✅ fertig, läuft täglich auf einem PC |
| Erster Start ohne Vorwissen | prüft, ob Claude Code installiert ist, und führt dich zum ersten Büro | ✅ fertig |
| Weniger Routine für die Leitung | Abgabe mit Nachweis, Prüfwege, Platz für schwere Programme | 🔨 in Arbeit |
| Profile für andere Arten von Projekten | Webseiten, Apps, Film, Ton, Texte, Daten | 📋 geplant |
| Linux | Sessions, Auslastung, Terminals, Nachrichten | 📋 geplant |
| Installer für Windows, ein Befehl für Linux | ohne uv und Git | 📋 geplant |
| Codex im Team | neben Claude | 📋 geplant |
| macOS | | ❓ offen |

Alle fünf Merges erscheint automatisch ein kleines [Release](https://github.com/Muslix/officorama/releases). Die Release Notes sind auf Englisch.

## Mitmachen

Bugs und Ideen sind willkommen, gern auch auf Deutsch. Wie das geht, steht in [CONTRIBUTING.md](CONTRIBUTING.md). Sicherheitslücken meldest du bitte [vertraulich](SECURITY.md). Was das Programm genau macht, steht in der [Spezifikation](docs/spec.md), das Design in [DESIGN.md](DESIGN.md), und warum es so gebaut ist, in den [ADRs](docs/adr).

## Lizenz

[MIT](LICENSE). Schriften und Pakete von anderen nennt [docs/lizenzen](docs/lizenzen/README.md).

Officorama ist ein unabhängiges Projekt und steht in keiner Verbindung zu Anthropic. Claude und Claude Code gehören Anthropic.
