# ADR 0034: Das Board wird jeden Tag gesichert, und ein alter Stand kommt je Büro zurück

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Was am Board steht, gibt es nirgends sonst (ADR 0026), und Git sichert es nicht mit. `board.db` läuft mit WAL, mehrere Programme schreiben zugleich hinein, und alle Büros liegen in einer Datei. Der Nutzer soll einen alten Stand
zurückholen können, ohne dabei etwas anderes zu verlieren, und das Board auch ohne das Büro lesen können.

## Entscheidung

- **Abbild mit SQLites eigener Sicherung, über den Speicher.** Die Datei zu kopieren ergäbe mit WAL einen halben Stand. `Connection.backup` liest einen ganzen, ohne dass jemand wartet. Es geht erst in den Speicher, wird dort mit
  `integrity_check` geprüft und dann als gewöhnliche Datei geschrieben, unter einem vorläufigen Namen, zurückgelesen, noch einmal geprüft und umbenannt. Im Zielordner öffnet so niemand eine Datenbank: Es entsteht nichts daneben, und
  auch ein Netzlaufwerk reicht. Das Board ist klein, der Umweg kostet nichts. Dafür steht im Abbild „ohne WAL“ (Bytes 18 und 19), denn eine Datenbank im Speicher kennt kein WAL.
- **Der Name der Datei ist das Verzeichnis.** Zeitpunkt und Anlass stehen darin, eine eigene Liste könnte davon abweichen. Gelöscht wird nur, was genau so heißt, und erst, wenn die von heute da ist.
- **Vor einem Umstieg des Aufbaus** sichert `BoardFile` selbst, in derselben Sperre, denn umsteigen kann jedes Programm, das die Datei zuerst öffnet. Immer in den eigenen Ordner: Ein fehlendes Laufwerk soll kein Update aufhalten. Ohne
  diese Sicherung kein Umstieg.
- **Zurück geht es je Büro und Karte für Karte, nicht durch Tauschen der Datei.** Sonst verlören alle anderen Büros ihren Tag, und offene Programme schrieben in eine Datei, die es nicht mehr gibt. Der alte Stand wird in einer Transaktion
  in den jetzigen geschrieben. Was damals fehlte, wird ausgeblendet: So bleibt „nichts wird gelöscht“ wahr, und keine Nummer kommt zweimal vor. Der Verlauf wächst weiter, statt zurückzuspringen.
- **Nur wenn `board.db` beschädigt oder weg ist,** wird die ganze Datei ersetzt. Dann gibt es nichts, was dabei verloren ginge, und die beschädigte bleibt daneben liegen.
- **Der Verlauf wird ergänzt, nie ersetzt.** Sonst enthält das Board ohnehin alles, was in einer Sicherung steht. Nach einem Verlust nicht mehr: Dann kommen die Einträge dazu, die am Board fehlen, in derselben Transaktion. Darum gilt für den
  Verlauf die Zeit der Einträge und nicht die Reihenfolge, in der sie in der Datei landeten.
- **Bestätigt wird, was zu sehen war.** Die Vorschau trägt die Zahl `aenderung` des Boards. Steht sie beim Bestätigen anders, geschieht nichts. Das fängt auch den doppelten Klick ab.
- **Ob `BOARD.md` vom Büro ist, sagt eine Prüfsumme in ihrer ersten Zeile.** Ein Hinweis allein genügte nicht: Wer darunter etwas dazuschreibt, verlöre es. Zeilenenden zählen nicht, weil Git sie unter Windows ändert. Eine Liste im Büro
  wüsste nach einem Wechsel des Branches nicht mehr, was dort liegt.
- **Die Ampel übersieht nur die eigene Kopie.** Sonst stünde sie nach jeder Änderung am Board auf „nicht committet“, und committen darf das Büro nicht.

## Folgen

- Ein neuer Schritt in `STEPS` sichert von selbst. Eine Sicherung im alten Aufbau wird beim Ansehen nur im Speicher umgestellt.
- Kommt am Board etwas Neues dazu (ein Feld, eine Tabelle), gehört es auch in `back_to` und `Aspect` (`board/domain/backups.py`), sonst sagt die Vorschau nichts davon. Entscheidungen und Übergaben gehören ebenso dazu, sobald sie am Board stehen.
- Vor dem Übernehmen aus `AUFGABEN.md` sichert das Büro mit `Safekeeping.save` ([ADR 0073](0073-jedes-buero-am-board.md)).
- Die Kopie im Projekt ist nur zum Lesen. Nichts darin kommt zurück ans Board. Sie steht in der Sprache des Büros ([ADR 0061](0061-sprache-je-buero.md)).
