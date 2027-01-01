# ADR 0073: Jedes Büro arbeitet am Board, aus `AUFGABEN.md` wird nur noch übernommen

- Status: angenommen
- Datum: 2026-12-30
- Löst ab: [ADR 0047](0047-umstellen.md)

## Kontext

Je Büro galt entweder `AUFGABEN.md` oder das Board, und man konnte hin und zurück ([ADR 0047](0047-umstellen.md)). Dafür gab es fast alles zweimal: Aufgabenwand, „Für dich“, Texte an Sitzungen, Regeln, was am Board gerade erlaubt ist.
Zurück ging nur, wer die Datei erst ausgeben und die Leitung sie eintragen ließ. Der Nutzer hat am 30.12.2026 entschieden: Jedes Büro nutzt das Board.

**Was immer gilt:** Kein Text geht verloren, und keine Datei im Projekt ändert das Büro.

## Entscheidung

- **Jedes Büro hat ein Board.** Hängt nichts daran, ist es leer. Unbekannt ist es nur, solange `board.db` seit dem Start nie zu lesen war. Aufgaben und Fragen aus `AUFGABEN.md` zeigt, verteilt und zählt das Büro nicht mehr.
- **Übernehmen statt umstellen.** „Aufs Board holen …“ bringt, was in `AUFGABEN.md` steht, dazu die Zettel aus `BRETT.md` und was entschieden ist ins Wissen ([ADR 0052](0052-wissen.md)). Bis dahin ist die Wand leer und sagt, warum.
  Das Angebot öffnet sich je Büro einmal von selbst und bleibt danach über der Wand.
- **Leer ist ein Board, an dem keine Karte und keine Frage zu sehen ist** (`Contents.is_blank`). Übergaben, Wissen und Ausgeblendetes zählen nicht. Solange es leer ist, hören Sitzungen, dass der Nutzer die Aufgaben aus `AUFGABEN.md` holt und sie sie nicht selbst anlegen.
- **Einen Rückweg gibt es nicht.** Knopf, Ausgabe als Datei und Schnittstelle sind weg. Lesen lässt sich das Board außerhalb mit der Kopie ([ADR 0034](0034-sicherung.md)).
- **Büros, die in einer älteren Version zur Datei zurückgekehrt waren,** stellt das Update nicht um und schreibt für sie nichts. Ihre alten Karten und Fragen bleiben ausgeblendet (`laid_aside`), bis der Nutzer übernimmt. Dann findet jede Zeile ihre Karte wieder, mit Kommentaren und Verlauf.
  Was nicht mehr in der Datei steht, bleibt ausgeblendet. Was seit dem Update neu ans Board kam, ist eine Karte wie jede andere und bleibt daneben. Wissen, Beiträge, Übergaben und Änderungen am Ablauf sind die ganze Zeit zu sehen.
- **Eine Sicherung von vor dem Übernehmen** lässt sich weiter zurückholen. Danach ist am Board zu sehen, was damals zu sehen war, meist also nichts, und die Datei lässt sich neu übernehmen. Die Vorschau sagt es.
- **Nach dem Übernehmen** liest das Büro die Datei nur noch, um zu sehen, ob sie daliegt wie zuvor (`datei_noch_alt`). Dann führt der Knopf zur Nachricht an die Leitung. Neue Zeilen meldet es nicht: Die Datei gilt nicht mehr, und das hören Sitzungen beim Start. Bis TB-132 gab es dafür eine Warnung.

Aus ADR 0047 gilt weiter:

- Alles wird eingelesen, und zufällige Dateien prüfen, dass jedes Wort danach noch irgendwo steht. Zweifel stehen als Satz an der Karte.
- Vorschau und Übernehmen rechnen mit derselben Funktion. Es gilt nur, was der Nutzer sah: Prüfsumme der Datei und Stand des Boards kommen mit zurück. Ein Wunsch hängt an Nummer und Titel, nicht an der Stelle.
- Nummern bleiben, wenn sie frei sind, sonst steht die alte dahinter. Eine Nummer, von der ein Text in der Datei noch spricht, bekommt keine andere Karte.
- „In Arbeit“ braucht jemanden, der da ist.
- Ins Projekt schreibt die Leitung, auf eine Nachricht hin, die der Nutzer abschickt. Weggelassen werden nur der eigene Verweis, Wort für Wort, und die Zeile, die fertige Aufgaben zählt.

Verworfen:

- **Die alten Karten nach dem Update einfach zeigen.** Sie sind so alt wie der Tag des Zurückgehens. Wo „Nächste Aufgabe von selbst“ an ist, gingen längst erledigte Aufgaben hinaus.
- **Still übernehmen.** Was eine Zeile meint, ist manchmal geraten, und die Leitung muss danach das Projekt anpassen. Beides soll der Nutzer sehen, bevor es gilt.
- **Die Datei zum Lesen zeigen, bis übernommen ist.** Dann gäbe es wieder zwei Ansichten, und Sitzungen legten Karten neben Aufgaben an, die der Nutzer für die geltenden hält.

## Wenn etwas dazwischenkommt

| | Was geschieht |
| --- | --- |
| Zweimal gedrückt | Das zweite Mal wird abgelehnt: Es ist schon übernommen. Eine zweite Sicherung entsteht nicht, und kein Zettel steht doppelt im Wissen. |
| Vertauschte Reihenfolge | Eine alte Vorschau wird abgelehnt. Die Nachricht an die Leitung gibt es erst nach dem Übernehmen. |
| Zwei zugleich | Eines gewinnt ganz, das andere sieht dessen Stand und wird abgelehnt. |
| Abbruch in der Mitte | `AUFGABEN.md` ist eine Transaktion: Alles hängt am Board oder nichts. Das Wissen kommt danach und für sich. Fehlt davon etwas, sagt es die Ansicht, und das Brett bietet es weiter an. |

## Folgen

- Ein Büro mit `AUFGABEN.md` zeigt nach dem Update eine leere Wand, bis der Nutzer übernimmt. Fragen aus der Datei stehen so lange nicht in „Für dich“; der Knopf nennt, wie viel noch in der Datei steht.
- Meldungen mit `aufgefallen`, Wissen und Übergaben an Karten nimmt jetzt jedes Board an. Im Meeting fehlt niemandes Satz mehr.
- Der Weg, Fragen aus der Datei gesammelt zu beantworten ([ADR 0032](0032-antworten-an-die-leitung.md)), ist mit TB-132 entfernt, ebenso das Vergleichen der beiden Dateien alle 2 Sekunden.
- Rückblick und Prüfung bleiben Dateien.
- `officorama pruefen` zählt keine fertigen Aufgaben mehr: Aus Git kämen nach dem Übernehmen keine neuen, und eine 0 sähe aus, als wäre nichts fertig geworden. Je Karte zählt das Board ([ADR 0053](0053-zahlen-und-aenderungen.md)).
