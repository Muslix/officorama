# ADR 0064: Die Leitung holt zurück, was sie zurückstellte, und der Prüfer bekommt keine Karten

- Status: angenommen
- Datum: 2026-12-29
- Ergänzt: [ADR 0050](0050-aufgaben-zustellen.md), [ADR 0051](0051-ideen-entscheiden.md)

## Kontext

Im echten Betrieb stellte die Leitung Karten zurück, die auf eine andere warten sollten, weil sie „Braucht“ an vorhandenen Karten nicht ändern konnte. Danach kam sie nicht mehr an sie heran: Seit [ADR 0051](0051-ideen-entscheiden.md) macht nur der Nutzer
aus einer Idee eine Aufgabe, und eine zurückgestellte zählte als neue. Fertige Karten des Testers gingen an den Prüfer, der zum Rückblick misst und an nichts mitgearbeitet haben soll. Und wer eine Karte zum Prüfen bekam, prüfte umsonst, wenn schon jemand anderes geurteilt hatte.

## Entscheidung

- **Wer zurückstellt, bestimmt, wer zurückholt.** Das steht an der Karte (`verdict`): „Später“, wenn es der Nutzer war, `zurueckgestellt`, wenn es die Leitung war. Nur Letzteres darf sie wieder einplanen, denn es war schon eine Aufgabe. Sagt der Nutzer danach „Später“ oder „Nein“,
  überschreibt das ihren Vermerk, und es bleibt bei ihm. Nimmt er seine Entscheidung zurück, gilt wieder der Vermerk der Leitung.
- **Zurückgestellt ist nicht neu.** „Neu“ ist weiter, was keinen Vermerk hat. Der Grund steht im Verlauf und an der Karte. Er darf fehlen: Laufende Sitzungen kennen die Angabe noch nicht.
- **„Braucht“ ändert die Leitung mit `ordnen`.** Es ersetzt die ganze Liste, eine leere löst alles, und es gelten dieselben Prüfungen wie beim Anlegen. Zusammen mit der Spalte gilt alles oder nichts: Zurückgeholt und verknüpft geht die Karte nie dazwischen hinaus.
- **Der Prüfer bekommt vom Büro keine Karte,** weder zum Bauen noch zum Prüfen, auch nicht über „Nächste Karte geben“ oder „Nach jeder Karte“. Das ist keine Einstellung. Selbst nehmen oder urteilen darf er: Schickt ihn der Nutzer, hindert ihn nichts.
- **Darum lässt sich auch keine Karte an ihn verteilen** (ergänzt am 2026-12-31). Sie läge sonst für immer unter „Als Nächstes“. Was immer gilt: Jede Karte dort, die auf nichts wartet, kann jemand zugestellt bekommen, oder die Leitung verteilt sie noch.
  Das Board lehnt „für Prüfer“ ab, auch als wiederkehrende Karte, und beim Lesen gilt eine solche von früher als nicht verteilt. Eine Umstellung der Datenbank reichte nicht: Auch eine Sicherung oder eine Sitzung mit einer älteren Fassung bringt sie wieder herein. Weil nichts mehr für ihn bestimmt ist, darf er eine Karte nehmen, die noch niemand verteilt hat.
- **Bei einer Person zählt ihre Rolle, nicht ihr Name** (ergänzt am 2026-12-31). Ein Prüfer kann „Kai“ heißen und „Prüfer (Hafen)“ inzwischen etwas anderes tun. Die Rolle kennt nur das Büro, darum entscheidet nicht das Board: Die Seite lehnt ab, das Übernehmen fragt nach der Rolle,
  und jede Runde des Zustellens nimmt zurück, was unter „Als Nächstes“ für einen Prüfer ist, auch wenn „Nächste Aufgabe von selbst“ aus ist. So gilt es nach jedem Rollenwechsel, für Karten von früher und aus einer Sicherung. Im Verlauf steht es als Tat des Büros. Ist die Karte gerade zugestellt, klärt sich erst das.
  Solange das Büro zu ist, bleibt sie am Board stehen; dem Prüfer nennen seine Werkzeuge sie auch dann nicht. Der Name zählt nur, wenn das Büro keine Rolle der Person kennt.
- **Wer mitprüft, wenn kein Tester kann,** wählt der Nutzer je Rolle. Gespeichert ist, wer es nicht tut (`prueft_nicht` bei `zustellen`): Eine neue Rolle prüft so ohne Zutun mit. Für den Tester gilt es nicht, und auch nicht für das, was schon bei der Leitung liegt.
- **Wer umsonst prüfen würde, erfährt es.** Dass jemand anderes geurteilt hat, folgt aus dem Verlauf wie alles beim Zustellen. Ungelesen zieht das Büro die Nachricht zurück, gelesen schreibt es einen Hinweis: Er weckt niemanden und kommt beim nächsten Schritt mit. Danach steht
  es im Verlauf, darum geschieht es einmal. Was über eine Stunde her ist, bleibt still. Sonst bekäme nach dem Update jemand Hinweise zu alten Karten.
- **Wer eine Karte prüft, rechnet dieselbe Regel aus, die sie zustellt** (`checkers`). Was an der Karte steht, kann davon nicht abweichen.

## Folgen

- Beim Update bekommt jede Karte, die zuletzt die Leitung zurückstellte, ihren Vermerk nachträglich aus dem Verlauf. Alles andere unter „Ideen“ bleibt, wie es war.
- Ist nur der Prüfer frei, bleibt eine Karte des Testers liegen, und an ihr steht, dass niemand da ist. Früher wäre sie zu ihm gegangen.
- Der Tester geht auch dann vor, wenn er arbeitet und andere frei sind. Die Karte sagt, dass sie auf ihn wartet.
- Die Werkzeuge der Leitung sind um etwa 70 Tokens länger, ihr Ziel steigt auf 2.100 ([ADR 0033](0033-board-fuer-sitzungen.md)).
- Endet das Programm zwischen Hinweis und Eintrag, kommt der Hinweis ein zweites Mal. Umgekehrt käme er vielleicht nie.
