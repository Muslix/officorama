# ADR 0053: Zahlen je Karte und Änderungen am Ablauf stehen am Board

- Status: angenommen; was beim Übernehmen als dieselbe Änderung gilt, steht genauer in [ADR 0086](0086-team-ohne-dateien.md)
- Datum: 2026-12-29

## Kontext

Ob eine Änderung am Ablauf geholfen hat, zählte bisher jemand von Hand und schrieb es in `PRUEFUNG.md`. Der Verlauf des Boards weiß das meiste davon selbst. Was er nicht weiß (angehaltene Zeit, Nachrichten, Verbrauch), steht im Verlauf des Büros
([ADR 0011](0011-verlauf-und-zahlen.md)) und im Kassenbuch ([ADR 0019](0019-kassenbuch.md)), und beide vergessen nach 30 Tagen.

## Entscheidung

- **Zeiten und Runden rechnet das Board bei jedem Blick neu** aus seinem Verlauf. Gespeichert ist davon nichts, also kann nichts auseinanderlaufen.
- **Was nur das laufende Büro misst, schreibt es je fertiger Karte einmal in `board.db`** (Tabelle `figures`), sobald das Kassenbuch alle Protokolle gelesen hat. Dabei steht, für welches Fertigwerden es gilt: Wird die Karte noch einmal geöffnet, gilt es nicht mehr. Das Schreiben ist keine Änderung am Board, sonst läse die Seite
  bei jeder Messung alles neu.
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
| Abbruch in der Mitte | SQLite nimmt alles zurück, auch den neuen Aufbau der Datei. Vor diesem entsteht eine Sicherung ([ADR 0034](0034-sicherung.md)). |

## Folgen

- Karten, die vor diesem Stand fertig wurden, misst das Büro nach, soweit Verlauf und Kassenbuch noch zurückreichen. Der Rest bleibt „nicht messbar“.
- Der Prüfer trägt etwa 900 Tokens mehr mit als die anderen. Es ist eine Sitzung, und die Zahlen sind ihre Arbeit.
- Das Meeting nimmt das Urteil vom Board, und eine Änderung daraus lässt sich beenden ([ADR 0077](0077-meeting-mit-moderator.md)). Was jemand von Hand einträgt, bleibt eine reine Messung.
