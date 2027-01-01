# ADR 0028: Der Tagesverlauf liest, was das Büro mitgeschrieben hat

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Der Nutzer will nach einer Pause in einer Minute wissen, was geschah, und Tage zurückblättern. Zustände, Last und Nachrichten-Anfänge standen schon in `verlauf.db` (ADR 0011). Commits stehen in Git, aber wer sie machte, weiß nur das
laufende Büro. Wann eine Aufgabe fertig, eine Frage gestellt oder eine Warnung ausgesprochen wurde, steht nirgends: Die Dateien nennen nur, was jetzt gilt.

## Entscheidung

- **Marken in `verlauf.db`:** Commits, Zusammenfassungen, Meetings, Fertiges, Fragen und Warnungen, je mit Zeit, Person und Titel. Das weicht von „Was in Git steht, kommt immer von dort“ ab, weil ein Bild vom Tag auch dann stimmen soll, wenn
  Branch, Worktree oder Person inzwischen weg sind. Gezählt wird weiter nur aus den Quellen.
- **Der Stand nennt alles mit jedem Blick wieder, ein Schlüssel erkennt es:** bei Commits Zeit und Titel (ein übernommener steht in zwei Branches), bei Aufgaben Nummer oder Titel, bei Fragen der Text, bei Warnungen ihre Kennung ([ADR 0023](0023-warnungen.md)). Die Zeit des
  ersten Mals bleibt, der Titel darf sich bessern. Nur das Ereignis `fertig` setzt Zeit und Person neu: Wieder geöffnet und wieder fertig zählt noch einmal.
- **Eine Warnung steht so in der Datei, wie der Nutzer sie las,** in der Sprache, die da galt, nicht als Schlüssel des Katalogs ([ADR 0024](0024-zwei-sprachen.md)). So ist sie auch nach einem Update noch lesbar, das den Satz ändert oder
  entfernt. Wechselt er danach die Sprache, bleibt Vergangenes, wie es war.
- **Die erste bekannte Person bleibt,** eine fehlende darf dazukommen. Nach einem Neustart kennt das Büro nur, wer jetzt da ist (ADR 0012): Ein Commit vom Vormittag gehörte sonst am Nachmittag niemandem mehr oder dem, der
  inzwischen in dem Worktree arbeitet. Die Regel steht in `Mark.seen_again` und noch einmal in der Datei, denn nur sie weiß nach einem Neustart, was galt.
- **Scheitert das Speichern an der Datei, warten Marken und Nachrichten auf die nächste Minute.** Sonst fehlten sie für immer oder kämen Stunden später mit falscher Zeit. Ein halbes Emoji ließe jeden Versuch scheitern,
  darum bessert die Datei Texte beim Schreiben aus.
- **Fertiges und Fragen werden nie gelöscht.** Nur am fehlenden Schlüssel erkennt der erste Blick nach einer Pause, was neu ist, auch wenn das Programm derweil zu war. Es sind kurze Titel, wenige am Tag.
- **Lücken sind Daten:** `aufgezeichnet` kommt aus Zuständen und Minuten der Last, denn das Büro läuft auch ohne eine einzige Sitzung. Bis zwei Minuten gilt als Neustart, nicht als Lücke.
- **Vor dem Lesen schreibt das Büro die angefangene Minute auf.** So gibt es nur einen Weg zu lesen, aus der Datei, und der Verlauf von heute endet jetzt.
- **Wann der Nutzer weg war, weiß die Seite** (`Presence` in `absence.mjs`): Sie merkt sich im Browser die Zeit des letzten Stands, den er sehen konnte. Verglichen wird nur beim Zurückkommen und nur mit Zeiten des Servers. Die Uhr des Browsers sagt allein,
  ob die Seite stillstand, weil der PC schlief. Bis „Verstanden“ bleibt der gemerkte Zeitpunkt stehen.
- **Die Achse rechnet mit der Uhrzeit im Text** der Antwort, nie in die Zeitzone des Browsers um. Wird die Uhr zurückgestellt, liegt die doppelte Stunde übereinander.
- **Eine Nachricht ganz kommt aus dem Protokoll, nicht aus der Datei** (TB-75). `verlauf.db` behält nur die Anfänge ([ADR 0011](0011-verlauf-und-zahlen.md)). Beim Aufklappen sucht das Büro die Stelle durch Halbieren nach der Zeit
  (`transcript_moments.py`): Zeilen werden nur angehängt, stehen also nach der Zeit geordnet. Bei 700 MB sind das etwa 14 Blicke, danach liest es von einer Minute vor bis zehn Minuten nach der gesuchten Zeit, zusammen höchstens 32 MB je Sitzung.
  Erkannt wird sie an ihrem Anfang, bei gleichen Anfängen an der näheren Zeit. Eine Stelle im Protokoll mitzuschreiben, hätte die Datei geändert und ältere Nachrichten trotzdem nicht gefunden.
- **Die Kennung einer Nachricht enthält ihre Zeit** und einen Hash. So findet die Datei sie ohne neue Spalte. In welchen Protokollen gesucht wird, sagt `personen.json`: Aus einer Anfrage wird nie ein Pfad.
- **Die Vorführung rechnet ihre Tage aus dem Drehbuch,** mit denselben Regeln für Marken, und speichert nichts. Sie sieht nur auf die Sekunden, in denen sich etwas ändert (`Day.changes`), denn ein Blick kostet
  gut 2 ms und drei Tage haben hunderte Sekunden. Kommt etwas Neues in den Verlauf, gehört es auch dort hinein; ein Test vergleicht mit dem Blick auf jede Sekunde.

## Folgen

- `PRAGMA user_version` ist 2. Alte Dateien bekommen beim ersten Schreiben die Tabelle dazu, alles andere bleibt. Das geschieht in einer Transaktion: Bricht es ab, bleibt Version 1, und der nächste Start holt es nach.
- Commits eines vergangenen Tages fehlen, wenn das Büro nach ihnen an diesem Tag nicht mehr lief: Der Stand nennt nur die von heute.
- Eine Zusammenfassung hat nur eine Marke, wenn das Büro sah, wie die Zahl um eins stieg. War es zu, weiß niemand, wann es geschah.
- Löscht Claude Code ein Protokoll, bleibt von seinen Nachrichten der Anfang.
- Kurze Nachrichten lassen sich nicht aufklappen: Alle Worte stehen da, aber in einer Zeile, denn mehr ist nicht gespeichert.
- Die Suche findet in Nachrichten nur, was in den ersten 140 Zeichen steht.
- Wird der Text einer Frage umformuliert, gilt sie als neu.
- Hat das Büro ein Board, kommen Fertiges und Fragen von dort ([ADR 0038](0038-board-ansicht.md)). Karten zählen eigene Nummern und haben eigene Schlüssel (`board 12`): Karte 12 ist nicht die Aufgabe 12 von früher.
