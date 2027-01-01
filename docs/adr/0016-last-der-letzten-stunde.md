# ADR 0016: Die letzte Stunde der Last liegt im Speicher, zugeordnet wird beim Zeigen

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Die Ansicht „Last“ zeigt 60 Minuten je Sitzung und Programm. Gemessen wird alle zwei Sekunden, das wären 1800 Messungen. `verlauf.db` (ADR 0011) kennt nur Minuten, Personen und keine Programme. Der Stand
geht bis zu zweimal je Sekunde an die Seite, eine Stunde passt dort nicht hinein. Und nach `/clear` hat dieselbe Person eine neue Kennung ihrer Sitzung.

## Entscheidung

- **Der Server hält Mittelwerte über 15 Sekunden** (`buero/domain/load_hour.py`), 240 Augenblicke. Das ist etwa ein Punkt je Bildpunkt im Verlauf. Eine Spitze unter 15 Sekunden erscheint niedriger, dafür
  bleibt jeder Augenblick eine Summe wie in ADR 0006.
- **Eigene Schnittstelle `GET /api/last`**, die immer die ganze Stunde liefert. Die Seite holt sie beim Öffnen und danach alle 15 Sekunden, nur solange die Ansicht offen ist. Den letzten Augenblick nimmt sie aus
  dem Stand. Nur Neues nachzuliefern spart wenig: Mit sieben Sitzungen sind es 950 KB und 18 ms auf demselben Rechner, 2,3 MB im Speicher.
- **Gespeichert wird je Sitzung, zugeordnet erst beim Abruf.** So steht auch das unter der Person, was sie vor `/clear` brauchte.
- **Neue Tischfarben.** Die alten waren bei Rot-Grün-Schwäche nicht zu unterscheiden (kleinster Abstand zweier Nachbarn 4,1 in OKLab mal 100, nötig sind 8). Die neuen sind es alle, 36 Paare, mindestens 8,5.
  Statt eigener Farben für den Verlauf haben sich die Tische geändert, denn eine Sitzung soll überall dieselbe Farbe haben.
- **Streifen für alle ohne Tisch im gezeigten Büro.** Mehr als neun Farben, die auch bei Rot-Grün-Schwäche zu trennen sind, gibt es nicht. „Rezepte sortieren“ aus der Vorführung und „Leitung“ lagen
  nur 2,0 auseinander. Ein Muster sieht jeder.
- **Gezeichnet als SVG ohne Bibliothek**, gerechnet in `hour.mjs`. Der Raum darunter steht so lange still.

## Folgen

- Nach einem Neustart beginnt die Stunde leer. Ein Tag zurück geht nur mit `verlauf.db`, ohne Programme.
- Eine beendete Sitzung behält ihren Namen und ihre Werte, solange sie in der Stunde liegt. Ihre Farbe kann sich dann ändern, denn sie hat keinen Tisch mehr.
- Unter den Gestreiften können sich zwei gleichen: Sitzungen ohne Büro und Personen ohne Tisch teilen sich drei Farben, und ein drittes Büro hat dieselben Tischfarben wie das zweite. Dort trennen nur die
  Linie, der Platz im Stapel und der Name.
- Einige Farben haben zur Fläche weniger als 3:1 Kontrast. Darum gibt es die Trennlinien, die Oberkante und jede Zahl auch als Text.
