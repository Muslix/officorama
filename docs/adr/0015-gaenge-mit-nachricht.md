# ADR 0015: Gänge mit Nachricht liegen über dem Ziel aus dem Stand

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Wer jemandem schreibt, geht hin. Das dauert Sekunden, in denen sich alles ändern kann: Der Empfänger steht auf, schreibt selbst, oder eine Sitzung endet. Zwei, die einander gleichzeitig schreiben, stünden
an leeren Tischen und warteten ewig. Und der Gang darf nie etwas verzögern, was der Nutzer wissen muss.

## Entscheidung

- **Eine Schlange je Person über dem Ziel** (`errands.mjs`). Das Ziel aus dem Stand läuft darunter weiter. Fällt der Gang weg, stimmt der Rest von selbst, es gibt nichts wiederherzustellen. Titel, Karte
  und Leisten lesen nur den Stand.
- **Höchstens drei Gänge, den laufenden mitgezählt.** Kommt ein vierter, fällt der älteste wartende weg.
- **Niemand wartet im Kreis.** Wer losgehen will, sieht nach, ob der andere selbst schon auf ihn wartet, auch über Dritte. Dann bleibt er sitzen und empfängt erst. Wollen zwei zueinander, geht der mit der
  älteren Nachricht. Wer drei Besuche hintereinander gemacht hat und selbst Besuch erwartet, geht erst nach Hause.
- **Besuchsorte stehen im Grundriss** (`GUEST_PLACE`): je Platz einer daneben, auf der Seite, auf der niemand zum Stuhl muss. An einem Ort steht immer nur einer. Der Nächste bleibt so lange, wo er ist.
- **Zettel kommen aus dem Stand und aus dem Gang.** Aus dem Stand: Nachrichten an eine Person, die `weg` ist, seit sie ging. So liegen sie auch nach dem Neuladen da. Aus dem Gang: was jemand auf den leeren
  Tisch legt. Das kann älter sein als das Weggehen, wenn der Empfänger ging, während der andere noch unterwegs war. Beide haben dieselbe Kennung (Zeit, Absender, Empfänger, Text), zählen also nur einmal.
  Was gerade noch jemand hinträgt, liegt noch nicht da.
- **Das Symbol mit der Zahl kommt vom Server** (`/symbol/<zahl>.svg`). Im Browser gezeichnet wäre es ein `data:`-Bild, und das verbietet die Richtlinie aus ADR 0002.

## Folgen

- Alles daran ist ohne Browser prüfbar: `tests/browser/errands.test.mjs` spielt gleichzeitige Nachrichten, Rückstand und Abbrüche durch, dazu zehn Minuten mit Zufall. Am Ende muss jeder wieder an seinem Platz sein.
- Springt die Zeit (verdecktes Fenster) oder ist „Bewegung“ aus, gilt jeder Gang als im Augenblick des Schreibens erledigt: Wer da schon weg war, hat einen Zettel, wer noch da war, hat es gehört.
- Ein Zettel aus dem Gang, der älter ist als das Weggehen, fehlt nach dem Neuladen: Der Stand weiß nicht, ob die Nachricht noch ankam. In der Karte steht sie weiter.
- Ein neuer Platz braucht auch einen Besuchsort mit Weg.
- Schreibt der Nutzer, geht seine Figur „Du“ dieselben Wege mit derselben Schlange (ADR 0020).
