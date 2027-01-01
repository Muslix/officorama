# Ablauf

So arbeitet das Team am Mondhafen. Jede Sitzung liest zuerst diese Datei.

## Rollen

| Rolle | Aufgabe | Ordner |
| --- | --- | --- |
| Leitung | verteilt die Aufgaben und hält den Hafenplan aktuell | docs/leitung |
| Spiel | baut Schiffe und Kräne | docs/spiel |
| Grafik | baut die Modelle in Blender | docs/grafik |

## Arbeiten

- Jede Karte bekommt einen eigenen Branch, auch eine kleine.
- Nie direkt auf `main` pushen.
- Höchstens fünf Sitzungen arbeiten zugleich.

Vor jedem Commit:

- Den Hafen einmal starten und ein Schiff anlegen lassen.
- Nachsehen, ob die Ausgabe von Godot ohne rote Zeilen ist.

## Nur für die Grafik

- Modelle haben höchstens 5.000 Dreiecke, der Leuchtturm darf mehr.
- Gerendert wird nacheinander, nie zu zweit.
- Höchstens zwei Blender gleichzeitig offen, sonst reicht der Speicher nicht.

## Tests

| Was sich ändert | Was vorher läuft |
| --- | --- |
| Kräne oder Kisten | eine Entladung mit 50 Kisten |
| Speichern und Laden | ein Spielstand von gestern |

## Übergabe

Wer aufhört, schreibt in seine `UEBERGABE.md`, was offen ist.

## Rückblick

Nach fünf fertigen Aufgaben sammelt die Leitung, was besser gehen könnte.
