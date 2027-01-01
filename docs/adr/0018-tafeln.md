# ADR 0018: Was an den Tafeln hängt, sind eigene Lagen mit eigener Logik

- Status: angenommen
- Datum: 2026-12-28

## Kontext

An Aufgabenwand und schwarzem Brett hängen bis zu hundert Karten und Zettel, die wandern und die jemand aufhängt. Bisher gehörten sie zum Hintergrund: Jede Änderung hätte den ganzen Raum neu gezeichnet,
eine wandernde Karte also sechzigmal in der Sekunde. Und im Raum ist eine Karte rund zwanzig Punkte breit, Text darauf wäre nicht zu lesen.

## Entscheidung

- **Welcher Zettel wo hängt, ist reine Logik** (`static/room/pinned.mjs`): aus dem Stand und der Zeit, ohne Canvas. Je voller eine Spalte, desto feiner ihr Raster.
- **Jede Tafel ist ein Ding mit einer Lage** (ADR 0010). Der Hintergrund kennt nur noch die leeren Tafeln. Eine wandernde Karte zeichnet nur ihre Tafel neu.
- **Aufhängen ist ein Gang in derselben Schlange** wie der zu einem Kollegen (ADR 0015), mit einem Platz vor dem Brett als Ziel. Solange jemand den Zettel trägt, hängt er nicht. Fällt der Gang aus
  irgendeinem Grund weg, trägt ihn niemand mehr, und er hängt: Es kann keiner verloren gehen.
- **Neu ist, was die Zahl der Zettel erhöht.** Zettel haben keine Nummer; ein verbessertes Wort sähe sonst wie ein neuer aus. Tauchen die Team-Dateien erst auf, hängt alles schon.
- **Der Server sagt, wer gemeint ist** (`person` bei Aufgaben und Zetteln), mit derselben Regel, nach der er Aufgaben den Personen zuordnet (`domain/responsible.py`). Der Browser vergleicht keine Rollennamen.
- **Lesen kann man in der großen Ansicht** (`panels/boards.mjs`), HTML über dem Raum wie die Ansicht „Last“. Es ist immer höchstens eine offen, eine andere löst sie ab. Worte und Reihenfolge stehen getrennt
  davon in `team.mjs`.

## Folgen

- Alles daran ist ohne Browser prüfbar: `pinned.test.mjs`, `errands.test.mjs`, `team.test.mjs`. Der Bildvergleich der Abnahme lässt auch einen Zettel aufhängen und eine Karte wandern.
- Im Raum hängen höchstens 24 Karten je Spalte und 40 Zettel. Groß stehen alle da.
- Zwei Zettel mit gleichem Datum, Verfasser und Text unterscheidet nur ihre Reihenfolge.
- Vor dem Gebäude (ADR 0017) zeigt `A` die Aufgaben des Büros, in dem der Nutzer zuletzt war. Darum steht der Name des Büros neben der Überschrift.
- Eine weitere Ansicht über dem Raum braucht ein Element mit der Klasse `view` und einen Eintrag in `views` (`app.mjs`).
