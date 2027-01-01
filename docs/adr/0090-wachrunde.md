# ADR 0090: Das Büro führt: die Wachrunde

- Status: angenommen
- Datum: 2027-01-01

## Kontext

Warnungen zu „hängt“, „im Kreis“ und „abgerissen“ gibt es seit [ADR 0023](0023-warnungen.md), anstupsen musste der Nutzer selbst. An einem Tag saßen fünf Sitzungen dreimal binnen einer Viertelstunde untätig da: Die Leitung wartete auf eine Antwort, die schon an der Karte stand. An einem anderen lag Fertiges unter „Als Nächstes“, und zwei Freigaben kamen nie an.

**Was immer gilt:** Je Vorfall geht höchstens eine Nachricht von selbst hinaus, auch nach einem Neustart, und nie eine an jemanden, der auf den Nutzer wartet oder angehalten ist. Am Board ändert das Büro dabei nichts von selbst.

## Entscheidung

- **Die Runde rechnet alles aus dem Stand aus** (`domain/patrol.py`, `domain/findings.py`), ohne KI und ohne eigene Messung. Gemerkt ist in `wachrunde.json` nur, was sich nicht ausrechnen lässt: wer wegen welches Vorfalls schon eine Nachricht bekam, was der Nutzer in Ordnung findet und wonach er eben fragen ließ.
- **Erst steht es in der Datei, dann geht die Nachricht hinaus.** Endet das Programm dazwischen, geht lieber keine hinaus als zwei, und der Vorfall steht gleich unter „Für dich“. Lässt sich die Datei nicht schreiben, schreibt das Büro niemandem.
- **Der Nutzer erfährt es nie später als ohne den Schalter, außer das Büro kümmert sich gerade.** Kann es nicht anstupsen (fremdes Terminal, Limit, Feierabend, eine Quelle antwortet nicht), steht die Warnung sofort da.
- **Ein Vorfall ist, was seine Ursache nennt.** Bei Warnungen ist das ihre Kennung. Reißt jemand in den zehn Minuten nach dem Anstupsen noch einmal ab, ist es derselbe.
- **Ein Stillstand dauert, bis jemand gearbeitet hat:** jemand anderes, der Geweckte zwei Minuten am Stück, oder andere Karten sind in Arbeit. Eine kurze Antwort („Ich warte auf die Grafik“) ist keine Arbeit. Sonst weckte ihn das Büro nach jeder Antwort wieder, und jede Runde kostet Tokens.
- **Eine Karte mit offener Frage an den Nutzer ist kein Stillstand.** Nennt eine Frage keine Karte, zählt sie für die Karte dessen, der fragt: lieber einmal zu wenig wecken.
- **Ein Limit** gilt als erreicht, wenn es voll ist oder der Zug daran abriss und sein Zeitraum noch läuft. Weiß das Büro das Ende nicht, wartet es einen ganzen Zeitraum.
- **Funde gibt es auch ohne den Schalter,** denn sie schreiben niemandem. Je Art ist es eine Zeile, und je Karte zählt nur der erste Fund: Ist sie schon im Hauptbranch, muss niemand mehr daran weitermachen.
- **„Schon im Hauptbranch“ braucht einen eigenen Commit.** Ein frischer Branch steht auch dort, und wer gleich auf dem Hauptbranch baut, hat keinen. Kam die Karte danach zurück, zählt das Alte nicht mehr.
- **Abschließen geht auch aus „Als Nächstes“** (`Board.finish`), in einem Schritt und nur für den Nutzer. Den Umweg über „In Arbeit“ und „Prüfen“ müsste er sonst selbst klicken.
- **Morgens wartet die Runde zehn Minuten,** bevor sie Karten und Antworten von gestern nennt: Das Team kommt gerade.
- **Auf Ausgeblendetes wartet eine Karte nur, wenn sie eine bestimmte Antwort braucht** ([ADR 0087](0087-nur-diese-antwort.md)). Alles andere gibt schon das Board frei, nur das ist ein Fund.

Verworfen: die Nachrichten am Board führen. Ein Anstupser gehört zu keiner Karte und stünde im Verlauf im Weg. Verworfen auch, Unstimmiges von selbst zu richten: Ob eine Karte fertig ist, entscheidet der Nutzer.

## Wenn etwas dazwischenkommt

| | Was geschieht |
| --- | --- |
| Zweimal derselbe Vorfall | Es bleibt bei der einen Nachricht. Ein zweiter Klick auf einen Knopf schreibt nicht noch einmal und ändert nichts. |
| Vertauschte Reihenfolge | Erledigt sich ein Vorfall, bevor die Runde dran ist, geht nichts hinaus. Ist ein Fund beim Klick schon weg, sagt das der Knopf. |
| Zwei zugleich | Nur ein Thread stupst an. Beim Fund entscheidet das Board je Karte in einer Transaktion: Was sich eben geändert hat, bleibt, wie es ist. |
| Abbruch in der Mitte | Vor der Nachricht: Es geht keine mehr hinaus, der Nutzer erfährt es sofort. Bei einem Fund mit zehn Karten: Was schon gerichtet ist, bleibt, der Rest steht weiter da. |
| Der Nutzer zieht die Nachricht zurück | Eine zweite gibt es nicht, der Vorfall steht unter „Für dich“. |
| `wachrunde.json` ist beschädigt | Sie kommt beiseite. Schlimmstenfalls bekommt jemand zu einem Vorfall eine zweite Nachricht. |

## Folgen

- Mit dem Schalter kostet jeder Vorfall einen Zug. Zwei bei derselben Person liegen mindestens zehn Minuten auseinander.
- Eine neue Art von Fund ist eine Funktion in `domain/findings.py`, ein Satz in beiden Katalogen und ein Zweig in `application/mending.py`.
- Wer länger still arbeitet, ohne dass es im Protokoll steht, gilt weiter als hängend, wie bisher. Jetzt bekommt er dann eine Nachricht.
