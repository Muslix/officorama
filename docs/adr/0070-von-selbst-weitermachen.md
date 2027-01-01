# ADR 0070: Von selbst weitermachen, und Übergaben nur noch am Board

- Status: angenommen
- Datum: 2026-12-30
- Ergänzt durch: [ADR 0072](0072-uebergaben-nur-am-board.md) (`UEBERGABE.md` gilt nirgends mehr)
- Geändert am 2026-12-31: Karten gehen auch mit eigenem Auftrag und ohne Übergabe mit, und was hängen blieb, ist zu sehen (TB-174). Eine Übergabe der Rolle überholt nur eine Karte, die sie danach nahm (TB-139)

## Kontext

Wer startete, fand mit dem Einstieg ([ADR 0040](0040-einstieg.md)) die letzte Übergabe seiner Rolle und wartete trotzdem auf eine Nachricht. Bei sieben Rollen waren das jeden Morgen sieben gleiche Nachrichten. Und die Nachricht nach dem Umstellen
([ADR 0047](0047-umstellen.md)) sagte, Übergaben blieben in `UEBERGABE.md`, während jeder Einstieg das Board nannte: Manche standen hier, manche dort, und das Meeting las nur die Dateien.

**Was immer gilt:** Nichts startet ohne einen Klick des Nutzers. Kein Text geht verloren, und keine Datei im Projekt ändert das Büro. Keine Karte hat zwei Besitzer, und wer noch da ist, verliert keine.

## Entscheidung

- **Hat die Rolle eine Übergabe am Board, schickt der Start den Auftrag mit, den es beim Ablösen schon gibt** (`to_session.first_task`). Er geht auf demselben Weg wie ein eigener erster Auftrag, also genau einmal je Start. Welche Übergabe gilt, sagt `left_by`:
  die neueste an einer Karte in Arbeit, deren Inhaber die Rolle hat und nicht da ist, oder die neueste der Rolle ohne Karte. Die ohne Karte ist überholt, sobald die Rolle danach eine Karte nahm oder vom Nutzer bekam und an ihr übergab: Ist diese fertig, wartet die Rolle auf den Nutzer, statt mit alter Arbeit zu beginnen. Wer die Karte beim Schreiben schon hatte und an ihr danach nur berichtigt ([ADR 0040](0040-einstieg.md)), überholt sie nicht. Gehen Karten mit, zählt nur eine Übergabe an ihnen, denn die zeigt der Einstieg.
- **Die Karten gehen immer mit, der Auftrag nur, wenn er fehlt.** Alle Karten in Arbeit, deren Inhaber die Rolle hat und nicht da ist, gehören der ersten Sitzung, die mit der Rolle startet, auch ohne Übergabe und auch mit eigenem Auftrag. Vorher blieben sie dann bei der Sitzung von gestern: Die neue durfte ihre Arbeit nicht abgeben,
  und das Büro hielt sie für frei und stellte ihr die nächste zu. Der eigene Auftrag bleibt Wort für Wort, die Karte nennt der Einstieg.
- **Was trotzdem hängen bleibt, sieht der Nutzer am Board** (Schalter aus, eine Rolle erst später vergeben, eine zweite Sitzung ging): `orphans_of` leitet es bei jedem Blick neu ab, gemerkt wird nichts. Der Knopf „An … geben“ ist derselbe Schritt am Board wie beim Ablösen, für genau diese Karte.
  Von selbst gibt das Büro sie niemandem, der schon arbeitet: Ob seine Aufgabe jetzt wartet, weiß nur der Nutzer. Solange sie offen ist, stellt es der Rolle auch nichts Neues zu ([ADR 0050](0050-aufgaben-zustellen.md)), sonst sammelten sich halbe Karten an.
- **Wer auf den Nutzer wartet:** Rollen ohne Übergabe, der Prüfer ([ADR 0064](0064-wer-prueft-und-wer-zurueckholt.md)), Gäste, eine zweite Sitzung neben einer mit derselben Rolle, und wer im Startdialog ausdrücklich ein altes Gespräch fortsetzt oder zurückgeholt wird: Dort hat der
  Nutzer etwas Bestimmtes vor. Bis auf die ohne Übergabe bekommen sie auch keine Karten. In einem Team ist „letztes Gespräch fortsetzen“ dagegen nur eine Art zu beginnen, dort geht es von selbst weiter.
- **Je Büro ein Schalter** (`macht_weiter`), ab Werk an. Vor dem Start steht unter „Team starten“ bei jeder Rolle, womit sie beginnt. Seite und Start fragen dieselbe Funktion (`Continuing`).
- **Übergaben stehen am Board.** Nachrichten, Ablauf und Vorlagen sagen jetzt dasselbe. Die Nachricht zum Umstellen nennt der Leitung auch die Stellen in `ABLAUF.md`.
- **Was nur in der Datei steht, nimmt die Rolle selbst mit.** Das Büro sieht, dass am Board keine Übergabe der Rolle steht, in ihrer Datei aber eine, und legt eine Nachricht an sie bereit: Kurzfassung als Übergabe, Karten ergänzen, Stolperfallen ins Wissen. Der Nutzer schickt sie ab. Selbst kürzen
  oder verteilen kann das Büro nicht: Was davon noch gilt, weiß nur die Rolle. Eine Datei, die noch so dasteht, wie das Büro sie anlegte, zählt nicht.
- **Das Meeting liest vom Board,** was die Rollen mit `aufgefallen` und der Art `ablauf` meldeten ([ADR 0057](0057-beitraege.md)), statt des Abschnitts „Rückblick“ in `UEBERGABE.md`. Es zählt, was seit dem Tag der Runde davor kam und bei Beginn noch offen war. Wer in dieser Zeit übergab und nichts meldete, hat
  „nichts Neues“. Die Leitung liest dieselbe Liste mit `aufgefallen` ohne `punkte`, sonst schriebe sie den Rückblick ohne sie. Ein eigenes Werkzeug hätte jede Sitzung Tokens gekostet ([ADR 0033](0033-board-fuer-sitzungen.md)).
- **`docs/*/UEBERGABE.md` ist keine gemeinsame Datei mehr** ([ADR 0030](0030-ueberschneidungen.md)): Niemand ändert sie noch ständig.

Verworfen: Das Büro liest die Datei und schreibt die Übergabe selbst ans Board. Es müsste kürzen, und niemand merkte, was fehlt.

Verworfen: Karten dem Auftrag nach zuordnen, nur mitgeben, wenn er dazu passt. Das Büro müsste raten, und was es falsch rät, hängt wieder an niemandem.

## Wenn etwas dazwischenkommt

| | Was geschieht |
| --- | --- |
| Zweimal gestartet | Der zweite Klick sieht den ersten und fragt nach. Wer dann trotzdem startet, bekommt weder Karten noch Auftrag, sonst arbeiteten zwei an derselben Karte. Der zweite Klick auf „An … geben“ ändert nichts und schickt nichts. |
| Vertauschte Reihenfolge | Es gilt, was beim Start am Board steht, nicht was die Seite vorher zeigte. Kommt die Übergabe erst danach, wartet die Sitzung auf den Nutzer. Kommt die alte Sitzung zurück, behält die neue die Karte, und die alte erfährt beim Abgeben, dass sie ihr nicht mehr gehört. |
| Zwei zugleich | Beide Starts gehen durch dieselbe Sperre. Nur einer bekommt Karten und Auftrag. „An … geben“ prüft im selben Schritt am Board, ob die Karte noch dort liegt, wo der Nutzer sie sah. |
| Abbruch in der Mitte | Auftrag und Brief gehören zum Start. Nach einem Neustart des Büros geht keiner ein zweites Mal hinaus, und wer noch nicht dran war, startet nicht von selbst. Endet das Büro, als die Karten schon weitergegeben waren und noch kein Fenster offen, gehören sie jemandem, der nie kam. Damit sind sie verwaist, und der nächste Start mit der Rolle bekommt sie. |
| Das Board ist nicht zu lesen | Die Sitzung startet trotzdem und wartet auf den Nutzer. Lässt es sich lesen und nicht schreiben, startet niemand, und jede Karte bleibt, wo sie war. Das Meeting wartet, bis es wieder geht. So lange gilt die Runde davor, auch für den Feierabend: Er wartet mit, bis seine Zeit für das Meeting um ist. |

## Folgen

- Vom Tag der Runde davor kennt das Büro nur das Datum. Was am selben Tag vor ihr gemeldet und nicht geschlossen wurde, kann im nächsten Meeting noch einmal vorkommen.
- Schließen kann Beiträge der Nutzer, und wer das Meeting leitet ([ADR 0077](0077-meeting-mit-moderator.md)).
