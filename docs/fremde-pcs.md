# Auf welchen PCs das Büro läuft

Das Büro ist an einem einzigen PC entstanden: Windows auf Deutsch, eine Karte von AMD, Windows Terminal, Brave, ein Abo von Claude. Diese Seite sagt, was auf anderen PCs gilt und woher wir das wissen.
**Test** heißt: Ein Test im Repo hält es fest. **Annahme** heißt: An einem solchen PC hat es noch niemand ausprobiert, der Grund steht dabei. Ändert sich etwas daran, ändert sich die Zeile im selben Pull Request.

## Geht

| Was | Woher wir es wissen |
| --- | --- |
| **Grafikkarte von AMD oder NVIDIA** mit eigenem Speicher | Annahme für NVIDIA: Gemessen wird mit den Leistungsindikatoren von Windows, die für jeden Hersteller gleich heißen, die Größe nennt DXGI. An einer Karte von AMD gemessen ([ADR 0006](adr/0006-summe-der-last.md)). |
| **Zwei Grafikkarten,** etwa eine im Prozessor und eine gesteckte | Test `test_cards.py`: Jede Einheit zählt je Karte, zwei halb belegte Karten ergeben nicht 100 %. Der Speicher zählt zusammen. |
| **Keine Grafikkarte mit eigenem Speicher** | Test `test_cards.py`: Statt eines Balkens steht „Keine Karte mit eigenem Speicher“ da. |
| **Windows auf Englisch** oder in einer anderen Sprache | Annahme: Die Indikatoren fragt das Büro unter ihrem englischen Namen ab, den Windows überall kennt, und Git antwortet ihm immer auf Englisch (Test `test_run_git.py`). Die Oberfläche spricht Deutsch und Englisch ([ADR 0024](adr/0024-zwei-sprachen.md)). |
| **Andere Zeitzone** | Annahme: Tage und Uhrzeiten sind die des PCs. Am 31.12.2026 liefen die Tests der Seite einmal mit der Uhr von Los Angeles und einmal mit der von Kalkutta durch, die des Servers mit der von Los Angeles bis auf sieben, die eine Uhrzeit aus Berlin fest erwarten. |
| **Umlaute oder Leerzeichen** im Namen des Benutzers und im Ordner | Test `test_launch.py`: Ein Benutzer „Jörg Müßig“ startet Sitzungen. Mit einer `claude.cmd` von npm ist es eine Annahme, ihre Zeile entsteht nach den Regeln aus ADR 0021. |
| **Kein Windows Terminal** | Test `test_launching.py`: Voreingestellt braucht es niemand. Wer „mit Fenster“ wählt, bekommt dann ein gewöhnliches Konsolenfenster. |
| **Claude Code** über das Installationsprogramm, über `winget` oder über npm | Test `test_launch.py`: Gesucht wird im Pfad, dann an den üblichen Stellen. Fehlt es, sagt das Büro das beim ersten Start und beim Starten einer Sitzung, mit dem Befehl zum Installieren (Test `test_first_start.py`). Auf einem frischen Windows hat es noch niemand ausprobiert. |
| **Claude Code oder Codex mit eigenem Ordner** (`CLAUDE_CONFIG_DIR`, `CODEX_HOME`) | Test `test_command_line.py`, `test_slim.py`: Das Büro liest dort. Die Variable muss für den Benutzer gesetzt sein, nicht nur in einem Terminal. |
| **Edge, Brave oder Chrome** | Test `test_window.py`: eigenes Fenster ohne Adresszeile. |
| **Projekt auf einem verbundenen Netzlaufwerk** (`Z:\…`) | Annahme: Für Programme ist es ein Laufwerk wie jedes andere. Ist es weg, steht das Büro nach zwei Sekunden als „nicht da“ in der Liste, statt alles aufzuhalten. |
| **Schreibtisch oder Dokumente in OneDrive** | Annahme: Wo der Schreibtisch liegt, sagt Windows; einen festen Pfad gibt es nicht. |
| **Bildschirm ab 1280 × 600 Punkten:** 1366 × 768 mit 100 %, 1920 × 1080 bis 150 %, 4K bis 300 % | Test `test_other_computers.py`: Nichts ragt heraus, nichts verlangt Scrollen. |
| **Andere Spiele-Engine oder keine** | Test `test_shell.py`, `test_programs.py`: Ohne Godot steht ein Sofa statt der Testrechner. Unity und Unreal stehen mit ihrem Namen in der Last, ihre Tests heißen „testet“. |
| **Befehle anderer Projekte:** `flutter test`, `gradlew test`, `mvn verify`, `xcodebuild test`, `ffmpeg` und Ähnliches | Test `test_shell.py`: Sie heißen „testet“ und „rendert“, nicht „schreibt“. |

## Geht eingeschränkt

| Was | Was fehlt | Was das Programm sagt | Woher wir es wissen |
| --- | --- | --- | --- |
| **Grafik im Prozessor** (Intel, AMD) | Die Last stimmt. Kartenspeicher gibt es nicht zu zeigen; hat der PC mehr als 256 MB dafür abgezweigt, steht nur dieser Teil da. | „Keine Karte mit eigenem Speicher“ | Test `test_cards.py` für die Grenze; wie viel ein PC abzweigt, ist eine Annahme. |
| **Windows misst die Grafikkarte nicht** (virtuelle Maschine, sehr alter Treiber) | Die GPU steht auf 0 %. | Eine Warnung in der Diagnose | Annahme: Die Indikatoren gibt es seit Treibern nach WDDM 2.0. |
| **Nur Firefox oder ein anderer Browser** | Das Büro ist ein Reiter, und jeder Doppelklick öffnet einen neuen. | Die [Anleitung](anleitung.md), „Wenn etwas nicht geht“ | Test `test_window.py` |
| **Projekt unter `\\server\…`,** Claude Code über npm | Sitzungen lassen sich nicht starten: Die `.cmd` von npm landet dort im Windows-Ordner statt im Projekt. | Absage mit dem Rat, den Ordner als Laufwerk zu verbinden | Test `test_launching.py`. Mit `claude.exe` geht es (Annahme). |
| **Ordner gehört einem anderen Benutzer** (Netzlaufwerk, zweites Konto) | Git verweigert die Auskunft. | Es nennt den Grund und wo der Befehl steht, der den Ordner freigibt | Test `test_run_git.py` |
| **Projekt in OneDrive** | Liegt eine Datei nur in der Cloud, lädt OneDrive sie herunter, sobald das Büro sie liest, und Bilder kommen langsamer. | Nichts, denn von außen sieht es aus wie eine langsame Platte. | Annahme aus der Funktionsweise von OneDrive. Besser: „Immer auf diesem Gerät behalten“. |
| **Fenster unter 1280 × 560 Punkten:** 1920 × 1080 mit 200 %, 1366 × 768 mit 125 % | Leisten werden eng und überdecken sich. | Eine Zeile oben: „Mit Strg und Minus wird alles kleiner und passt hinein.“ | Test `test_other_computers.py` |
| **Limit des Abos** | Das Büro kennt es nur aus einer Datei, die eine Statuszeile von Claude Code schreibt (Spec 3.7). Ohne sie bleibt es unbekannt. | „Verbrauch“ sagt, dass es unbekannt ist und warum. „Nächste Aufgabe von selbst“ sagt, dass seine Grenze dann nicht gilt. Der Verbrauch selbst stimmt trotzdem. | Test `test_limit.py`, `test_other_computers.py`, `dispatch.test.mjs` |
| **API-Schlüssel statt Abo** | Es gibt kein Limit, und Kosten in Euro zeigt das Büro nicht. | wie oben | wie oben |
| **Godot aus `scoop` oder `winget`** | Heißt die Datei nur `godot.exe`, belegt sie keinen Testrechner. Sie steht in der Last. | Nichts | Test `test_programs.py`. Von godotengine.org und aus Steam zählt sie. |

## Geht nicht

| Was | Was das Programm sagt | Warum | Woher wir es wissen |
| --- | --- | --- | --- |
| **Projekte in WSL** (`\\wsl$\…`) | Absage beim Öffnen, mit Grund | Die Prozesse darin sieht Windows nur als einen, siehe Spec 3.5. | Test `test_office_folders.py` |
| **Linux** | Personen und Last „lassen sich nur unter Windows lesen“ | Entschieden, kommt als Letztes. | Test `test_command_line.py`, `test_other_computers.py` |
| **macOS** | wie Linux | Offen: Darüber entscheidet der Nutzer, wenn Linux läuft (31.12.2026). | Annahme: Das Programm fragt nur, ob es unter Windows läuft, und auf Linux ist die Antwort getestet. |
