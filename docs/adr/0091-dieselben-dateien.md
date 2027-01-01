# ADR 0091: Karten an denselben Dateien gehen nacheinander hinaus

- Status: angenommen
- Datum: 2027-01-01
- Ergänzt: [ADR 0050](0050-aufgaben-zustellen.md) (wer wann eine Karte bekommt), [ADR 0030](0030-ueberschneidungen.md) (woher das Büro weiß, wer was ändert), [ADR 0083](0083-eigener-ordner-je-karte.md) (für eine Karte jemanden starten)

## Kontext

Das Büro stellte die oberste passende Karte zu, auch wenn jemand gerade dieselben Dateien änderte. Dass zwei sich in die Quere kamen, zeigte sich erst danach, als Warnung oder als Konflikt beim Zusammenführen. An vielen Karten steht gar nicht, welche Dateien sie ändern.

## Entscheidung

- **Zwei Quellen, keine allein reicht.** Es zählt, was an den Karten steht, und was Git an Branches und Worktrees sieht. Die Karte weiß es, bevor die erste Zeile geschrieben ist, Git auch dann, wenn niemand etwas dazugeschrieben hat.
- **Im Weg ist,** was in Arbeit, beim Prüfen oder gerade zugestellt ist, und jeder Branch, der noch nicht im Hauptbranch ist, auch ohne Karte. Uncommittetes zählt wie in ADR 0030 nur, solange dort jemand arbeitet. Gehört ein Branch zu einer Karte, nennt das Büro die Karte.
- **Nicht im Weg ist** der eigene Branch dessen, der die Karte bekäme, was in `gemeinsame_dateien` steht, und alles für jemanden, der nur prüft.
- **Im selben Ordner zählt das Uncommittete,** sobald dort außer ihm noch jemand sitzt, dessen Karte in Arbeit, beim Prüfen oder zugestellt ist. Im Hauptordner arbeiten oft mehrere, und Git sieht nicht, wem eine offene Datei gehört: Im Zweifel wartet die Karte, und an ihr steht der Ordner oder der Branch statt einer Karte. Hat dort sonst niemand eine Karte, gilt es als das Eigene.
- **Eine Angabe ist eine Datei, ein Ordner, ein Muster oder nur ein Name.** Zwei Angaben treffen sich, wenn es eine Datei geben kann, die beide meinen. Im Zweifel wartet die Karte.
- **Unbekannt hält niemanden auf und heißt nie „passt“.** An einer Karte ohne Angabe steht überall „Dateien unbekannt“. Liegt schon ein Branch von ihr da, zählt, was Git dort sieht.
- **Kein Kreis.** Liegen zwei Karten mit eigenem Branch wieder unter „Als Nächstes“, hielte jede die andere auf. Darum hält dann nur die auf, die zuerst dran ist, und nie eine, die selbst auf diese wartet. Das gilt nur, wenn die andere wirklich auch auf diese warten würde, selbst oder über weitere. Sonst hält der fremde Branch immer auf, auch wenn seine Karte vom Prüfen zurückkam und jetzt hinter ihr liegt.
- **Die Wartezeit steht im Verlauf der Karte,** als `dateien_belegt` und `dateien_frei`. Gezählt wird nur, wenn sie sonst hinausginge: nicht bei ausgeschaltetem Schalter, im Feierabend und am Wochenlimit. Ein Neustart ändert daran nichts.
- **Nach vier Stunden entscheidet die Leitung.** Die Karte geht an sie, mit den Dateien. Was sie danach neu verteilt, geht trotz der Dateien hinaus, mit einem Hinweis in der Nachricht. Soll es weiter warten, trägt sie ein, worauf. Das gilt, bis jemand die Karte nimmt.
- **Zuletzt prüft es das Board,** in derselben Transaktion, die „zugestellt“ einträgt. Nimmt jemand dazwischen die andere Karte, geht diese nicht mehr hinaus.
- **Von Hand geht es immer.** „Nächste Karte geben“ nimmt zuerst eine, die niemandem in die Quere kommt. Gibt es keine, steht der Hinweis am Knopf und in der Nachricht. Wer selbst `nehmen` aufruft, liest denselben in der Antwort, und wer für eine Karte gestartet wird, in seinem Auftrag.
- **`nehmen` rechnet wie das Zustellen.** Die Regel steht darum in `board/domain/same_files.py`, und was am Board steht, liest das Werkzeug selbst. Git fragt es nicht: Es ist ein Prozess für einen Aufruf ([ADR 0033](0033-board-fuer-sitzungen.md)) und müsste jeden Branch ansehen. Das offene Büro schreibt ihm Git-Stand und `gemeinsame_dateien` je Büro in `board\<Büro>.dateien.json` neben die Zugänge, sobald sich etwas ändert, und sonst alle fünf Minuten.

## Folgen

- Lässt jemand im gemeinsamen Ordner selbst etwas offen liegen, wartet seine nächste Karte an dieser Datei, solange dort noch ein anderer eine Karte hat. Ein Commit löst das.
- Ist das Büro länger als zehn Minuten zu, nennt `nehmen` nur noch, was am Board steht: Ob es einen Branch von damals noch gibt, weiß dann niemand.
- Ein vergessener Branch hält Karten an seinen Dateien bis zu vier Stunden auf. An der Karte steht, welcher es ist.
- Nach dem Start stellt das Büro erst zu, wenn Git einmal geantwortet hat.
- `Repository.touched` nennt die geänderten Dateien auch, wo sich nichts überschneidet. Das fragte Git schon vorher für die Überschneidungen, neu ist nur der Blick in einen laufenden Merge.
- Zwei, die dieselbe Datei an verschiedenen Stellen ändern, hätten sich vielleicht nicht gestört. Vorher weiß das niemand.
