# ADR 0008: Der Raum entsteht aus einem Grundriss und runden Körpern

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Das Büro soll nach einem echten Raum aussehen, ohne fremde Bilder, ohne Build-Schritt und bei jeder Anzeigegröße scharf. Die nächsten Items lassen darin Menschen gehen, Zettel aufhängen und
mehrere Büros nebeneinander stehen.

## Entscheidung

- **Ein Grundriss als Daten** (`static/room/floorplan.mjs`), in Metern: Tische, Sitzplätze, Möbel, Tafeln, Tür und Wege. Zeichnen und Gehen nutzen dieselben Zahlen. Tests halten die Wege frei von Möbeln
  und jeden Platz von der Tür aus erreichbar.
- **Körper statt Flächen:** `pen.mjs` kennt Säulen, runde Rümpfe, Kugeln, Hauben, Stränge und Platten im Raum und gibt jeder Fläche ihre Helligkeit aus ihrer Richtung. Möbel und Menschen bestehen nur daraus,
  deshalb stimmen Licht und Blickwinkel in allen vier Richtungen.
- **Reihenfolge aus Quadern:** Was in jeder Lesart hinter etwas anderem liegt, wird zuerst gezeichnet. Nach der Mitte zu sortieren genügt nicht, sobald etwas lang ist.
- **Ein Stuhl und sein Tisch sind zwei Dinge.** Wer sitzt, gehört zum Stuhl, seine Arme zum Tisch, sonst lägen die Hände darunter.
- **Tag und Abend** sind dieselben Farben mit anderem Licht (`MOODS` in `colours.mjs`). Wie nah eine brennende Lampe ist, bestimmt, wie hell ein Ding wird.
- **Text ist HTML über dem Canvas.** Was an der Wand hängt, liegt mit einer CSS-Matrix im Winkel der Wand. Namensschilder ordnet `labels.mjs` an, bis keines ein anderes verdeckt.
- **Die Wandfarbe ist ein Name** (`wandfarbe`), kein Farbwert: Der Browser weiß, wie sie am Tag und am Abend aussieht.
- **Schriften** liegen auf lateinische Zeichen gekürzt mit ihrer Lizenz unter `static/fonts/`. Keine der beiden hat einen reservierten Namen, Kürzen ist also erlaubt.

## Folgen

- Ein ganzes Bild kostet ohne Grafikkarte rund 60 ms. Seit sich die Menschen bewegen, wird deshalb nur neu gezeichnet, was sich geändert hat (ADR 0010).
- Der Grundriss ist in jedem Büro derselbe. Welche Rolle an welchem Tisch sitzt und was darauf steht, kommt aus dem Stand (ADR 0048). Der Boden mit allem, was sich nicht bewegt, wird nur neu gezeichnet, wenn sich Rollen, Ausstattung
  oder Renderplatz ändern; eine neue Ausstattung ist ein Satz in `props.mjs`.
- Neue Möbel brauchen einen Eintrag im Grundriss und eine Funktion in `furniture.mjs`.
- Namen mit Zeichen außerhalb des lateinischen Alphabets erscheinen in der Schrift des Systems.
- Vorläufig: Unter dem Raum steht nur das letzte Ereignis, ältere Nachrichten stehen in der Karte der Person (ADR 0013).
- Was an Aufgabenwand und Brett hängt, steht in ADR 0018.
