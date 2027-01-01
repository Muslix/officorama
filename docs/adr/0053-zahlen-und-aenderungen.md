# ADR 0053: Zahlen je Karte und Änderungen am Ablauf stehen am Board

- Status: angenommen; was beim Übernehmen als dieselbe Änderung gilt, steht genauer in [ADR 0086](0086-team-ohne-dateien.md)
- Datum: 2026-12-29

## Kontext

Ob eine Änderung am Ablauf geholfen hat, zählte bisher jemand von Hand und schrieb es in `PRUEFUNG.md`. Der Verlauf des Boards weiß das meiste davon selbst. Was er nicht weiß (angehaltene Zeit, Nachrichten, Verbrauch), steht im Verlauf des Büros
([ADR 0011](0011-verlauf-und-zahlen.md)) und im Kassenbuch ([ADR 0019](0019-kassenbuch.md)), und beide vergessen nach 30 Tagen.

## Entscheidung

- **Zeiten und Runden rechnet das Board bei jedem Blick neu** aus seinem Verlauf. Gespeichert ist davon nichts, also kann nichts auseinanderlaufen.
- **Was nur das laufende Büro misst, schreibt es je fertiger Karte einmal in `board.db`** (Tabelle `figures`), eine Minute nach dem Fertigwerden und sobald das Kassenbuch alle Protokolle gelesen hat. Dabei steht, für welches Fertigwerden es gilt: Wird die Karte noch einmal geöffnet, gilt es nicht mehr. Das Schreiben ist keine Änderung am Board, sonst läse die Seite
  bei jeder Messung alles neu.
- **Eine Zahl, die für immer stehen bleibt, ist nie zu klein.** Das Messen einer Karte wartet, bis das Büro nach dem Start einmal nachgesehen hat, wer da ist: Der gespeicherte Stand allein kennt eine Sitzung nach `/clear` vielleicht noch nicht. Es wartet auch, solange von jemandem, der an ihr saß, ein Protokoll fehlt (gesperrt, oder es zieht um) oder eines, von dem niemand weiß, wem es gehört. Protokolle anderer halten sie nicht auf, und sie hält keine andere Karte auf. Reicht das Kassenbuch nicht mehr bis zu ihrem Anfang zurück, wartet sie nicht länger, und der Verbrauch ist „nicht messbar“.
- **„Nicht messbar“ ist er auch, wenn etwas fehlen kann:** In der Zeit an der Karte antwortete in diesem Büro eine Sitzung, die niemandem gehört, etwa nach einem `/clear`, während das Büro zu war. Buchungen derselben Person liegen inzwischen bei einem anderen Büro, weil ihr Unterordner eines wurde. Im Protokoll fehlten Tokens. Oder das Büro hat jemanden vergessen, der an ihr saß. Lieber keine Zahl, auch wenn die fremde Sitzung mit der Karte nichts zu tun hatte. Für Meetings gilt dieselbe Regel ([ADR 0077](0077-meeting-mit-moderator.md)).
- **Grenze:** Trifft beides zusammen, eine Sitzung ohne Person und ein eigenes Büro für ihren Unterordner, bemerkt es das nicht.
- **Im Zweifel fehlt eine Zahl.** Ohne angehaltene Zeit gibt es keine Dauer, denn sie wäre zu lang. Nachrichten fehlen, wenn eine Sitzung arbeitete, während das Büro zu war.
- **Ein Fall ist eine Karte oder etwas, das jemand zählt.** Jedes Urteil entsteht bei jedem Blick aus den Fällen. Gespeichert sind nur die Änderung, die selbst gezählten Fälle und was mit welchem Grund nicht zählt.
- **Durchschnitt und ein Zehntel.** Der Durchschnitt lässt sich von Hand nachrechnen. Einen Test auf Signifikanz gibt es nicht: Bei fünf Karten täuschte er Genauigkeit vor. Dafür steht unter fünf Fällen dabei, dass es Zufall sein kann.
- **Höchstens 20 Karten davor.** Sonst verglichen wir heute mit dem ersten Tag des Projekts.
- **Die Werkzeuge bekommt nur der Prüfer.** Die Leitung ist an ihrem Ziel für Tokens ([ADR 0033](0033-board-fuer-sitzungen.md)). Aufrufen darf auch sie, und auf der Seite kann es der Nutzer. Die Rolle erkennt das Büro am Namen „Prüfer“, wie die Leitung.
- **`PRUEFUNG.md` wird übernommen, nicht umgestellt.** Eine Zeile gilt als dieselbe, wenn Rückblick und Änderung gleich sind; Leerraum und ein Punkt am Ende zählen nicht, und eine Zeile ohne Nummer gehört zu der Runde, die dasselbe sagt. Ein Beschluss ohne Zahlen, der im Rückblick inzwischen anders lautet, bleibt dieselbe Änderung. Sie steht am Board Wort für Wort, denn Fälle dahinter gibt es nicht, und erfinden will sie niemand.

## Wenn etwas dazwischenkommt

| | Was geschieht |
| --- | --- |
| Zweimal gedrückt | Dieselbe Änderung und derselbe Fall werden abgelehnt, ein zweites Übernehmen und Messen ändert nichts. |
| Vertauschte Reihenfolge | Eine Messung für ein früheres Fertigwerden fällt weg. |
| Zwei zugleich | `board.db` sperrt beim Schreiben, jede Änderung bekommt ihre eigene Nummer. |
| Programm endet, während eine Karte wartet | Nach dem nächsten Start misst es sie, sobald es einmal nachgesehen hat, wer da ist. |
| Karte wieder geöffnet, während sie wartet | Gemessen wird erst, wenn sie erneut fertig ist, dann mit allen Runden. |
| Abbruch in der Mitte | SQLite nimmt alles zurück, auch den neuen Aufbau der Datei. Vor diesem entsteht eine Sicherung ([ADR 0034](0034-sicherung.md)). |

## Folgen

- Karten, die vor diesem Stand fertig wurden, misst das Büro nach, soweit Verlauf und Kassenbuch noch zurückreichen. Der Rest bleibt „nicht messbar“.
- Der Prüfer trägt etwa 900 Tokens mehr mit als die anderen. Es ist eine Sitzung, und die Zahlen sind ihre Arbeit.
- Das Meeting nimmt das Urteil vom Board, und eine Änderung daraus lässt sich beenden ([ADR 0077](0077-meeting-mit-moderator.md)). Was jemand von Hand einträgt, bleibt eine reine Messung.
