# ADR 0074: Die Rollen stehen am Board, `ABLAUF.md` behält die Arbeitsregeln

- Status: angenommen; die Arbeitsregeln stehen seit [ADR 0078](0078-arbeitsregeln-am-board.md) ebenfalls am Board; dass ein Team an `ABLAUF.md` zu erkennen ist, löst [ADR 0079](0079-regeln-aus-den-dateien.md) ab
- Datum: 2026-12-30
- Löst ab: [ADR 0036](0036-rollen-spaeter-aendern.md)

## Kontext

Die Rollen standen in einer Tabelle in `docs/team/ABLAUF.md`. Was der Nutzer änderte, war ein Wunsch, bis die Leitung ihn eintrug ([ADR 0036](0036-rollen-spaeter-aendern.md)). Eine neue Rolle hieß tagelang „steht noch nicht in der Datei“, ein Umbenennen galt gar nicht.
Seit jedes Büro ein Board hat ([ADR 0073](0073-jedes-buero-am-board.md)), gibt es dafür einen Ort, den Büro und Sitzungen beide lesen.

**Was immer gilt:** Keine Rolle geht verloren, niemand verliert Platz, Karte oder Gespräch, und „Leitung“ behält ihren Namen. Das Büro ändert `ABLAUF.md` nie.

## Entscheidung

- **Verbindlich ist die Tabelle `role` in `board.db`:** Name, Aufgabe, Reihenfolge, frühere Namen, mit Einträgen im Verlauf. Damit sind sie in Sicherung und lesbarer Kopie ([ADR 0034](0034-sicherung.md)).
- **Was nur diesen PC angeht, bleibt in den Einstellungen:** Platz, Tisch, Modell, Aufwand, ausgeblendet. Der Einstieg nennt darum auch ausgeblendete Rollen, denn das Board weiß davon nichts.
- **`einstellungen.json` behält eine Kopie,** die der Rest des Programms liest. Sie dient auch dem Umzug auf einen neuen PC und einer verlorenen Datenbank. Geschrieben wird unter der Sperre der Einstellungen, zuerst ins Board. Alle zwei Sekunden vergleicht das Büro beide, neu gelesen wird nur, wenn sich am Board etwas änderte. Weichen sie ab, gewinnt das Board.
- **Umbenennen ist eine Transaktion:** Rolle, Karten, Wissen, Fragen, Beiträge und Übergaben. Modell, Tisch, Teams und Vorlagen folgen in den Einstellungen. Wer mit dem alten Namen läuft oder ihn einem Werkzeug nennt, meint die Rolle von heute.
- **Übernommen wird einmal,** aus der Tabelle samt offenen Wünschen, ohne die Datei aus der eigenen Liste. Bei einer unlesbaren Datei oder ohne eine einzige brauchbare Rolle wartet das Büro, sonst gälten für immer die vorgeschlagenen. Ändert der Nutzer vorher etwas, wird die Liste, die er sieht, seine eigene.
- **Danach zählt die Tabelle nicht mehr.** Das Büro merkt sich, was es daraus nahm. Steht noch dasselbe da, liegt die Nachricht an die Leitung bereit, sie zu ersetzen. Steht etwas anderes da, bietet es „Übernehmen“ an. Eine Zeile, die fehlt, löscht nie eine Rolle. Solange alte Übergabedateien daliegen, bleibt die Nachricht aus: Nur die Tabelle nennt vielleicht deren Ordner. Sie gehören der Rolle von heute, auch wenn die Tabelle noch den alten Namen nennt.
- **Laufende Sitzungen erfahren es still** ([ADR 0070](0070-von-selbst-weitermachen.md)): neue Rollen und neue Namen alle, eine neue Aufgabe nur, wer sie hat. Der Einstieg nennt das Team mit je 50 Zeichen. Wird es eng, bleiben die Namen, und dann weichen auch sie zuerst.
- **Eine Sicherung benennt nichts zurück.** Aus ihr kommen nur Rollen, die fehlen, und alte Namen darin werden zu denen von heute. Ist die Datenbank beschädigt oder weg, kommen die von heute aus der Kopie in den Einstellungen, noch bevor die Sicherung zur neuen `board.db` wird.
- **Beim Einrichten** entstehen die Dateien innerhalb der Transaktion: Scheitern sie, bleiben die Rollen, wie sie waren.

| Fall | Was geschieht |
| --- | --- |
| Zweimal übernommen | Dieselbe Tabelle ändert nichts und steht einmal im Verlauf. |
| Zwei zugleich | Die Sperre der Einstellungen reiht sie, die zweite sieht die erste. Die zweite gleiche Rolle bekommt 409. |
| Vertauschte Reihenfolge | Ändert der Nutzer etwas, bevor übernommen ist, gehört die Übernahme zu seiner Änderung. |
| Abbruch nach dem Board | Die Kopie in den Einstellungen folgt beim nächsten Blick. |
| Abbruch davor | Nichts hat sich geändert. |
| Datenbank weg, Sicherung da | Von selbst entsteht keine neue, sonst verschwände die Warnung. Bis der Nutzer zurückholt oder neu anfängt, gilt die Kopie. |
| Datenbank weg, keine Sicherung (neuer PC) | Die Rollen kommen aus der Kopie. |
| Abbruch beim Zurückholen | Es gilt noch die alte Datei oder schon die neue mit den Rollen von heute, nie etwas dazwischen. |
| Älteres Officorama, neue Datei | Es rührt `board.db` nicht an und sagt, dass sie neuer ist. |

Verworfen: die Wünsche zu behalten und nur schneller einzutragen (zwei Wahrheiten), die Rollen nur in den Einstellungen (Sitzungen lesen sie nicht, und sie fehlten in der Sicherung) und die Tabelle selbst herauszunehmen (das Büro schreibt nicht in fremde Dateien).

## Folgen

- Eine Rolle löschen geht weiter nicht, nur ausblenden.
- Einstellungen aus einer Datei zu laden ändert die Rollen eines vorhandenen Büros nicht. Auf einem neuen PC kommen sie aus der Kopie.
- Ein leeres Board bleibt leer, auch wenn Rollen darin stehen: Für `Contents.is_blank` zählen sie nicht.
