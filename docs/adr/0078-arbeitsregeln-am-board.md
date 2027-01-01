# ADR 0078: Die Arbeitsregeln stehen am Board, und jede Sitzung bekommt ihre ganz

- Status: angenommen
- Datum: 2026-12-31
- Löst ab: [ADR 0074](0074-rollen-am-board.md) darin, dass `ABLAUF.md` die Arbeitsregeln behält
- Ergänzt: [ADR 0040](0040-einstieg.md) (der Einstieg wird länger), [ADR 0033](0033-board-fuer-sitzungen.md) (zwei Werkzeuge), [ADR 0053](0053-zahlen-und-aenderungen.md) und [ADR 0077](0077-meeting-mit-moderator.md) (Messung und Urteil bleiben)

## Kontext

Wie ein Team arbeitet, stand in `docs/team/ABLAUF.md`, 10 KB. Jede Sitzung musste die Datei lesen, wer schon lief, erfuhr keine Änderung, und die Zahl „zugleich“ stand dort noch einmal, anders als im Büro eingestellt. Regeln aus einem Meeting standen dagegen am Board. Sie teilten sich im Einstieg 2.700 Zeichen mit allem anderen und fielen als Erste heraus.

**Was immer gilt:** Regeln ändert nur der Nutzer. Keine geht bei Neustart, Update oder Zurückholen verloren, keine gilt doppelt, und keine wird still gekürzt.

## Entscheidung

- **Eine eigene Tabelle `guideline`,** eine Liste zum Lesen. Eine Regel aus einem Meeting bleibt eine Änderung mit Messung und Urteil. Gelesen, geordnet und gezeigt werden beide zusammen (`in_force`). Beide in eine Tabelle zu legen hieße, jeder Regel des Nutzers Fälle und ein Urteil anzuhängen.
- **Vom Nutzer gilt sie sofort, von der Leitung nach seinem Ja.** Andere Rollen melden weiter mit `aufgefallen`. Derselbe Text gilt nie zweimal, auch nicht einmal eigen und einmal aus einem Meeting.
- **Im Einstieg haben Regeln eigenen Platz,** 6.500 Zeichen nach den 2.700 für alles andere. Mehr als 10.000 reicht Claude Code nicht weiter. Es endet vor der ersten, die nicht mehr ganz hineinpasst. Eine Zeile sagt, wie viele fehlen und dass `regeln` sie nennt, und der Rest kommt von selbst als Hinweis.
- **Am Board steht, was jede Sitzung weiß** (Tabelle `heard`): je Regel die Ausgabe des Textes. Was sie noch hören muss, ist der Unterschied dazu. So braucht das Büro keine Warteschlange, ein ungelesener Hinweis überlebt den Neustart, und drei schnelle Änderungen werden einer. Las ihn die Sitzung, während das Büro zu war, kommt er noch einmal: Ob ihr Gespräch danach neu begann, weiß dann niemand, und lieber zweimal als gar nicht. Beginnt ihr Gespräch neu, zählt nur, was in diesem Einstieg stand.
- **Was das Büro einstellt, ist keine Regel.** Die Zahl „zugleich“ schreibt das Büro ans Board (Tabelle `pace`), weil der Einstieg auch ohne laufendes Büro stimmen muss. Nur die Leitung liest sie und erfährt jede Änderung.
- **Eine Sicherung ändert keine Regel von heute.** Aus ihr kommen nur die, die fehlen, erkannt an ihrer Entstehung und nicht an der Nummer, denn nach einem Verlust zählt das Board von vorn. War die Datenbank weg, hört jeder alle noch einmal: Was die Sitzungen inzwischen lasen, weiß niemand mehr. Gilt der Text einer Regel aus einem Meeting heute schon, kommt sie beendet zurück, mit Messung und Verlauf. Wartet ihr Text heute nur als Vorschlag, kommt eine geltende trotzdem geltend zurück, denn der Nutzer wollte sie schon. Den Vorschlag kann er dann nur noch ablehnen.
- **Auf einen neuen PC ziehen sie mit der Sicherung um,** wie alles am Board. Eine Kopie in den Einstellungen, wie bei den Rollen, gibt es nicht: Rollen braucht das Büro auch ohne `board.db`, Regeln nicht.

| Fall | Was geschieht |
| --- | --- |
| Zweimal angelegt oder entschieden | Die zweite gleiche Regel und die zweite Entscheidung bekommen 409. Ob der Text schon gilt, prüft jedes Ja, auch eines ohne Änderung. |
| Zwei Änderungen zugleich | Jede nennt die Fassung, die beim Öffnen des Formulars dastand. Die zweite beruht auf einer alten und bekommt 409. Keine geht still verloren. |
| Geändert, bevor der Hinweis gelesen ist | Er wird durch den neuen ersetzt. Liest sie den alten im selben Augenblick, kommt der neue danach. |
| Abgeschafft, bevor sie davon hörte | Der Hinweis verschwindet, und sie erfährt nie von ihr. |
| Neustart mittendrin | Das Büro erkennt seinen ungelesenen Hinweis wieder. Stimmt er noch, bleibt er, sonst ersetzt es ihn. |
| Rolle umbenannt | Die Regel gilt für sie weiter, im selben Schritt, und niemand hört davon. Nennt ein offenes Formular noch den alten Namen, meint er die Rolle von heute. |
| Der Nutzer zieht den Hinweis zurück | Er kommt nicht wieder, bis sich der Text ändert. Im Einstieg steht die Regel trotzdem. |
| Abbruch beim Umbau der Datei | SQLite nimmt alles zurück, davor entsteht eine Sicherung ([ADR 0034](0034-sicherung.md)). |

| Was eine Sitzung liest | Zeichen | Tokens, geschätzt nach [ADR 0040](0040-einstieg.md) |
| --- | --- | --- |
| Einstieg ohne Regeln, höchstens | 2.700 | 1.410 |
| zehn übliche Regeln | 1.230 | 640 |
| alle Regeln, höchstens | 6.500 | 3.390 |
| `ABLAUF.md` mit 10 KB | 10.240 | 5.350 |

Verworfen: die Regeln in den Auftrag beim Starten zu schreiben (nach `/clear` wären sie weg), sie nur auf Nachfrage zu nennen (dann liest sie nicht jeder) und einen Hinweis je Änderung (beim Aufräumen kämen zehn).

## Folgen

- Eine Regel hat höchstens 1.000 Zeichen, 60 gelten zugleich, alle zusammen 30.000. Passen nicht alle in den Einstieg einer Rolle, steht das an ihrer Tafel.
- **Im Büro haben sie eine eigene Tafel** (Nachtrag vom 01.01.2027, TB-189). Zuerst standen sie in der Ansicht „Team“ unter den Rollen, dort fand sie der Nutzer nicht. Die Tafel ordnet nur die Anzeige danach, für wen eine Regel gilt. Gespeichert bleibt eine Liste, und in ihrer Reihenfolge liest sie jede Sitzung: ↑ und ↓ tauschen zwei Regeln derselben Gruppe, alle anderen behalten ihren Platz. Dafür lässt sich eine Regel für alle nicht mehr vor eine für eine Rolle schieben.
- Die Beschreibungen der Werkzeuge der Leitung sind nach Zeichen hochgerechnet 2.320 Tokens lang, ihr Ziel steigt auf 2.350. Bei den anderen bleibt es bei 2.000.
- Was in `ABLAUF.md` steht, holt der Nutzer mit einem Knopf ans Board ([ADR 0079](0079-regeln-aus-den-dateien.md)). Bis dahin gelten Datei und Board nebeneinander. Neue Teams haben sie nicht ([ADR 0086](0086-team-ohne-dateien.md)).
