# Zahlen für den Prüfer: 28.12.2026 12:00 bis 28.12.2026 14:00 (2 h)

- **Projekt:** E:\Beispiel\Mein Spiel
- **Protokolle:** 3 mit 71 Zeilen aus dem Zeitraum

> Kleiner Zeitraum: nur 23 Aufrufe, unter 100. Ein einzelner Vorfall verschiebt jede Quote je 100 Aufrufe stark.

## Alle Zahlen

| Zahl | Wert | je 100 Aufrufe | So gezählt |
| --- | --- | --- | --- |
| Nachrichten | 2 | 8,7 | Jede Nachricht an eine Session oder einen Helfer einmal, als sie gesendet wurde. Gescheiterte zählen nicht. |
| Nachrichten mit „Platz“, „Slot“ | 1 | 4,3 | Der Text enthält mindestens eines davon, auch als Teil eines Wortes. Groß und klein ist gleich. |
| Commits | 5 | 21,7 | Nach dem Datum des Autors, ohne Zusammenführungen. Jeder zählt einmal: im Hauptbranch, sonst beim ersten Branch, der ihn hat. |
| Dateien, die in zwei offenen Branches geändert sind | 1 | – | Stand am Ende des Zeitraums, je Branch verglichen mit dem Hauptbranch. Was nicht committet ist, zählt nicht. |
| Aufrufe von Werkzeugen | 23 | – | Jeder Aufruf einmal, als er begann, auch die der Helfer. |
| Gescheiterte Aufrufe | 4 | 17,4 | Ergebnisse mit Fehler. Was der Nutzer abgebrochen hat, zählt nicht dazu. |
| Längste Reihe gescheiterter Aufrufe | 4 | – | So viele Aufrufe derselben Session scheiterten nacheinander, ohne Erfolg dazwischen. |
| Wiederholungen | 1 | 4,3 | Reihen, in denen derselbe Aufruf mit derselben Eingabe mindestens dreimal nacheinander kam. Eine Reihe zählt einmal. |
| Zusammenfassungen | 1 | 4,3 | So oft wurde der Kontext einer Session zusammengefasst, ohne Helfer. |
| Zusammenfassungen mitten in einer Aufgabe | 1 | 4,3 | Davon die, bei denen mindestens zwei verschiedene Werkzeuge in den 10 Aufrufen davor und in den 5 danach vorkommen. |
| Wartezeit auf den Nutzer | 0 s | 0 s | Zeit von einer Rückfrage bis zur Antwort. Freigaben im Terminal stehen nicht im Protokoll und fehlen hier. |
| Rückfragen ohne Antwort | 1 | – | Am Ende des Zeitraums noch offen. Auch die einer inzwischen beendeten Session. |
| Wartezeit der offenen Rückfragen | 10 min | – | Von der Rückfrage bis zum Ende des Zeitraums, nicht in der Wartezeit oben enthalten. |
| Vom Nutzer korrigiert | 1 | 4,3 | Nachrichten des Nutzers, während die Session noch arbeitete. |
| Vom Nutzer abgebrochen | 1 | 4,3 | Mit Esc unterbrochen oder einen Aufruf abgelehnt. Beides zugleich zählt einmal. |
| Verbrauch, gewichtet | 59.850 | 260.217 | Tokens aller Antworten samt Helfern, gewichtet nach der Preisliste. 1 ist ein Token Eingabe von Opus 5.6. |
| Davon neu eingelesen nach Zusammenfassungen | 1.350 | 5.870 | Eingabe und Schreiben in den Cache bei der ersten Antwort nach jeder Zusammenfassung, gewichtet. |
| Anteil des neuen Einlesens am Verbrauch | 2,3 % | – | Die Zeile darüber geteilt durch den gewichteten Verbrauch. |
| Antworten des Modells | 21 | 91,3 | Jede Antwort einmal, auch wenn sie in mehreren Zeilen oder Protokollen steht. |
| Tokens Eingabe | 2.100 | 9.130 | Nicht gewichtet, ohne Cache. |
| Tokens in den Cache geschrieben | 21.000 | 91.304 | Nicht gewichtet, für 5 Minuten und für 1 Stunde zusammen. |
| Tokens aus dem Cache gelesen | 210.000 | 913.043 | Nicht gewichtet. |
| Tokens Ausgabe | 4.200 | 18.261 | Nicht gewichtet. |
| Rechenzeit von Godot | 25 min | 1 h 49 min | So lange lief Godot für eine Session. Gemessen nur, solange das Büro lief. |
| Rechenzeit von Blender | 0 s | 0 s | So lange lief Blender für eine Session. Gemessen nur, solange das Büro lief. |
| Das Büro lief | 1 h 0 min | – | So viel vom Zeitraum hat das Büro gemessen. |

## Pro Session

Sessions mit gleichem Namen stehen in einer Zeile.

| Zahl | Grafik | Spiel |
| --- | --- | --- |
| Aufrufe von Werkzeugen | 6 | 17 |
| Gescheiterte Aufrufe | 4 | 0 |
| Längste Reihe gescheiterter Aufrufe | 4 | 0 |
| Wiederholungen | 1 | 0 |
| Zusammenfassungen | 0 | 1 |
| Zusammenfassungen mitten in einer Aufgabe | 0 | 1 |
| Rückfragen ohne Antwort | 1 | 0 |
| Wartezeit der offenen Rückfragen | 10 min | 0 s |
| Vom Nutzer korrigiert | 1 | 0 |
| Vom Nutzer abgebrochen | 1 | 0 |
| Verbrauch, gewichtet | 14.250 | 45.600 |
| Davon neu eingelesen nach Zusammenfassungen | 0 | 1.350 |
| Antworten des Modells | 5 | 16 |
| Tokens Eingabe | 500 | 1.600 |
| Tokens in den Cache geschrieben | 5.000 | 16.000 |
| Tokens aus dem Cache gelesen | 50.000 | 160.000 |
| Tokens Ausgabe | 1.000 | 3.200 |
| Rechenzeit von Godot | 0 s | 25 min |

## Nachrichten

| Paar | Anzahl |
| --- | --- |
| Grafik → Spiel | 1 |
| Spiel → Grafik | 1 |

## Nachrichten mit „Platz“, „Slot“

| Wort | Anzahl |
| --- | --- |
| Platz | 1 |
| Slot | 1 |

## Commits

| Branch | Anzahl |
| --- | --- |
| tor | 3 |
| main | 2 |

## Dateien, die in zwei offenen Branches geändert sind

| Datei (Branches) | Anzahl |
| --- | --- |
| spiel/welt.gd (licht, tor) | 2 |

## Fehlertexte

Gleich ist ein Fehler, wenn sein Text bis auf Zahlen gleich ist.

| Text | Anzahl |
| --- | --- |
| Zeile #: Farbe \| fehlt | 3 |
| Sperre belegt | 1 |
