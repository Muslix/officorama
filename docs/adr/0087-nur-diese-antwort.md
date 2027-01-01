# ADR 0087: Eine Karte kann auf eine bestimmte Antwort warten

- Status: angenommen
- Datum: 2026-12-31
- Ergänzt: [ADR 0033](0033-board-fuer-sitzungen.md) (die Angabe `braucht`), [ADR 0050](0050-aufgaben-zustellen.md) (was von selbst zugestellt wird), [ADR 0071](0071-antworten-zustellen.md) (eine geänderte Antwort)

## Kontext

Eine Karte, die eine Frage braucht, wurde mit jeder Antwort frei. „Sollen wir die Endfassung ausgeben?“, „Nein“, und schon nahm jemand die Karte „Endfassung ausgeben“. Von selbst zugestellt, merkte es niemand.

**Was immer gilt:** Vorhandene Karten verhalten sich wie vorher. Freier Text gibt nie frei. Keine Karte bleibt gesperrt, ohne dass der Grund dasteht, und niemandem wird eine Karte weggenommen.

## Entscheidung

- **Neben `needs` steht `only_if`:** je Frage die Antworten, die freigeben, auch mehrere. Ohne Eintrag gilt jede wie bisher. In der Schnittstelle heißt es `nur_bei`, die Werkzeuge der Sitzungen schreiben es in `braucht` dazu: `"12: Ja"`.
- **Eine Stelle entscheidet.** Nehmen von Hand, Werkzeuge, von selbst zustellen, frisch weitermachen und Einstieg fragen alle weiter `waits_for`, und das fragt `gate_of`. Den Grund nennt überall derselbe Satz.
- **Es zählt nur, was zur Wahl stand.** Wer dieselben Worte selbst tippt, hat sie gewählt. „Ja, mach das“ ist freier Text, auch wenn jede Antwort angehakt ist: Ob das Zustimmung ist, entscheidet kein Programm.
- **Ausgeblendet hält weiter,** solange die Antwort nicht freigibt. Ohne Bedingung wartet auf Ausgeblendetes niemand, hier machte sonst den Weg frei, wer seine eigene Frage zurückzieht.
- **Lockern dürfen nur Leitung und Nutzer,** wie beim Wegnehmen einer Voraussetzung. Strenger machen darf jeder. Nennt die Leitung die Frage in `ordnen` ohne Antwort, bleibt die Bedingung: Aus Vergessen wird keine Freigabe.
- **Arbeitet schon jemand daran, behält er die Karte.** Er bekommt eine Nachricht, die ihn weckt, denn jeder weitere Schritt könnte umsonst sein. Meist folgt sie aus einem Klick des Nutzers. Trägt die Leitung erst jetzt eine Bedingung ein, der seine Antwort nicht genügt, kommt sie genauso. Darum sagt sie, was gilt, und nicht, wer es änderte. **„Wieder freigegeben“ gilt der ganzen Karte:** Er erfährt es erst, wenn sie auf nichts mehr wartet, egal ob der Nutzer seine Antwort änderte oder jemand die Bedingung oder die Voraussetzung wegnahm. Stimmt nur eine von zwei Antworten wieder, bleibt er angehalten und hört nichts. Was er schon weiß, steht im Verlauf der Karte (`freigabe_weg`, `freigabe_da`) und übersteht so den Neustart. Kann das Büro ihm nicht schreiben, steht es an der Karte, in `aufgaben` und im Einstieg.

| Fall | Was geschieht |
| --- | --- |
| Zweimal dieselbe Antwort | Nichts Neues, eine Nachricht. |
| „Ja“, „Nein“, „Ja“, ehe die Nachricht hinausging | Keine. Es zählt, was jetzt gilt und was er zuletzt erfuhr. |
| Geantwortet, während jemand sie nimmt | SQLite reiht beides. Kommt das „Nein“ zuerst, wird das Nehmen abgelehnt, sonst bekommt er die Nachricht. |
| Zugestellt, noch nicht genommen, dann „Nein“ | Das Nehmen wird mit dem Grund abgelehnt. |
| Die Antwort ändert sich zwischen Nachricht und Eintrag | Eingetragen wird, was hinausging, mit seiner Zeit. In derselben Runde folgt, was jetzt gilt. |
| Ende zwischen Nachricht und Eintrag | Nach dem Neustart kommt sie noch einmal: lieber zweimal als gar nicht. |
| Abbruch beim Umbau der Datei | SQLite nimmt alles zurück, davor entsteht eine Sicherung ([ADR 0034](0034-sicherung.md)). Die Spalte hat eine Voreinstellung, alte Karten haben keine Bedingung. |
| Sicherung zurückgeholt | Die Bedingung kommt mit der Karte. Was jemand zuletzt erfuhr, entscheidet die Zeit der Einträge, nicht ihre Reihenfolge in der Datei. Ist die Nummer inzwischen keine Frage mehr, bleibt die Karte gesperrt und sagt es. |

Verworfen: die empfohlene Antwort als Freigabe zu nehmen (empfohlen ist manchmal das „Nein“), eine Karte je Antwort von selbst anzulegen und dem Haltenden die Karte abzunehmen (seine Arbeit läge ohne Besitzer da).

## Folgen

- Wer eine Freigabe braucht, stellt eine Frage mit Antworten und nennt die, die freigibt.
- Eine Frage ohne Antworten zur Wahl kann nichts bedingt freigeben. Eintragen lässt sich das nicht.
- Die Beschreibungen der Werkzeuge sind mit denen aus [ADR 0082](0082-auftraege.md) nach Zeichen hochgerechnet 2.397 Tokens (Leitung) und 2.023 (alle anderen) lang. Bei der Leitung bleibt es bei 2.400, für die anderen steigt das Ziel auf 2.050. Ohne ein Wort dazu wüssten sie nicht, dass sich eine Antwort nennen lässt, und anderes zu kürzen hieße, Angaben wegzunehmen, die laufende Sitzungen schon kennen. Der Prüfer trägt dieselben mit und dazu seine eigenen (ADR 0053), zusammen höchstens 7.060 statt 7.000 Zeichen.
