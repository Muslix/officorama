# ADR 0010: Bewegung aus Wegen und Haltungen, gezeichnet in Lagen

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Man soll ohne Text erkennen, was jemand tut. Dazu müssen Menschen gehen, sich setzen, tippen und lesen, sechzigmal in der Sekunde. Ein ganzes Bild des Raums kostet ohne Grafikkarte rund 60 ms (ADR 0008),
erlaubt sind 8 ms.

## Entscheidung

- **Vier Schritte, jeder für sich prüfbar:** `goals.mjs` macht aus dem Stand ein Ziel je Person (Platz und Tätigkeit), `paths.mjs` einen Weg dorthin, `crew.mjs` entscheidet, wer wann losgeht,
  `motions.mjs` sagt, wie jemand in diesem Augenblick aussieht. Keiner der vier zeichnet oder kennt eine Uhr.
- **Wege nur auf den Linien des Grundrisses,** rechts von der Mitte, mit runden Ecken. Jede Bahn hält Abstand zu Möbeln. Weite Wege geht man schneller, auch der längste dauert samt Aufstehen und
  Hinsetzen höchstens 4 Sekunden.
- **Ausgewichen wird beim Losgehen.** Wer aufsteht, sucht eine Seite des Gangs und eine kurze Wartezeit, mit denen er allen, die schon gehen, fernbleibt. Unterwegs muss dann niemand anhalten.
  Gibt es keine solche Bahn, nimmt er die mit dem meisten Abstand: Lieber kommen sich zwei kurz nah, als dass jemand festsitzt.
- **Die Füße stehen fest auf dem Boden.** Tritte liegen als Punkte auf der Bahn, das Bein richtet sich nach ihnen. So rutscht niemand, auch nicht in Kurven.
- **Haltungen sind reine Funktionen der Zeit** mit festem Zufall je Person. Zwei Haltungen gehen weich ineinander über. Dieselbe Sekunde ergibt immer dasselbe Bild.
- **Lagen mit Schlüssel** (`paint.mjs`): Jede Lage nennt, wovon ihr Aussehen abhängt. Gleicher Schlüssel, gleiches Bild. Neu gezeichnet werden nur die Rechtecke, in denen sich ein Schlüssel geändert hat, und
  was stillsteht, kommt darin als fertiges Bild.
- **Der Schalter „Bewegung“ ist die einzige Stelle, die das Büro ruhig stellt.** `prefers-reduced-motion` liest das Programm nicht. Aus heißt: Alle sind sofort am Ziel, gezeichnet wird nur noch bei Neuem.
- **Verdeckt ruht das Zeichnen von selbst,** denn der Browser ruft dann `requestAnimationFrame` nicht auf. Fehlt mehr als eine Sekunde, stehen alle gleich am Ziel, statt den Weg nachzuholen.

## Folgen

- Gemessen mit Chromium ohne Grafikkarte, 1920 × 1080, 25 Sekunden Vorführung, Rechnen und Rastern zusammen: im Mittel 4 ms (hell) und 3 ms (dunkel). 95 % und 99 % der Bilder bleiben unter 8 ms. Das erste
  braucht rund 60 ms, das langsamste danach rund 20 ms.
- Wer einer Lage etwas Sichtbares hinzufügt, muss es in ihren Schlüssel aufnehmen, sonst bleibt das alte Bild stehen. Dazu gehört auch ihre Stelle im Raum. Ob es stimmt, prüft
  `tests/acceptance/test_drawing.py`: Das laufend geflickte Bild muss aussehen wie ein ganz neu gezeichnetes.
- Eine neue Tätigkeit braucht einen Eintrag in `goals.mjs` und eine Haltung in `motions.mjs`, ein neuer Platz einen Weg im Grundriss.
- Gänge mit Nachricht nutzen dieselben Wege und gehen dem Ziel aus dem Stand vor (ADR 0015).
