# ADR 0007: Team-Dateien lesen, wie Menschen sie schreiben

- Status: angenommen; seit [ADR 0086](0086-team-ohne-dateien.md) sind alle diese Dateien nur noch Vorlage für die Übernahme
- Datum: 2026-12-28, geändert am 2026-12-31 (TB-169)

## Kontext

Aufgaben, Brett, Rückblick, Prüfung und Übergaben sind Markdown, das Menschen und Sitzungen von Hand pflegen. Kein Programm prüft den Aufbau. Eine Warnung bei jeder Abweichung liest nach
einem Tag niemand mehr, und eine übersehene Frage an den Nutzer hält das Team auf.

## Entscheidung

- **Eigener kleiner Leser** (`team/domain/markdown.py`) statt eines Pakets: Wir brauchen nur Tabellen, Überschriften und Absätze. Ein vollständiger Leser hielte sich an die Regeln von Markdown und
  gäbe bei unordentlichen Dateien weniger her, etwa bei einer Leerzeile mitten in der Tabelle.
- **Der Aufbau ist nie eine Warnung, solange etwas ankommt.** Unter `quellen` steht, was sich nicht lesen lässt; dann gilt der letzte Inhalt weiter. Die einzige Ausnahme ist eine gefüllte Tabelle in
  `AUFGABEN.md`, aus der keine Zeile zu lesen ist: Am 28.12.2026 zeigte die Wand still „In Arbeit 0“, obwohl fünf Leute eine Aufgabe hatten (TB-34).
- **Zwei Schreibweisen für „In Arbeit“:** die Aufgaben selbst, oder je Person eine Zeile `Wer | Läuft | Danach`. Der Leser bringt beide auf dieselben Aufgaben (`Task`), damit die Übernahme nur
  eine Form kennt. Was nur die zweite sagt, steht in `Plan`. Text ohne bekannte Nummer wird keine Aufgabe: Sonst hinge „Pause“ danach am Board.
- **Zwei Fassungen als Prüfung:** Was der Leser verzeiht, steht in `tests/team_files/unordentlich` und muss dasselbe ergeben wie `ordentlich`. Neue Freiheiten kommen dort dazu.
- **Im Zweifel eine Frage zu viel:** `**Wichtig:** F1 zuerst.` vor einer Tabelle ist eine Bemerkung und beendet den Abschnitt nicht. Bei Texten fürs Meeting ist es umgekehrt: Dort sagt eine Rolle
  lieber „nichts Neues“ als den Abschnitt darunter.
- **Keine dieser Dateien gilt mehr, sie sind nur noch Vorlage für die Übernahme** ([ADR 0073](0073-jedes-buero-am-board.md), [ADR 0086](0086-team-ohne-dateien.md)). Das Büro zählt darin nichts, meldet daraus kein „Fertig“ und keine geänderten Zeilen. Es sieht beim Start nach ihnen und danach höchstens einmal
  je Minute, damit die Knöpfe zum Übernehmen stimmen; für Vorschau und Übernehmen liest es die Aufgaben frisch.
- **Ein Ordner aus `ABLAUF.md` bleibt unter `docs`.** `..`, Laufwerke und Adressen gelten nicht: Der Inhalt einer Datei darf nicht bestimmen, was das Büro sonst noch liest.
- Die Typen (`Team`, `Task`, `Question` …) gehören dem Paket `team`; `buero` benutzt sie für den Stand.

## Folgen

- Das Büro sieht nur die Dateien im Ordner des Büros, nicht die Kopien in Worktrees. Was dort steht, erscheint, wenn es im Hauptordner ankommt.
- Was ein Büro erst nach langer Zeit übernimmt, ist noch da: Die Leser bleiben, auch wenn neue Büros keine Datei mehr haben.
