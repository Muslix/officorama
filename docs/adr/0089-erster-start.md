# ADR 0089: Der erste Start fragt nur, was er sieht, und zeigt die Vorführung nebenher

- Status: angenommen
- Datum: 2027-01-01
- Ergänzt: [ADR 0004](0004-stand-aus-quellen.md) (Vorführung), [ADR 0017](0017-bueros-anhaengen.md) (Büros eröffnen)

## Kontext

Wer das Büro zum ersten Mal öffnet, sah bisher nur den Knopf für den Ordner. Ob Claude Code da ist und jemand angemeldet, merkte er erst, wenn die erste Sitzung nicht startete. Was das Büro liest, stand nur in der Doku.

**Was immer gilt:** Die Seite schreibt nichts, ruft `claude` nicht auf und hält niemanden auf. Ein Ordner lässt sich wählen, auch wenn noch etwas fehlt.

## Entscheidung

- **Erster Start heißt: Hier war noch nie ein Büro offen.** Das sagt `einstellungen.json` schon: Der Schlüssel `bueros` steht dort, sobald jemand eines eröffnet, und bleibt als leere Liste, wenn er alle schließt. Ein eigener Merker („Einführung gesehen“) könnte davon abweichen. Ist die Datei nicht lesbar, ist es kein erster Start: Dann sagt die Seite das.
- **Ob Claude Code da ist,** sucht dieselbe Funktion, mit der das Büro es auch startet (`find_claude`).
- **Ob jemand angemeldet ist,** liest das Büro daran ab, dass ein Eintrag da ist: das Konto in `.claude.json`, ein Schlüssel in `settings.json` oder eine Variable in der Umgebung. Der Wert verlässt `claude_setup.py` nie. Ist eine Datei nicht zu verstehen, steht „nicht zu erkennen“ da, nicht „fehlt“.
- **Die Vorführung läuft in demselben Programm auf einem zweiten, freien Port** (`SideStage`), erst auf Knopfdruck. Ein eigener Port trennt auch, was sich der Browser je Seite merkt. Sie endet, wenn eine Minute lang niemand hinsieht, und immer mit dem Büro.
- **Die Seite baut ihre Zeilen aus einer Liste** (`steps` in `first-start.mjs`). Eine Zeile „System“ (TB-149) kommt dort dazu.

Verworfen:

- **`claude auth status`:** Es wüsste es genauer, erneuert dabei aber die Anmeldung und schreibt in `~/.claude`. Das Büro sieht nur zu.
- **Die Vorführung als zweites Programm:** ein zweites Python mit eigenem Speicher, das beim Beenden übrig bleiben kann.
- **Die Vorführung im echten Büro umschalten:** Jede Quelle müsste beides können, und Erfundenes geriete neben Echtes.

## Was bei Störungen geschieht

| Fall | Folge |
| --- | --- |
| zweimal auf „Vorführung ansehen“, auch aus zwei Fenstern | dieselbe Adresse, es läuft eine. In einer anderen Sprache ersetzt die neue die alte |
| sie startet nicht in zehn Sekunden, oder kein Port ist frei | die Seite sagt es, das Büro läuft weiter, nichts bleibt übrig |
| das Büro schließt, während jemand zusieht | sie endet mit |
| eine Minute weg, dann „Vorführung ansehen“ | sie beginnt von vorn |
| der Nutzer installiert Claude Code bei offener Seite | sie sieht nach, wenn er in ihr Fenster zurückkommt, und auf „Noch einmal nachsehen“ |

## Folgen

- **Eine abgelaufene Anmeldung erkennt das Büro nicht.** Dann fragt Claude Code selbst danach, sobald die erste Sitzung startet.
- **Annahme:** Nach dem Abmelden fehlt das Konto in `.claude.json`. Nachgelesen ist nur, dass es beim Anmelden entsteht.
- Die Befehle zum Installieren stehen fest in `first-start.mjs`, nachgelesen am 01.01.2027. Ändert Anthropic sie, ändert sich die Zeile dort.
- Solange die Vorführung läuft, braucht das Büro mehr Speicher, unter Linux gemessen zusammen 131 MB.
