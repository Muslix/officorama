# ADR 0092: Plätze für schwere Programme vergibt nur das Büro

- Status: angenommen
- Datum: 2027-01-01

## Kontext

Zwei Blender zugleich füllen den Speicher einer Grafikkarte, ein drittes lässt alle scheitern. Bisher half sich ein Projekt mit einem eigenen Skript und zwei Ordnern als Sperre, und das Büro zeigte nur die zwei Godot-Plätze dazu. Das galt für ein Programm, nur für die, die das Skript nahmen, und blieb nach einem Abbruch liegen. Die Warnung „Mehr als vier Sitzungen arbeiten zugleich“ zählte Köpfe: Sieben leichte Sitzungen stören niemanden, zwei schwere schon.

## Entscheidung

- **Ein neues Paket `plaetze/`** mit reiner Rechnung in `domain/line.py`: Aus dem, was angefragt ist und was läuft, wird, wer einen Platz hat und wer wartet. Es kennt weder Board noch Oberfläche und kommt mit der Standardbibliothek aus, denn das Werkzeug und der Befehl laufen als eigene kurze Programme ([ADR 0033](0033-board-fuer-sitzungen.md)).
- **Nur das Büro vergibt,** im Takt einer Sekunde und an einer Stelle (`Granting`). Das Werkzeug `platz` und der Befehl `officorama platz` schreiben ihre Anfrage in `schlange.db` im eigenen Ordner und lesen dort die Antwort. So gehen zwei gleichzeitige Anfragen nie an denselben Platz. Jeder Zugriff sperrt die Datei von Anfang an; auch zwei Büros, die einen Augenblick nebeneinander laufen, sehen darum dasselbe.
- **Gezählt wird, was läuft** (3.5), auch ohne Platz Gestartetes. Ein Platz gehört zu dem Programm, das dieselbe Sitzung danach startet, und endet mit ihm, gleich ob es fertig wurde oder abstürzte. Ein nicht benutzter verfällt nach zwei Minuten. Der Befehl hält seinen, solange er lebt: Er gibt alle fünf Sekunden ein Lebenszeichen, nach 15 Sekunden Stille gilt er als beendet.
- **Streng der Reihe nach.** Wer vorn steht, hält alle hinter sich auf, auch wenn für sie ein Platz frei wäre. Nur so bekommt, wer zwei auf einmal braucht, sie je. Ein Paar bekommt beide oder keinen und hält beim Warten nichts fest, also können zwei Paare einander nicht blockieren. Wer auf „Hold“ steht, behält seine Stelle, lässt die anderen aber vor.
- **Vorrang ist ein Vorsprung in Minuten:** Eine dringende Karte gilt, als hätte sie 30 Minuten früher gefragt, eine hohe 10, eine niedrige 10 später. Die Reihenfolge zweier Anfragen ändert sich dadurch nie mit der Zeit, und niemand verhungert: Wer länger wartet als der Abstand, kommt vor jeder neuen dran.
- **Kann das Büro nicht zählen, antwortet es nicht.** Ist es zu oder fehlt die Messung, sagt das Werkzeug das nach fünf Sekunden, und der Befehl startet mit einer Warnung ohne Platz. Kein Skript bleibt stehen, weil das Büro zu ist. Beendet wird nie ein Programm.
- **Der Befehl wartet, ohne etwas zu starten:** Er fragt nur die Datei. Was er startet, erbt `OFFICORAMA_PLATZ`. Holt ein Skript darin noch einmal einen Platz für dasselbe Programm, wartete es sonst auf sich selbst.
- **Grenzen stehen in den Einstellungen** (`plaetze`, [ADR 0046](0046-einstellungen-an-einem-ort.md)), eine je Zeile. Ab Werk gilt nur „Godot: 2“, wie bisher. Was das Büro sonst Schweres laufen sah, schlägt es dort mit einer Zahl vor, die in Arbeits- und Kartenspeicher passt; begrenzt wird es erst, wenn der Nutzer es einträgt.
- **Hold für alle** merkt sich niemand. Es gilt, wenn jeder steht, der stehen kann; dann vergibt das Büro nichts.
- **Die Warnung folgt der Last** (`domain/strain.py`): Prozessor, Arbeitsspeicher oder Speicher der Grafikkarte sind eine Minute lang zu 90 % voll. Die Auslastung der Grafikkarte zählt nicht, denn beim Rendern soll sie voll sein. Die Warnung geht erst, wenn es 20 Prozentpunkte weniger sind. Fehlt eine Messung, beginnt die Minute von vorn. Eine Prozentzahl steht nicht im Satz, sonst änderte er sich mit jeder Messung.

| Was | Was geschieht |
| --- | --- |
| Zweimal gefragt | Sie behält ihre Stelle in der Schlange, auch wenn sie jetzt eine andere Zahl will. |
| Zurückgegeben, bevor sie dran war | Die Anfrage ist weg, die Nächsten rücken auf. |
| Zwei zugleich | Beide stehen in der Datei, das Büro vergibt nacheinander. |
| Abbruch in der Mitte | Das Werkzeug: Nach zehn Sekunden weckt das Büro sie mit der Antwort. Der Befehl: Nach 15 Sekunden ist der Platz frei. |
| Das Büro startet neu | Die Schlange steht in der Datei, gezählt wird neu. |
| Die Datei ist kaputt | Sie liegt beiseite, alle fragen neu. |

## Folgen

- Wer ein Programm startet, ohne zu fragen, bekommt es. Es zählt mit, und die anderen warten länger. Verhindern will das Büro das nicht.
- Startet eine Sitzung etwas über einen Umweg, an dem sich ihre Herkunft nicht erkennen lässt, zählt es als fremd, und ihr Platz verfällt nach zwei Minuten. Der Befehl hat das Problem nicht.
- Die Beschreibungen aller Werkzeuge werden durch `platz` um rund 145 Tokens länger, das Ziel aus ADR 0033 steigt auf 2.200 und für die Leitung auf 2.750. Ein zweites Werkzeug zum Zurückgeben hätte noch einmal so viel gekostet: Dafür steht die Anzahl 0.
- Im Raum stehen weiter zwei Testrechner. Erlaubt der Nutzer mehr Godot zugleich, sitzen die übrigen an ihrem Tisch.
