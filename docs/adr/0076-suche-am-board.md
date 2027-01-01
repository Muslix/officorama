# ADR 0076: Die Suche am Board fragt für den Rest der Karte den Server, ohne Index

- Status: angenommen
- Datum: 2026-12-31

## Kontext

Das Suchfeld am Board kannte nur, was die Seite ohnehin hat: Nummer, Titel und „Fertig, wenn …“. Beschreibung, Dateien, Kommentare und Übergaben holt sie erst mit der offenen Karte ([ADR 0038](0038-board-ansicht.md)). Wer sich an einen Satz
aus einem Kommentar erinnerte, fand die Karte nicht.

## Entscheidung

- **Die Seite filtert sofort, der Server ergänzt.** Was sie selbst findet, steht beim ersten Buchstaben da. Nach 250 ms ohne Taste fragt sie je Büro `board/suche`, und die Treffer kommen dazu. Fragen durchsucht sie allein, denn deren Texte hat sie alle.
- **Es gilt nur, was zu den Wörtern im Feld gehört.** Fragen an den Server sind gezählt: Eine Antwort zu anderen Wörtern oder zu einem älteren Board verfällt. Ändert sich das Board, fragt sie neu und lässt bis dahin stehen, was da ist.
- **Antwortet der Server nicht, bleibt der Filter der Seite,** und das Board sagt, dass es nur dort gesucht hat. Ein leeres Ergebnis ohne diesen Satz hieße, es gäbe nichts.
- **Der Server nennt die Stelle.** Er sucht so wenige Felder aus, dass jedes Wort zu sehen ist, das nicht in Nummer oder Titel steht, und schneidet je eine Zeile heraus. Was in dieser Zeile keinen Platz hat, bekommt eine eigene, auch aus demselben Feld. Von den Kommentaren zählt der neueste, von den Übergaben nur die geltende.
- **Wörter sind Teile von Text,** groß oder klein, ohne Bedeutung für `%` und `_`. Anders als im Wissen ([ADR 0052](0052-wissen.md)) sind „ü“ und „ue“ zweierlei: So filtert die Seite, und beide müssen dasselbe finden.
- **Eine gesuchte Nummer steht oben, liegt aber woanders.** Solange lässt sich ihre Spalte nicht ordnen: Was der Nutzer daneben sieht, sind nicht ihre Nachbarn.
- **Kein Suchindex.** Der Server liest das Board und vergleicht. Mit 1.000 Karten, je 2.000 Zeichen Beschreibung und sechs Kommentaren, braucht er rund 60 ms (`tests/unit/test_board_search_speed.py` nennt den Wert), über HTTP 80 bis 90 ms. Passt jede der 1.000 Karten, sind es rund 100 ms, und 140 ms, wenn dazu auf jeder zwei Wörter so weit auseinanderstehen, dass sie zwei Stellen braucht. Die Volltextsuche von SQLite
  fände Teile von Commits und Dateinamen nicht und müsste bei jeder Änderung mitgeschrieben werden.

## Folgen

- „Alle Büros“ braucht auch hier eine Anfrage je Büro.
- Wird ein Board viel größer, wächst die Dauer mit. Dann zuerst messen, was sie braucht: das Lesen oder das Vergleichen.
- Die offene Karte sucht den Ausschnitt in dem, was sie zeigt, nach Buchstaben und Ziffern. Zeichnet sie dort etwas anderes, etwa die Ziffern einer Liste, führt der Klick zum ersten Absatz mit den meisten Wörtern, und steht dort keines, zum Abschnitt.
