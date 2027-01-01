# ADR 0071: Antworten auf Board-Fragen gehen zu denen, die sie brauchen

- Status: angenommen
- Datum: 2026-12-30

## Kontext

Die Antwort des Nutzers ging als Nachricht an die Sitzung, die gefragt hatte. Fragte die Leitung für die Grafik, las sie die Antwort und schrieb sie weiter: ein Umweg, der Tokens kostet und an dem der Wortlaut verloren geht. Lief niemand, fand sie die nächste Sitzung nur, wenn sie am Board nachsah, und der Nutzer sah nie, ob seine Antwort angekommen war.

**Was immer gilt:** Jede Antwort kommt genau einmal an, auch nach einem Neustart, und was das Büro nicht zustellen kann, sagt es.

## Entscheidung

- **Wer sie bekommt,** folgt aus Frage und Karte, und zwar erst beim Zustellen: die Rolle aus `fuer`, sonst wer die Karte hat, sonst für wen sie ist, sonst wer sie zuletzt hatte, sonst wer gefragt hat. Es zählt zuerst genau diese Sitzung, dann jede mit derselben Rolle. Wer abgelöst ist, bekommt nichts mehr. Der Nutzer selbst zählt dabei nie: Hat er die Karte genommen, gilt die nächste Stufe, zuletzt wer gefragt hat.
- **Wo sie ist, steht an der Frage selbst** (`Question.delivery`), nicht im Speicher des Büros: `wartet`, `unterwegs`, `zugestellt`, `nicht_zustellbar` oder `nur_am_board`. Jeder Schritt ist eine Transaktion. Antworten von vor dieser Änderung haben nichts davon und werden nie verschickt.
- **Erst steht am Board, wer sie bekommt, dann geht die Nachricht hinaus.** Umgekehrt käme sie nach einem Absturz dazwischen doppelt.
- **Das Büro sieht alle paar Sekunden nach,** ob jemand gekommen, gegangen oder wieder zu erreichen ist, wie bei den Aufgaben ([ADR 0050](0050-aufgaben-zustellen.md)). Wer geht, ohne sie zu lesen, hat sie nie bekommen: Sie wartet wieder. Wer startet, liest in seiner ersten Nachricht, was auf ihn wartet. Misslingt der Start, wartet es weiter.
- **Wer für andere fragte, bekommt einen Hinweis,** der ihn nicht weckt: was geantwortet wurde, wer es hat, und dass er nichts weitergeben muss.
- **Kann das Büro der Sitzung nicht schreiben,** steht es an der Frage und unter „Für dich“, mit dem Text zum Einfügen. Liest sie selbst `aufgaben`, findet sie die Antwort dort ganz, und damit ist sie angekommen.
- **Der Text** sagt, dass der Nutzer selbst am Board geantwortet hat, dann Frage, Antwort und Grund. Mehr liest das Büro nicht hinein.

Verworfen: der Leitung sagen, sie solle weitergeben. Das kostet zwei Züge, und niemand merkt, wenn es unterbleibt. Verworfen auch eine eigene Tabelle für Zustellungen: Zu einer Frage gehört genau eine Antwort, und so gehen beide immer zusammen in Sicherung und Umstellen.

## Wenn etwas dazwischenkommt

| | Was geschieht |
| --- | --- |
| Zweimal dieselbe Antwort | Beim zweiten Mal ändert sich nichts, und nichts geht hinaus. Eine geänderte ist etwas Neues und geht denselben Weg. |
| Vertauschte Reihenfolge | Wechselt die Karte vor der Antwort, bekommt sie, wer sie dann hat. Ein Schritt, der zu einer älteren Antwort gehört, ändert nichts mehr. |
| Zwei zugleich | Klick, Runde, Start und `aufgaben` vergeben sie in derselben Transaktion: Einer bekommt sie. |
| Abbruch in der Mitte | Ist sie vergeben, sucht das Büro sie nach dem Neustart im Briefkasten. Liegt sie da, ist sie zugestellt, sonst geht sie nach zehn Sekunden noch einmal hinaus. |
| Ein Start dauert länger als zwei Minuten, etwa weil Claude Code erst nach dem Ordner fragt | Das Büro nimmt sie aus dem Briefkasten dieses Starts, erst dann wartet sie wieder. Wer zuerst da ist, bekommt sie. Lässt sie sich dort nicht wegnehmen, bleibt sie vergeben. |
| Der Briefkasten ist weg, während das Büro zu war | Ob sie gelesen wurde, weiß niemand mehr. Sie gilt als gelesen; wer nachfolgt, findet sie eine Woche lang im Einstieg. |
| Eine Sicherung kommt zurück | Antworten daraus gehen nicht noch einmal hinaus. |

## Folgen

- `fragen` hat ein Feld mehr, `fuer`. Das sind rund 30 Tokens je Sitzung; die Grenzen aus [ADR 0033](0033-board-fuer-sitzungen.md) halten.
- Ist die Karte bei jemandem ohne Rolle und geht er, wartet die Antwort auf genau ihn. Der Nutzer sieht das an der Frage.
- Fragen aus `AUFGABEN.md` zeigt das Büro nicht mehr ([ADR 0073](0073-jedes-buero-am-board.md)). Den alten Weg, sie gesammelt an die Leitung zu schicken, gibt es seit TB-132 nicht mehr.
