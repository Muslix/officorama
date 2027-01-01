# ADR 0051: Über Ideen entscheidet der Nutzer

- Status: angenommen
- Datum: 2026-12-29
- Ergänzt durch: [ADR 0064](0064-wer-prueft-und-wer-zurueckholt.md) (was die Leitung selbst zurückstellte, plant sie auch wieder ein und ist keine neue Idee)

## Kontext

Sitzungen legen Karten unter „Ideen“ an. Der Nutzer will sie zügig durchgehen, und was er nicht will, soll nicht wiederkommen. Bisher konnte auch die Leitung eine Idee einplanen, und bald nimmt sich jeder die nächste Aufgabe von selbst: Dann liefe
eine Idee los, die er nie gesehen hat.

## Entscheidung

- **Aus einer Idee macht nur der Nutzer eine Aufgabe.** Die Regel steht im Kern (`rules.py`) und gilt damit für die Seite, jedes Werkzeug und alles, was Aufgaben von selbst verteilt: Das liest nur „Als Nächstes“. Die Leitung legt neue Aufgaben weiter direkt dort an, denn das ist ihr Auftrag.
  Eine zweite Karte mit dem Titel einer Idee nimmt der Kern auch von ihr nicht an.
- **Die Entscheidung steht an der Karte** (`verdict`), nicht nur im Verlauf: nichts, „Später“ oder „Nein“. „Neu“ ist, was keine hat. So kostet die Zahl neuer Ideen kein Lesen des Verlaufs, und „ausgeblendet“ heißt nicht mehr ungewollt auch „abgelehnt“.
  Den Grund hält der Verlauf wie jede Bemerkung.
- **Entscheiden ist wiederholbar.** Die Seite nennt, was gelten soll, nicht einen Schritt. Kommt dieselbe Entscheidung zweimal an, geschieht sie einmal, und die Leitung bekommt eine Nachricht. Zurücknehmen ist dieselbe Anfrage mit dem, was vorher galt.
- **Erst das Board, dann der Brief.** Bricht das Programm dazwischen ab, liegt die Karte unverteilt unter „Als Nächstes“, und die Leitung findet sie bei `aufgaben`. Umgekehrt arbeitete sie an etwas, das nicht gilt.
- **Dieselbe Idee erkennt das Büro am Titel,** ohne Groß und Klein, Leerzeichen und Satzzeichen. Ob zwei Sätze dasselbe meinen, kann nur die Sitzung beurteilen: Darum liest sie die abgelehnten Titel vorher, bei den Ideen am Board und als Rolle „Ideen“ im Einstieg. Fertiges darf
  wiederkommen, etwa was man jeden Monat tut.
- **Nutzen, Aufwand und erster Schritt sind Texte der Karte** mit derselben Fassung wie die anderen. `vorschlagen` kennt sie, `anlegen` nicht: Die Werkzeuge der Leitung sind so lang, wie sie sein dürfen ([ADR 0033](0033-board-fuer-sitzungen.md)), und sie legt meist Aufgaben an.

## Folgen

- Ideen von früher zählen nach dem Update als neu. Wer viele hat, geht sie einmal durch.
- Zieht der Nutzer eine Idee am Board nach „Als Nächstes“, ist sie ebenso eine Aufgabe, aber die Leitung bekommt keine Nachricht: Dort verteilt er oft selbst.
- Welcher Brief zu welcher Karte ging, weiß das Büro nur, bis es endet. Danach schreibt es beim Zurücknehmen einen zweiten, statt den ersten zurückzuziehen.
- Eine Sitzung, die schon lief, kennt die neuen Angaben erst nach dem nächsten Start. Ohne sie geht es auch.
