# Anleitung

Vom leeren PC bis zum Team bei der Arbeit. [English](guide.md) · [Zurück zur README](../README.de.md)

- [Einrichten](#einrichten)
- [Das erste Büro](#das-erste-büro)
- [Ein Team einrichten](#ein-team-einrichten)
- [Das Board](#das-board)
- [Mit Sessions reden](#mit-sessions-reden)
- [Feierabend](#feierabend)
- [Last und Verbrauch](#last-und-verbrauch)
- [Git und Pull Requests](#git-und-pull-requests)
- [Neue Versionen](#neue-versionen)
- [Wenn etwas nicht geht](#wenn-etwas-nicht-geht)
- [Tasten und Befehle](#tasten-und-befehle)
- [Entfernen](#entfernen)

## Einrichten

Officorama läuft auf Windows. Ein Installationsprogramm ist geplant, bis dahin geht es so:

1. [Claude Code](https://code.claude.com/docs/de/setup) installieren und einmal anmelden, indem du in einem Terminal `claude` startest.
2. In der PowerShell installieren, was fehlt, danach eine neue PowerShell öffnen, damit sie es findet:

   ```powershell
   winget install astral-sh.uv
   winget install Git.Git
   winget install GitHub.cli   # nur für neue Versionen und Pull Requests, dann einmal: gh auth login
   ```

3. Das Programm holen und starten:

   ```powershell
   git clone https://github.com/Muslix/officorama.git
   cd officorama
   .\start_officorama.bat
   ```

Beim ersten Mal lädt es, was es braucht, das dauert etwa eine Minute. Danach öffnet sich das Büro in einem eigenen Fenster, ohne Edge, Brave und Chrome als Reiter im Browser. Von da an genügt ein Doppelklick auf `start_officorama.bat`.

Beim ersten Start sagt das Büro, ob Claude Code da ist und du angemeldet bist, was es liest und wo es seine eigenen Sachen ablegt. Fehlt etwas, zeigt es den Befehl dafür. „Vorführung ansehen“ öffnet daneben einen erfundenen Tag.

**Verknüpfung auf dem Desktop:** `powershell -ExecutionPolicy Bypass -File scripts\verknuepfung.ps1`. Mit `-Autostart` öffnet sich das Büro auch bei jeder Anmeldung. Das lässt sich später ein- und ausschalten: Zahnrad oben rechts, „Mit Windows starten“.

**Nur mal ansehen?** `uv run officorama start --vorfuehrung` zeigt auf http://127.0.0.1:8787 einen erfundenen Tag in zwei Büros, ohne Claude Code und auch ohne Windows.

## Das erste Büro

Ein Büro ist ein Ordner. Drück auf **Büro eröffnen** oder auf das `+` neben den Namen der Büros und wähle den Ordner deines Projekts; Ordner, in denen zuletzt Claude Code lief, sind vorgeschlagen.

- **Sessions, die es dort schon gibt,** setzen sich von selbst. Du kannst ihnen zusehen, aber nicht schreiben: Das Büro erreicht nur, wen es selbst gestartet oder fortgesetzt hat. Um das zu ändern, beende die Session im Terminal und setze sie im Büro fort.
- **Jemanden starten:** Klick auf das `+` über einem leeren Tisch, wähle eine Rolle und beginne neu oder setze eine frühere Session fort. Ein erster Auftrag ist freiwillig.
- **Claude Code fragt, ob du dem Ordner vertraust?** Das beantwortest du einmal im Terminal. Das Büro sagt es und zeigt das Fenster.

Sessions, die das Büro startet, laufen im Auto-Modus von Claude Code (`--permission-mode auto`), voreingestellt im Hintergrund ohne Fenster. „Terminal zeigen“ in der Karte einer Person holt es jederzeit hervor. Was dann noch deine Freigabe braucht, beantwortest du dort, nie im Büro.

## Ein Team einrichten

Zum Anfangen reicht eine Session. Sollen es mehrere sein, drück oben auf **Team einrichten …**. Das Büro sieht sich die Namen der Dateien im Ordner an und schlägt Rollen für ein Spiel, eine Webseite oder ein Programm oder für Texte vor. Du kannst alles ändern:

- **Rollen:** was jede macht, in einem Satz. Die Leitung verteilt und führt zusammen, der Tester prüft, der Prüfer sieht auf den Tag zurück.
- **Regeln zum Anfangen:** ein paar Sätze, die jede Session liest, bevor sie beginnt.
- **Größe:** Jede Rolle ist eine eigene Session mit eigenem Verbrauch. „Zu zweit anfangen“ ist ein guter Beginn.

Rollen und Regeln stehen am Board, in deinem Projekt entsteht keine Datei. Später änderst du sie unter **Team**, und **Team starten** holt alle auf einmal.

Um Verbrauch zu sparen, legst du unter **Schlanke Sessions** fest, welche Plugins, MCP-Server, Skills und Werkzeuge neue Sessions überhaupt laden.

## Das Board

Drück `A` oder klick auf das Board an der Wand. Karten wandern von **Ideen** über **Als Nächstes**, **In Arbeit** und **Prüfen** nach **Fertig**, und Fragen an dich haben eine eigene Spalte.

- **Du** schreibst Karten, beantwortest Fragen und entscheidest über Ideen. Ein Satz genügt, die Leitung ergänzt den Rest und verteilt sie.
- **Die Sessions** arbeiten am Board mit Werkzeugen, die sie vom Büro bekommen: Karte nehmen, melden, mit Beleg abgeben, dich fragen, eine Übergabe schreiben.
- **Übergaben** bleiben an der Karte. Eine frische Session mit derselben Rolle liest sie und macht weiter.
- **„Nächste Aufgabe von selbst“** gibt jemandem, der frei ist, die nächste Karte für seine Rolle. Es ist aus, bis du es einschaltest, startet nie eine Session und hat Grenzen dafür, wie viele zugleich arbeiten, und für dein Wochenlimit.

Alles liegt in einer Datenbank auf deinem PC und wird von selbst gesichert. Unter „Sicherung“ legst du auf Wunsch eine lesbare Kopie ins Projekt.

## Mit Sessions reden

Klick auf eine Person oder drück ihre Nummer. In ihrer Karte steht, was sie gerade tut, euer Gespräch und ein Feld für Nachrichten.

- **Nachricht:** Arbeitet die Session, liest sie deine Nachricht nach dem laufenden Schritt, sonst sofort. Bis dahin kannst du sie zurückziehen.
- **Bilder und Dateien:** mit `Strg+V` einfügen oder ins Feld ziehen.
- **Hold:** hält eine Session an, sobald ihr laufender Schritt fertig ist, **Weiter** lässt sie weitermachen. „Hold für alle“ gilt in allen Büros.
- **An alle im Büro:** eine Nachricht für alle. Vorher steht da, wen sie erreicht.
- **Übergeben und frisch weitermachen:** Ist ein Gespräch lang geworden, schreibt die Session ihre Übergabe, und eine frische nimmt ihren Platz ein.

**Für dich** (Taste `F`) nennt alles, was auf dich wartet, aus allen Büros.

## Feierabend

**Feierabend** bittet alle, fertig zu machen, ihre Arbeit zu sichern und eine Übergabe zu schreiben, und schickt sie danach heim. Wenn du magst, gibt es vorher ein Meeting: Jeder sagt, was ihn aufhielt, und eine Änderung wird ausprobiert. Ob der PC aus kann, steht oben.

## Last und Verbrauch

- **Plätze für schwere Programme** (Einstellungen, „So viele zugleich“): je Zeile ein Programm, etwa `Blender: 2`. Sind alle Plätze belegt, stellen sich die Sessions an, und das Büro weckt sie, wenn sie dran sind; neben „Rechner“ und in der Karte der Person steht, wer wartet. Sessions nehmen dafür ihr Werkzeug `platz`. In einem Skript steht der Befehl vor dem, was starten soll:

  ```powershell
  uv run --project C:\Pfad\zu\officorama officorama platz blender -- blender --background szene.blend
  uv run --project C:\Pfad\zu\officorama officorama platz godot --anzahl 2 -- .\netztest.bat
  ```

  Er wartet, startet und gibt den Platz danach frei. Was ohne zu fragen läuft, zählt mit. Das Büro beendet nie ein Programm, und ist es zu, laufen Skripte mit einem Hinweis ohne Platz weiter.
- **Warnung, bevor der PC voll ist:** Sind Prozessor, Arbeitsspeicher oder Grafikspeicher eine Minute lang zu 90 % belegt, nennt „Für dich“ den größten Verbraucher. Beide Zahlen stehen in den Einstellungen.
- **Last** (Taste `L`): CPU, GPU, RAM und Grafikspeicher pro Session und der Programme, die sie startete, für die letzte Stunde.
- **Verbrauch** (Taste `V`): Tokens heute, je Person, und wie voll jedes Gespräch ist.
- **Dein Wochenlimit** kennt das Büro nur, wenn deine eigene Statuszeile in Claude Code es in eine Datei schreibt. Claude Code gibt es dem Skript der Statuszeile als `rate_limits`. Schreib es so nach `%LOCALAPPDATA%\ClaudeDeck\usage.json`, `ts` in Millisekunden und `resets_at` in Sekunden:

  ```json
  {"ts": 1798804800000, "seven_day": {"used_percentage": 42, "resets_at": 1799200000}, "five_hour": {"used_percentage": 27, "resets_at": 1798815600}}
  ```

  Ohne die Datei geht alles andere trotzdem; „Verbrauch“ sagt dann, dass das Limit unbekannt ist.

## Git und Pull Requests

Das Büro zeigt deine Branches und warnt, wenn zwei dieselben Zeilen ändern. Geprüfte Arbeit führt es auf Knopfdruck für dich zusammen, oder von selbst, wenn du das einschaltest. Es tut das in einem eigenen Ordner, lässt deinen Prüfbefehl laufen und pusht nie mit Gewalt.

Pull Requests sind erst einmal aus. Du schaltest sie je Büro ein: Für GitHub nimmt es deine Anmeldung von `gh`, für Forgejo ein Token, das es in der Anmeldeinformationsverwaltung von Windows ablegt.

## Neue Versionen

Gibt es eine neue Version, steht über dem Raum eine Zeile mit dem, was neu ist, auf Englisch. **Jetzt aktualisieren** sichert deine Daten, richtet die neue daneben ein, probiert sie aus und startet das Büro neu. Deine Sessions laufen weiter. Klappt etwas nicht, bleibt die alte.

- Du brauchst dafür `gh`, angemeldet mit irgendeinem Konto bei GitHub.
- Zurück geht es unter Zahnrad, „Über“. Vorher steht da, ob dabei etwas verloren ginge.
- Die Versionen liegen in `%LOCALAPPDATA%\Officorama\fassungen`. Der Ordner, den du geholt hast, bleibt, wie er ist, `git pull` brauchst du also nicht. Wer wieder mit dem Code aus diesem Ordner starten will, löscht bei geschlossenem Büro `%LOCALAPPDATA%\Officorama\fassung.txt`.

## Wenn etwas nicht geht

- **Es erscheint nichts:** Sieh in der Taskleiste nach einem Konsolenfenster, dort steht, was nicht klappte. Dann lies `%LOCALAPPDATA%\Officorama\programm.log`, das Neueste steht unten.
- **Ein Reiter statt eines eigenen Fensters:** Das eigene Fenster gibt es nur mit Edge, Brave oder Chrome.
- **„Port 8787 ist belegt“:** Entweder hängt ein altes Büro, dann im Task-Manager unter „Details“ `pythonw.exe` beenden. Oder ein anderes Programm hat den Port, dann mit `.\start_officorama.bat --port 8790` starten. In einer Verknüpfung gehört `--port 8790` hinter das „Ziel“.
- **Eine Nachricht kommt nicht an:** In der Karte der Person steht, warum. Meist wurde die Session in einem Terminal gestartet und nicht vom Büro.
- **Eine Session steht still, weil im Terminal etwas markiert ist:** Drück in der Karte auf „Markierung aufheben“. Um aus einem Terminal des Büros zu kopieren: Rechtsklick auf die Titelleiste, „Bearbeiten“, „Markieren“.
- **Eine Session läuft versteckt, und das Büro startet nicht:** `uv run officorama fenster` zeigt alle Terminals wieder. `uv run officorama weiter` löst jedes „Hold“.
- **Claude Code ist neuer als getestet:** Das Büro sagt es und sieht nur noch zu, bis es angepasst ist.
- **Alles andere:** Öffne unten links „Diagnose“. Der Bericht enthält keine Gespräche; kopier ihn in ein [Issue](https://github.com/Muslix/officorama/issues/new/choose).

Projekte in WSL gehen nicht. Was auf anderen PCs getestet und was nur angenommen ist, steht in [fremde-pcs.md](fremde-pcs.md).

## Tasten und Befehle

| Taste | Öffnet |
| --- | --- |
| `0` | alle Büros nebeneinander |
| `1` bis `9` | die Karte einer Person |
| `F` | Für dich |
| `A` | das Board |
| `L` / `V` | Last / Verbrauch |
| `T` | den Tagesverlauf mit Suche |
| `M` | die Mediathek |
| `E` | die Einstellungen |
| `Esc` | schließt, was offen ist |

```powershell
uv run officorama start      # mit Konsole, auf http://127.0.0.1:8787
uv run officorama messen     # Last pro Session als Tabelle
uv run officorama weiter     # löst jedes „Hold“, auch wenn das Büro nicht läuft
uv run officorama fenster    # zeigt alle versteckten Terminals
uv run officorama platz blender -- <Befehl>   # wartet auf einen Platz und startet ihn dann
```

**Beenden:** oben rechts „Büro schließen“. Wer nur das Fenster zumacht, lässt das Büro weiterlaufen, es schreibt dann weiter den Verlauf mit. Ein Doppelklick holt das Fenster zurück.

## Entfernen

Schließ das Büro, dann lösch den Ordner, den du geholt hast, `%LOCALAPPDATA%\Officorama` mit Board und Verlauf und die Verknüpfung. Die für den Autostart findest du mit `Win`+`R` und `shell:startup`. Deine Projekte und Claude Code bleiben, wie sie sind.
