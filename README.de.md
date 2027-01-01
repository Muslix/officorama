# Officorama

**Sieh deine Claude-Code-Sitzungen als Team in einem animierten Büro: wer woran arbeitet, wer mit wem spricht, wer auf dich wartet und was jede Sitzung deinen PC kostet.**

[English](README.md) · Deutsch

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/office-de-dark.webp">
  <img alt="Ein Büro von schräg oben. Sechs Menschen sitzen an ihren Tischen, jeder ist eine Sitzung von Claude Code. Eine Person fragt: Soll der Leuchtturm rot oder weiß werden? Unten stehen CPU, GPU und RAM je Sitzung." src="docs/images/office-de-light.webp">
</picture>

> [!IMPORTANT]
> **Noch früh, und bisher nur für Windows.** Officorama entstand am 28.12.2026 als Werkzeug für einen Menschen an einem PC und ist dort täglich in Gebrauch. Ein Installationsprogramm gibt es noch nicht, du startest es aus diesem Ordner. Auf Linux läuft heute nur die Vorführung; beides ist [geplant](#wo-es-steht). Was auf anderen PCs getestet und was nur angenommen ist, steht in [docs/fremde-pcs.md](docs/fremde-pcs.md).

## Das Problem

Eine Sitzung von Claude Code passt in ein Terminal. Bei fünf oder sechs am selben Projekt geht der Überblick verloren: Eine wartet seit zwanzig Minuten auf eine Antwort, zwei ändern dieselbe Datei, und der Lüfter heult, ohne dass du weißt, wegen wem. Aufgaben und Übergaben liegen derweil in Markdown-Dateien, die in jedem Worktree anders aussehen.

Für Teile davon gibt es gute Werkzeuge. Was sie selbst über sich sagen, gelesen am 01.01.2027:

| Werkzeug | Auf einen Blick, wer wartet | Sitzungen starten und ihnen schreiben | Ein Board, von dem das ganze Team arbeitet | CPU, GPU und RAM je Sitzung | Läuft auf |
| --- | --- | --- | --- | --- | --- |
| Reiter im Terminal | ❌ | ✅ | ❌ | ❌ | überall |
| [Pixel Agents](https://github.com/pixel-agents-hq/pixel-agents) | ✅ Büro in Pixelgrafik | ✅ | ❌ als Vorhaben genannt | ❌ nicht erwähnt | Windows, Linux, macOS |
| [claude-code-kanban](https://github.com/NikiforovAll/claude-code-kanban) | ✅ beantwortet auch Freigaben | ✅ | ⚠️ zeigt die Aufgaben der einzelnen Sitzung | ❌ nicht erwähnt | wo Node.js läuft |
| [claude-view](https://github.com/tombelieber/claude-view) | ✅ mit Klängen | ✅ | ⚠️ zeigt Sitzungen als Karten | ⚠️ für den ganzen Rechner | macOS; bekommt nichts Neues mehr |
| **Officorama** | ✅ animiertes Büro | ✅ nur Sitzungen, die es selbst gestartet oder fortgesetzt hat | ✅ | ✅ samt den Programmen, die eine Sitzung startete | ⚠️ **nur Windows** |

Wer Pixelgrafik, ein selbst eingerichtetes Büro oder Linux und macOS will, nimmt Pixel Agents. Officorama ist für ein Team von Sitzungen, das über Tage an einem Projekt arbeitet.

## Was es kann

- **Ein Büro je Projekt.** Jede Sitzung ist ein Mensch an einem Tisch. Sie tippen, lesen, testen, gehen zu denen, denen sie schreiben, und melden sich, wenn sie dich brauchen.
- **„Für dich“.** Alles, was auf dich wartet, in einer Liste: Fragen, Freigaben, Ideen, Sitzungen, die feststecken. Fragen beantwortest du mit einem Klick, Freigaben im Terminal.
- **Ein Board für das ganze Team.** Karten, Fragen, Entscheidungen und Übergaben liegen in einer Datenbank auf deinem PC statt in Markdown-Dateien. Die Sitzungen lesen und schreiben dort mit eigenen Werkzeugen, und eine frische macht weiter, wo die letzte aufhörte.
- **Mit Sitzungen reden.** Einer schreiben oder allen, Bilder hineinziehen, anhalten, ein ganzes Team mit einem Klick starten.
- **Feierabend.** Alle machen fertig, schreiben ihre Übergabe und gehen heim; davor ein kurzes Meeting, was sich ändern soll.
- **Die Last je Sitzung.** CPU, GPU, RAM und Grafikspeicher der letzten Stunde, samt Godot, Blender oder Testläufen, die eine Sitzung startete.
- **Verbrauch.** Tokens je Person und je Karte. Gibt deine Statuszeile [das Wochenlimit weiter](docs/anleitung.md#last-und-verbrauch), auch, ob es reicht.
- **Git.** Branches, Überschneidungen, bevor sie zusammenstoßen, Pull Requests von GitHub oder Forgejo, wenn du es einschaltest, und Zusammenführen auf Knopfdruck.
- **Mediathek.** Bilder, Klänge, Filme und Sprites des Projekts, und was davon neu oder geändert ist.
- **Deutsch und Englisch,** hell und dunkel, ganz mit der Tastatur bedienbar.

## So sieht es aus

Ist die Arbeit getan, gehen alle zum Meeting an den Tisch:

![Sechs Menschen stehen von ihren Tischen auf, gehen durchs Büro und setzen sich um den Besprechungstisch.](docs/images/meeting-en.webp)

| Das Board | Eine Frage beantworten |
| --- | --- |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/board-de-dark.webp"><img alt="Board mit den Spalten Fragen, Ideen, Als Nächstes, In Arbeit, Prüfen und Fertig" src="docs/images/board-de-light.webp"></picture> | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/answer-de-dark.webp"><img alt="Die Karte einer Person mit der Frage nach der Farbe des Leuchtturms, zwei Antworten und einem Feld für eine Nachricht" src="docs/images/answer-de-light.webp"></picture> |
| **Die Last der letzten Stunde** | **Mehrere Büros** |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/load-de-dark.webp"><img alt="Kurven für CPU, RAM, GPU und Grafikspeicher, gestapelt nach Sitzung, darunter eine Tabelle der Programme" src="docs/images/load-de-light.webp"></picture> | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/building-de-dark.webp"><img alt="Zwei Büros nebeneinander" src="docs/images/building-de-light.webp"></picture> |

Alle Bilder stammen aus der eingebauten Vorführung. Ihre Projekte sind erfunden.

## Ausprobieren

Du brauchst Windows, [uv](https://docs.astral.sh/uv/) und [Git](https://git-scm.com/). In der PowerShell:

```powershell
winget install astral-sh.uv    # einmal, danach eine neue PowerShell öffnen
git clone https://github.com/Muslix/officorama.git
cd officorama
uv run officorama start --vorfuehrung
.\start_officorama.bat          # das echte Büro, in einem eigenen Fenster
```

Die Vorführung steht auf http://127.0.0.1:8787, braucht kein Claude Code und läuft auch auf Linux. Alles Weitere steht in der **[Anleitung](docs/anleitung.md)**: das erste Büro, ein Team einrichten, das Board, neue Versionen und was hilft, wenn etwas nicht geht.

## Was es liest und was deinen PC verlässt

- **Es liest** die Liste der Sitzungen und ihre Protokolle in `~/.claude`, das Git deines Projekts und die Lastwerte von Windows. Die Schlüssel dort liest es nie.
- **Es schreibt** nur in seinen eigenen Ordner, `%LOCALAPPDATA%\Officorama`. Dein Projekt ändert es nur, wenn du einen Knopf dafür drückst oder einschaltest, dass es Geprüftes von selbst zusammenführt.
- **Keine Telemetrie, kein Konto, kein Server.** Es antwortet nur auf `127.0.0.1`, und nichts aus Protokollen verlässt durch das Büro deinen PC. Ins Netz geht es für drei Dinge: GitHub nach einer neuen Version fragen, das ist abschaltbar; Pull Requests lesen, wenn du es einschaltest; und holen und pushen, wenn es für dich zusammenführt, mit Nummer und Titel der Karte in der Commit-Nachricht. Jede Verbindung steht in [ADR 0002](docs/adr/0002-nur-dieser-rechner.md).
- **Sitzungen, die es startet,** laufen im Auto-Modus von Claude Code (`--permission-mode auto`) und zählen zu deinem Verbrauch wie jede andere.

## Wo es steht

| Schritt | Was | Stand |
| --- | --- | --- |
| Büro, Board, Nachrichten, Last, Verbrauch | alles oben, auf Windows | ✅ fertig, täglich in Gebrauch an einem PC |
| Erster Start ohne Vorwissen | prüft, ob Claude Code da ist, und führt zum ersten Büro | ✅ fertig |
| Das Büro nimmt der Leitung Routine ab | Abgabe mit Beleg, Prüfwege, Platz für schwere Programme | 🔨 in Arbeit |
| Profile für andere Arten von Projekten | Webseiten, Apps, Film, Ton, Texte, Daten | 📋 geplant |
| Linux | Sitzungen, Last, Terminals, Nachrichten | 📋 geplant |
| Installationsprogramm für Windows, ein Befehl für Linux | ohne uv und Git | 📋 geplant |
| Codex im Team | neben Claude | 📋 geplant |
| macOS | | ❓ offen |

Nach je fünf Merges erscheint von selbst ein kleines [Release](https://github.com/Muslix/officorama/releases), mit dem, was neu und was behoben ist, auf Englisch.

## Mitmachen

Fehler und Ideen sind willkommen, siehe [CONTRIBUTING.md](CONTRIBUTING.md), gern auch auf Deutsch. Sicherheitslücken bitte [vertraulich](SECURITY.md) melden. Was das Programm tut, steht in der [Spezifikation](docs/spec.md), das Aussehen in [DESIGN.md](DESIGN.md), die Gründe in den [ADRs](docs/adr).

## Lizenz

[MIT](LICENSE). Schriften und Pakete von anderen nennt [docs/lizenzen](docs/lizenzen/README.md).

Officorama ist ein unabhängiges Projekt. Es stammt nicht von Anthropic und wird dort weder empfohlen noch betreut; Claude und Claude Code gehören Anthropic.
