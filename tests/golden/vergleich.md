# Vorher und nachher

- **Vorher:** 28.12.2026 10:00 bis 28.12.2026 12:00 (2 h)
- **Nachher:** 28.12.2026 12:00 bis 28.12.2026 14:00 (2 h)
- **Projekt:** E:\Beispiel\Mein Spiel
- **Protokolle:** vorher 2 mit 13 Zeilen aus dem Zeitraum, nachher 3 mit 71 Zeilen aus dem Zeitraum

> Vorher: Kleiner Zeitraum: nur 5 Aufrufe, unter 100. Ein einzelner Vorfall verschiebt jede Quote je 100 Aufrufe stark.

> Nachher: Kleiner Zeitraum: nur 23 Aufrufe, unter 100. Ein einzelner Vorfall verschiebt jede Quote je 100 Aufrufe stark.

## Alle Zahlen

Zuerst die Quoten lesen: Eine Summe wächst schon, wenn mehr gearbeitet wurde.

| Zahl | Vorher | Nachher | Änderung | je 100 Aufrufe | So gezählt |
| --- | --- | --- | --- | --- | --- |
| Nachrichten | 2 | 2 | ±0 % | 40,0 → 8,7 (−78 %) | Jede Nachricht an eine Sitzung oder einen Helfer einmal, als sie gesendet wurde. Gescheiterte zählen nicht. |
| Nachrichten mit „Platz“, „Slot“ | 1 | 1 | ±0 % | 20,0 → 4,3 (−78 %) | Der Text enthält mindestens eines davon, auch als Teil eines Wortes. Groß und klein ist gleich. |
| Commits | 1 | 5 | +400 % | 20,0 → 21,7 (+8,7 %) | Nach dem Datum des Autors, ohne Zusammenführungen. Jeder zählt einmal: im Hauptbranch, sonst beim ersten Branch, der ihn hat. |
| Dateien, die in zwei offenen Branches geändert sind | 0 | 1 | – | – | Stand am Ende des Zeitraums, je Branch verglichen mit dem Hauptbranch. Was nicht committet ist, zählt nicht. |
| Aufrufe von Werkzeugen | 5 | 23 | +360 % | – | Jeder Aufruf einmal, als er begann, auch die der Helfer. |
| Gescheiterte Aufrufe | 1 | 4 | +300 % | 20,0 → 17,4 (−13 %) | Ergebnisse mit Fehler. Was der Nutzer abgebrochen hat, zählt nicht dazu. |
| Längste Reihe gescheiterter Aufrufe | 1 | 4 | +300 % | – | So viele Aufrufe derselben Sitzung scheiterten nacheinander, ohne Erfolg dazwischen. |
| Wiederholungen | 0 | 1 | – | 0,0 → 4,3 | Reihen, in denen derselbe Aufruf mit derselben Eingabe mindestens dreimal nacheinander kam. Eine Reihe zählt einmal. |
| Zusammenfassungen | 0 | 1 | – | 0,0 → 4,3 | So oft wurde der Kontext einer Sitzung zusammengefasst, ohne Helfer. |
| Zusammenfassungen mitten in einer Aufgabe | 0 | 1 | – | 0,0 → 4,3 | Davon die, bei denen mindestens zwei verschiedene Werkzeuge in den 10 Aufrufen davor und in den 5 danach vorkommen. |
| Wartezeit auf den Nutzer | 5 min | 0 s | −100 % | 1 h 40 min → 0 s (−100 %) | Zeit von einer Rückfrage bis zur Antwort. Freigaben im Terminal stehen nicht im Protokoll und fehlen hier. |
| Rückfragen ohne Antwort | 0 | 1 | – | – | Am Ende des Zeitraums noch offen. Auch die einer inzwischen beendeten Sitzung. |
| Wartezeit der offenen Rückfragen | 0 s | 10 min | – | – | Von der Rückfrage bis zum Ende des Zeitraums, nicht in der Wartezeit oben enthalten. |
| Vom Nutzer korrigiert | 0 | 1 | – | 0,0 → 4,3 | Nachrichten des Nutzers, während die Sitzung noch arbeitete. |
| Vom Nutzer abgebrochen | 0 | 1 | – | 0,0 → 4,3 | Mit Esc unterbrochen oder einen Aufruf abgelehnt. Beides zugleich zählt einmal. |
| Verbrauch, gewichtet | 5.700 | 59.850 | +950 % | 114.000 → 260.217 (+128 %) | Tokens aller Antworten samt Helfern, gewichtet nach der Preisliste. 1 ist ein Token Eingabe von Opus 5.6. |
| Davon neu eingelesen nach Zusammenfassungen | 0 | 1.350 | – | 0,0 → 5.870 | Eingabe und Schreiben in den Cache bei der ersten Antwort nach jeder Zusammenfassung, gewichtet. |
| Anteil des neuen Einlesens am Verbrauch | 0,0 % | 2,3 % | +2,3 Punkte | – | Die Zeile darüber geteilt durch den gewichteten Verbrauch. |
| Antworten des Modells | 2 | 21 | +950 % | 40,0 → 91,3 (+128 %) | Jede Antwort einmal, auch wenn sie in mehreren Zeilen oder Protokollen steht. |
| Tokens Eingabe | 200 | 2.100 | +950 % | 4.000 → 9.130 (+128 %) | Nicht gewichtet, ohne Cache. |
| Tokens in den Cache geschrieben | 2.000 | 21.000 | +950 % | 40.000 → 91.304 (+128 %) | Nicht gewichtet, für 5 Minuten und für 1 Stunde zusammen. |
| Tokens aus dem Cache gelesen | 20.000 | 210.000 | +950 % | 400.000 → 913.043 (+128 %) | Nicht gewichtet. |
| Tokens Ausgabe | 400 | 4.200 | +950 % | 8.000 → 18.261 (+128 %) | Nicht gewichtet. |
| Rechenzeit von Godot | unbekannt | 25 min | – | – → 1 h 49 min | So lange lief Godot für eine Sitzung. Gemessen nur, solange das Büro lief. |
| Rechenzeit von Blender | unbekannt | 0 s | – | – → 0 s | So lange lief Blender für eine Sitzung. Gemessen nur, solange das Büro lief. |
| Das Büro lief | 0 s | 1 h 0 min | – | – | So viel vom Zeitraum hat das Büro gemessen. |

## Fehlertexte

Gleich ist ein Fehler, wenn sein Text bis auf Zahlen gleich ist. „Wieder da“ heißt: vorher nicht, aber sonst seit 30 Tagen davor.

| Stand | Vorher | Nachher | Text |
| --- | --- | --- | --- |
| neu | 0 | 3 | Zeile #: Farbe \| fehlt |
| wieder da | 0 | 1 | Sperre belegt |
| weg | 1 | 0 | Zeile #: Klammer fehlt |
