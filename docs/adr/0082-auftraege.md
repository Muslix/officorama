# ADR 0082: Der Nutzer gibt mehrere Wünsche in einem Text in Auftrag, und die Leitung macht daraus Karten

- Status: angenommen
- Datum: 2026-12-31
- Ergänzt: [ADR 0026](0026-board.md) (das Board), [ADR 0033](0033-board-fuer-sitzungen.md) (eine Angabe mehr an drei Werkzeugen), [ADR 0051](0051-ideen-entscheiden.md) (die Leitung erfährt es ebenso)

## Kontext

Wer mehrere Dinge auf einmal will, legt heute Karte für Karte an oder schreibt der Leitung eine Nachricht. In der Nachricht ist danach nicht mehr zu sehen, was daraus wurde, und beim Anlegen muss der Nutzer selbst aufteilen.

**Was immer gilt:** Kein Auftrag geht verloren, auch ohne Leitung. Sein Stand stimmt immer mit den Karten überein. Es startet keine Sitzung.

## Entscheidung

- **Ein Auftrag ist ein eigener Eintrag am Board** (Tabelle `commission`), keine Karte: Niemand nimmt, prüft oder verteilt ihn. Jede Karte weiß, aus welchem sie kommt.
- **Der Stand wird gelesen, nicht gespeichert.** Er folgt aus den Karten und den offenen Fragen und kann nicht veralten.
- **Nur eines meldet die Leitung ausdrücklich:** dass jeder Wunsch eine Karte hat, und welcher welche. An den Karten ist das nicht zu sehen. Hört sie nach der ersten auf, erführe die nächste sonst nichts mehr davon, und mit dieser einen Karte wäre alles fertig. Vorher ist kein Auftrag fertig.
- **Eine Idee, die es schon gab,** gibt der Nutzer am Auftrag frei, auch eine, zu der er schon „Später“ sagte. Die Leitung fragt nicht extra.
- **Eigene Nummern,** wie bei den Beiträgen. „Wartet auf 12“ meint weiter immer eine Karte oder Frage.
- **Karten daraus kommen gleich unter „Als Nächstes“.** Der Nutzer hat sie verlangt, ein zweites Ja wäre doppelt. Ist sich die Leitung bei einer unsicher, legt sie sie mit `spalte: ideen` an oder fragt, und der Auftrag wartet sichtbar auf ihn.
- **Der Text ändert sich nie.** Was dazukommt, ist ein neuer Auftrag. Sonst passte er nicht mehr zu den Karten, die schon daraus wurden.
- **Die Nachricht ist nur der schnelle Weg.** Verlässlich ist das Board: Bis er aufgeteilt ist, steht der Auftrag im Einstieg und in `aufgaben` der Leitung.
- **Eine Angabe `auftrag` statt eines neuen Werkzeugs,** in `aufgaben`, `anlegen` und `ordnen`, dazu `aufgeteilt` in `melden`. Ein Werkzeug kostet schon leer 50 Tokens.

| Fall | Was geschieht |
| --- | --- |
| Zurückgezogen, bevor die Leitung die Nachricht las | Das Büro nimmt sie zurück, und sie erfährt nie davon. |
| Zurückgezogen, danach | Sie bekommt eine zweite: keine Karten daraus machen. Legt sie trotzdem eine an, sagt das Board nein. |
| Alle seine Karten ausgeblendet oder abgelehnt | Er ist fertig, sobald die Leitung ihn aufgeteilt gemeldet hat. |
| Halb aufgeteilt, und der Nutzer will ihn nicht mehr | Er blendet die Karten daraus aus und zieht ihn zurück. |
| Ein Wunsch darin war früher schon abgelehnt | Die Leitung darf ihn anlegen: Der Nutzer hat ihn danach selbst verlangt. |
| Er lehnt eine Idee aus dem Auftrag ab oder blendet eine Karte daraus aus | Dabei bleibt es. Unter demselben Titel lässt sich Abgelehntes nicht noch einmal anlegen, und die Leitung liest am Auftrag, was er nicht will. |
| Eine fertige Karte geht wieder auf | Er läuft wieder. |
| Eine Karte kommt zu einem anderen Auftrag, oder eine Sicherung blendet sie aus | Die Meldung der Leitung gilt nicht mehr, und er steht wieder bei ihr. Blendet der Nutzer sie selbst aus, bleibt es dabei: Er will sie nicht. |
| Sicherung zurückgeholt | Was am Board steht, bleibt. Fehlende kommen dazu, mit der nächsten Nummer, wenn ihre vergeben ist. |

Verworfen: eine Karte mit Unterkarten (sie stünde in einer Spalte, die nichts über sie sagt), den Text im Büro selbst zu zerlegen (dafür müsste es ein Modell fragen) und Haken je Wunsch im Text (sie müsste jemand pflegen).

## Folgen

- Ob die Meldung der Leitung stimmt, prüft das Büro nicht. Text, Karten und Meldung stehen deshalb aufgeklappt beieinander.
- Die Beschreibungen der Werkzeuge sind nach Zeichen hochgerechnet 2.396 Tokens lang für die Leitung, ihr Ziel steigt auf 2.400, und 1.995 für die anderen, dort bleibt es bei 2.000.
- Wird die Leitung einmal nur noch zu festen Anlässen geweckt, gehört ein neuer Auftrag dazu.
