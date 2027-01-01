# ADR 0080: Nach Zeitplan kommt eine Karte ans Board, nie eine Sitzung

- Status: angenommen
- Datum: 2026-12-31
- Ergänzt: [ADR 0026](0026-board.md) (das Board), [ADR 0034](0034-sicherung.md) (was aus einer Sicherung zurückkommt), [ADR 0070](0070-von-selbst-weitermachen.md) (wer die Karte bekommt)

## Kontext

Manches ist regelmäßig dran, etwa jeden Montag „Abhängigkeiten prüfen“. Bisher musste der Nutzer selbst daran denken. Vorlagen starten Sitzungen, und die dürfen ausdrücklich nicht nach Zeitplan laufen (Spec 8). Eine Karte startet nichts: Sie hängt am Board wie jede andere.

**Was immer gilt:** Dafür startet nie eine Sitzung, und niemand bekommt eine Nachricht. Fällig ist eine höchstens einmal am Tag, und daraus wird höchstens eine Karte, auch bei Neustart, Absturz, zwei Programmen zugleich und Zeitumstellung.

## Entscheidung

- **Der Zeitplan steht in `board.db`,** in einer eigenen Tabelle `recurring`, nicht in den Einstellungen. So stehen die Karte, der erledigte Tag und der Verlauf in einer Transaktion, und die Sicherung nimmt alles mit.
- **Gemerkt wird ein Tag, keine Uhrzeit** (`seen`). Fällig ist sie, wenn der Zeitplan danach schon wieder dran war. Ob das Büro einen Tag oder acht Wochen zu war, macht so keinen Unterschied: Es kommt eine.
- **Sie kommt unter „Als Nächstes“, nicht unter „Ideen“.** Der Nutzer hat sie mit dem Zeitplan schon beschlossen. So hat er es am 31.12.2026 entschieden. Es steht an einer einzigen Stelle (`Wanted.draft`). Ist „Nächste Aufgabe von selbst“ an, bekommt eine freie Sitzung, die schon läuft, die Karte deshalb ohne weiteren Klick. Unter „Ideen“ müsste der Nutzer jede erst mit „Machen“ freigeben.
- **Ist die vorige noch nicht fertig, kommt keine zweite.** Zwei gleiche Karten nebeneinander helfen niemandem.
- **Ob etwas fällig ist, sagt die letzte Lesung des Boards.** `board.db` öffnet der Zeitgeber erst dann. Im Leerlauf kostet er nichts.
- **Eigene Ansicht statt vieler Zeilen in „Einstellungen“.** Hin führen ein Knopf an der Aufgabenwand und eine Zeile in „Einstellungen“.

| Fall | Was geschieht |
| --- | --- |
| Doppelt angelegt | Titel, Rolle und Zeitplan gleich: Die zweite bekommt 409. |
| Zwei Änderungen zugleich | Die zweite beruht auf einer alten Fassung und bekommt 409. |
| Ein altes Fenster zeigt noch eine, die es nicht mehr gibt | Nummern werden nie noch einmal vergeben, der Klick bekommt 404. Zählt das Board nach einem Verlust von vorn, verrät `seit`, dass es eine andere ist: 409. Das gilt fürs Ändern, Anhalten und Entfernen. |
| Zwei Programme sehen sie zugleich fällig | Die Transaktion lässt eines zuerst schreiben, das andere sieht dann, dass sie erledigt ist. |
| Absturz beim Anlegen | Weder Karte noch Tag stehen da. Beim nächsten Mal kommt sie ganz. |
| Uhrzeit am selben Tag nach hinten geschoben | Kam noch nie eine, kommt die erste heute zur neuen Zeit. Sonst kommt heute keine zweite. |
| Uhr umgestellt, Sommerzeit | Der Tag ist schon erledigt, eine zweite kommt nicht. |
| Das Board ist gerade nicht zu beschreiben | Es steht im Protokoll des Programms, die nächste Runde versucht es wieder. |
| Rolle umbenannt | Sie ist weiter für sie, im selben Schritt. |
| Für den Prüfer, etwa nach dem Umbenennen | Er bekommt keine Karten ([ADR 0064](0064-wer-prueft-und-wer-zurueckholt.md)): Eine neue bekommt 409, eine vorhandene verteilt die Leitung. |
| Sicherung zurückgeholt | Es kommen nur solche dazu, die fehlen und die der Nutzer nicht selbst entfernt hat. Erkannt werden sie an ihrer Entstehung. Ist `board.db` weg, kommt die ganze Datei zurück. |
| Board verloren, dieselbe neu angelegt, dann die Sicherung zurückgeholt | Es bleibt eine, die von heute. Sie kennt danach die Karte aus der Sicherung, damit neben einer offenen keine zweite kommt. Zeigt sie auf eine Nummer, unter der jetzt eine fremde Karte hängt, vergisst sie die. |

Verworfen: die Aufgabenplanung von Windows (sie bräuchte ein zweites Programm, und die Karte käme auch ohne Büro nicht schneller zu jemandem), Zeitpläne wie bei `cron` (für einen Nutzer zu schwer zu lesen) und für jede verpasste Woche eine Karte.

## Folgen

- Läuft das Büro nicht, kommt die Karte erst beim nächsten Start.
- `board.db` bekommt einen neuen Schritt im Aufbau. Davor entsteht wie immer eine Sicherung.
- Alle zwei Wochen oder „am ersten Montag im Monat“ gibt es nicht.
