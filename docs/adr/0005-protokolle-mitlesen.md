# ADR 0005: Protokolle mitlesen, ohne sie zu laden

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Die Protokolle von Claude Code sind bis zu 724 MB groß, wachsen laufend, ziehen beim Wechsel in einen Worktree in einen anderen Ordner um und haben keinen dokumentierten Aufbau.
Sie gehören Claude Code: Unser Lesen darf dort nie etwas aufhalten.

## Entscheidung

- `Follower` (`sitzungen/application/following.py`) wird etwa jede Sekunde gefragt, immer aus demselben Thread. Er liefert je Sitzung, was sie gerade tut (`Work`), was seit der vorigen Runde
  geschah (`News`), und einen Hinweis für `quellen`, wenn etwas nicht lesbar oder unverständlich ist.
- **Stelle und Anker:** Je Datei merken wir uns die Stelle hinter der letzten ganzen Zeile und die 64 Bytes davor. Stimmen sie noch, geht es dort weiter, auch in einem anderen Ordner. Stimmen
  sie nicht, ist die Datei kürzer oder eine andere, und der Einstieg beginnt neu.
- **Höchstens 8 MB auf einmal**, beim Einstieg vom Ende. Ist die Datei größer, kommt dabei einmal das erste MB dazu, nur für die ersten Nachrichten des Nutzers:
  Dort steht, wer die Sitzung ist. Eine halbe Zeile bleibt liegen, bis ihr Rest da ist. Offen ist eine Datei nur während des Lesens, unter Windows mit Erlaubnis zum Umbenennen und Löschen (`adapters/windows_files.py`); Pythons `open` gibt die nicht.
- **Ein Helfer, der beim Einstieg länger als zehn Minuten schweigt, gilt als fertig:** Was in seiner Datei offen ist, zählt nicht mehr. Seine letzten Zeilen sagen nur, wann er zuletzt schrieb (256 KB, mehr nur, wenn darin nichts Verständliches steht); das braucht die
  Warnung „hängt“ (ADR 0023).
- **Neu ist, was nach der vorigen Runde geschah**, nach dem Zeitstempel der Zeile. Beim Start ist nichts neu. Nach einem Neubeginn zählt nur, was später ist als alles schon Gesehene.
- **Überspringen ohne Zerlegen:** Ein Suchmuster über die rohen Bytes entscheidet, ob eine Zeile uns angeht. Erst dann wird sie gelesen. 200 unverständliche Zeilen am Stück gelten als geändertes Format.
- **Tätigkeit aus dem Befehl:** Die Sitzungen arbeiten fast nur über die Kommandozeile. `domain/shell.py` schätzt aus dem Befehl, ob er liest, schreibt, testet oder rendert.

## Folgen

- Das Protokoll sagt nicht, ob eine Sitzung noch läuft. Wer Personen zeigt, lässt die Sitzungsliste vorgehen: `idle` dort heißt, dass niemand arbeitet und keine Frage offen ist, außer ein Helfer arbeitet noch.
- Zusammenfassungen zählen ab dem Einstieg. Wer ganze Zeiträume auswertet, nimmt `TranscriptArchive` (`adapters/transcript_archive.py`): Es liest die Dateien von vorn, Zeile für Zeile, mit demselben `entries`.
- Dass ein Kontext gerade zusammengefasst wird, steht erst hinterher im Protokoll. Während es geschieht, wissen es nur die Hooks (ADR 0003).
- Tests spielen Protokolle mit `tests/claude.py` nach, einem Drehbuch mit gestellter Zeit.
