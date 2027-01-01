# ADR 0054: Der Server liest die JSON eines Sprites, die Seite spielt nur ab

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Ein Sprite soll in der Mediathek aussehen wie im Spiel (Spec 3.11): Ebenen und Teile übereinander, drehbar, in Bewegung. Wie seine Bögen gepackt sind, sagt eine JSON auf drei Arten (Raster, `wrap_rows`, `rects`). Gebraucht wird das an zwei Stellen: groß in der
Ansicht und klein in jeder Kachel. Ein Bogen hat bis zu 39 Millionen Pixel, und am PC rendert nebenher oft Blender.

## Entscheidung

- **Gelesen wird die JSON einmal, in `mediathek/domain/sprites.py`.** Dort wird aus jeder Packart dieselbe Form: eine Liste von Ausschnitten und je Achse, um wie viel ihre Werte weiterzählen. Die Seite addiert nur noch. Läse sie die JSON selbst, gäbe es das Format in zwei Sprachen.
- **Kacheln setzt der Server zusammen,** mit Pillow und demselben Zwischenspeicher wie andere Vorschaubilder ([0039](0039-mediathek.md)). Im Browser müsste jede sichtbare Kachel ihre ganzen Bögen laden. Der Name im Zwischenspeicher enthält alle Dateien samt JSON.
- **Lieber der ganze Bogen als ein falsches Bild.** Ein Raster muss auf den Pixel genau zur Größe des Bildes passen, `rects` müssen hineinpassen. Sonst nennt die Ansicht den Grund. Ein kaputter Bogen hält die anderen nicht auf.
- **Was übereinander liegt, steht nicht in der JSON,** also gilt eine Regel: Bögen ohne Ablauf sind Teile, `body` oder `idle` liegt unten. Hat eine Bewegung einen eigenen Schatten, ist sie eine ganze Figur und ersetzt das unterste Teil; ohne liegt sie darüber wie eine
  Drehscheibe. Eine Arbeitsszene liegt immer darüber. Trifft das nicht zu, nimmt der Nutzer Teile mit einem Klick dazu oder weg.
- **Die Teamfarbe wird mit der Ebene `team` malgenommen.** Sie ist hell, wo die Farbe hingehört, und durchsichtig, wo nicht. Nachts wird das Gemalte dunkler, und `glow` kommt als Licht dazu.
- **Ohne Transparenz zählt die Helligkeit** (ergänzt am 01.01.2027). Viele Programme rendern `team` als reines Graustufenbild und `glow` auf Schwarz. Dann heißt Schwarz „hier ist nichts“, und Grau sagt, wie stark die Teamfarbe ist; Licht und Schatten kommen aus dem Bild darunter. Vorher deckte das Schwarz das ganze Sprite zu. Ob Transparenz da ist, sieht das Büro je Bogen nach, denn die JSON sagt es nicht.
- **Ein Bau ist halb fertig zu sehen.** Auf der Achse `stage` sind die ersten Bilder oft noch leer, deshalb nimmt die Kachel die Mitte.
- **Eine Richtung ist ein Teil einer Drehung,** keine Nummer. So sehen ein Rumpf mit 32 und ein Turm mit 16 Richtungen dorthin, wohin sie sollen.
- **Ein Bild ist eine Liste von Ausschnitten,** bei Raster und `rects` mit höchstens einem. So brauchen `pieces` keinen eigenen Weg.
- **Szenen (`clips`, `stages`) sind Nummern im Ablauf ihres Bogens** (`mediathek/domain/scenes.py`). Der Server prüft, dass es die Bilder gibt; was wann läuft, entscheidet die Seite (`static/scenes.mjs`), denn dort steht der Regler, und dort wird ausgelost. Was für die Lage oder Reihenfolge der Bilder zählt, muss stimmen,
  sonst ist der ganze Bogen zu sehen. Gewicht, Pause und Klang sind Zugaben: Sind sie unverständlich, gilt, was ohne sie gilt.
- **Eine Arbeit (`halle_work`) kennt ihr ruhendes Gebäude (`halle`).** Der Server legt dessen untersten Bogen darunter, denn nur er liest beide JSON. Darum ändert sich mit dem Gebäude auch die Kachel der Arbeit.
- **Was das Format offen lässt,** ist hier so entschieden: Bei Fortschritt 0 ruht das Gebäude. Eine Einlage kommt nach einem von sechs Durchgängen. Während einer Pause bleibt das letzte Bild stehen. Ein Teil ohne `state` erbt keinen. Der ganze Vorgang bleibt bei jeder Schleife mindestens zwei Sekunden.
- **Bögen packt der Browser neben der Seite aus** (`createImageBitmap`) und nur die, die zu sehen sind. Bis 48 Millionen Pixel bleiben für den schnellen Wechsel liegen; beim Schließen gibt die Seite alle ausdrücklich frei. Angehalten läuft keine Uhr.

## Folgen

- Ein neues Feld im Format ändert nur `sprites.py`, solange am Ende Ausschnitte und Achsen herauskommen. Ein neues Feld in `clips` oder `stages`, das den Ablauf ändert, braucht auch `static/scenes.mjs`.
- Liegt eine Bewegung falsch über oder statt einem Teil, ist die Regel mit dem Schatten der Ort, an dem es zu ändern ist (`stack` in `static/sprites.mjs`).
