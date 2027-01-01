# ADR 0022: Das Meeting spielt die Seite vor, der Server sagt nur, dass es beginnt

- Status: angenommen
- Datum: 2026-12-28
- Ergänzt durch: [ADR 0077](0077-meeting-mit-moderator.md): Was vorgespielt wird, steht am Board und nicht mehr in `RUECKBLICK.md`. Seit [ADR 0086](0086-team-ohne-dateien.md) löst eine neue Runde in der Datei auch nichts mehr aus.

## Kontext

Der Rückblick steht fertig in den Team-Dateien. Der Nutzer soll ihn als kurze Besprechung sehen, mit Pause, Überspringen und Wiederholen. Derweil arbeiten die Sitzungen weiter: Stand, Nachrichten und Kommen
und Gehen richten sich nicht nach dem Meeting. Und wer schon an der nächsten Übergabe schreibt, ändert dieselbe Datei, aus der sein Satz für dieses Meeting kam.

## Entscheidung

- **Der Server meldet nur den Beginn** (`meeting_beginnt`), wenn in `RUECKBLICK.md` eine höhere Nummer steht als alle bisher. Ein `meeting_endet` gibt es nicht: Wie lange es dauert, ob es pausiert oder
  übersprungen wird, entscheidet sich auf der Seite.
- **Eine Runde gilt erst, wenn sie fertig dasteht:** mit ihrer Änderung, die meist zuletzt kommt, oder wenn sich die Datei fünf Minuten nicht mehr geändert hat. Bis dahin steht im Stand die Runde davor, und
  nichts wird festgehalten. Hat dann noch niemand etwas zu sagen, zeigt das Büro die neue Runde schon, das Meeting wartet aber weiter: Es wird je Runde nur einmal gemeldet.
- **Die Sätze gelten ab dem Beginn.** `TeamFollower` hält je Runde fest, was dann in `PRUEFUNG.md` und `ABLAUF.md` und am Board steht ([ADR 0072](0072-uebergaben-nur-am-board.md)), auch dass es eine Datei davon noch nicht gibt: Was danach dazukommt, gehört
  ins nächste Meeting. Ein verspätetes Urteil holt es nicht nach, dort ist die nächste Änderung dran; es steht nur in `PRUEFUNG.md`. Was beim Beginn gerade nicht zu lesen ist, gilt ab dem ersten Mal, wo es
  das wieder ist. Die Runde selbst gilt auch danach, wie sie in `RUECKBLICK.md` dasteht: Wird die Änderung verbessert oder erst nach der Frist ergänzt, sagt die Karte am Brett dasselbe. Alles steht nur im
  Speicher.
- **Das Meeting liegt über Zielen und Gängen**, wie die Gänge über den Zielen (ADR 0015): `static/room/meeting.mjs` sagt je Person Hocker und Haltung, reine Logik ohne Uhr. Der Stand läuft darunter weiter.
  Endet es, gehen alle dorthin, wo sie dann hingehören. Gänge ruhen so lange und bleiben in ihrer Schlange.
- **Die beschlossene Änderung ist ein Zettel wie jeder andere** (ADR 0018) mit eigener Kennung je Runde. Solange das Meeting läuft, gilt sie als getragen und hängt nicht. Danach hängt die Leitung sie auf.
- **Der Server sagt auch hier, wer gemeint ist** (`person` je Beitrag).

## Folgen

- Alles ist ohne Browser prüfbar (`meeting.test.mjs`, `minutes.test.mjs`). Die Abnahme stellt die Uhr der Seite weiter und sieht das ganze Meeting in wenigen Sekunden.
- Zwei offene Fenster spielen es unabhängig voneinander. Wer die Seite während des Meetings neu lädt, sieht es nicht weiter, kann es aber noch einmal ansehen.
- Kommt eine Runde dazu, während das Programm nicht läuft, beginnt kein Meeting. Oben steht sie trotzdem zum Ansehen bereit.
- Beginnt ein zweites Meeting während des ersten, löst es das erste ab.
