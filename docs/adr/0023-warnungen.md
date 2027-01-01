# ADR 0023: Warnungen haben eine Kennung, und „hängt“ heißt selbst beobachtete Stille

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Der Nutzer soll merken, wenn eine Sitzung Zeit verliert, auch wenn er gerade das andere Büro ansieht (Spec 11). Eine Warnung, die zu oft kommt oder oft falsch ist, liest er bald nicht mehr. Gemessen wird alle
paar Sekunden, das Programm startet täglich neu, und der PC schläft zwischendurch. Lange Tests in Godot sind normal, dabei kommt oft eine halbe Stunde lang keine Zeile im Protokoll.

## Entscheidung

- **Die Kennung nennt die Ursache:** Art, Person und Zeit der Ursache, nicht die Zeit der Messung. Dieselbe Ursache ergibt nach jeder Messung und nach jedem Neustart dieselbe Kennung. „Verstanden“ merkt sich nur sie, in
  `warnungen.json` im eigenen Ordner, 30 Tage lang. Dieselbe Kennung sagt der Seite, ob etwas neu ist und einen Ton wert.
- **Die Zeit der Ursache steht dort, wo sie auch nach einem Neustart noch steht:** im Protokoll, im Briefkasten oder beim Limit. Bei „hängt“ gehört dazu die letzte Zeile eines Helfers, auch wenn er längst schweigt
  (ADR 0005). Nur seit wann der PC fast voll ist, weiß allein das Büro. Das schreibt es mit in `warnungen.json`, höchstens einmal je Minute.
  Ebenso, seit wann zwei Branches zusammenstoßen oder dieselben Dateien ändern und welche ([ADR 0030](0030-ueberschneidungen.md)), aber nur, wenn sich daran etwas ändert.
- **Eine Frage vom Board ist ihre Nummer:** Die vergibt das Board nie zweimal ([ADR 0026](0026-board.md)).
- **Eine Warnung gilt, solange ihre Ursache gilt.** Es gibt keine Liste vergangener Warnungen. „Anstupsen“ nimmt sie nicht weg; das tut die Sitzung, wenn sie wieder arbeitet.
- **„Hängt“ zählt nur Stille, die das Büro selbst gesehen hat:** Zwischen zwei Blicken zählen höchstens zehn Sekunden. Sonst wäre jede Nacht im Ruhezustand eine Stille. Die Uhr steht, solange die Last unbekannt ist
  oder sie auf einen Platz für ein schweres Programm wartet ([ADR 0092](0092-plaetze.md)), und beginnt neu, sobald eine Zeile kommt, auch von einem Helfer, oder ein Programm der Sitzung rechnet (ab 0,5 % CPU oder 1 % GPU des Rechners). Claude
  selbst zählt nicht als Programm, es braucht auch beim Warten etwas.
- **„Im Kreis“ zählt streng nacheinander:** fünfmal dasselbe Werkzeug gescheitert, oder 6 der letzten 12 Aufrufe. In echten Protokollen war die längste Reihe 4 (`docs/vorbilder.md`). Was Claude Code selbst abbricht, weil ein
  gleichzeitiger Aufruf scheiterte, und was der Nutzer abbricht, zählt nicht. Drei Erfolge, das Ende des Zugs oder eine Nachricht des Nutzers beenden die Reihe.
- **„Abgerissen“** kommt aus der letzten Zeile des Protokolls. Fehlt sie dort, hilft der Hook: Bei `StopFailure` legt er `abgerissen` mit der Fehlerart in den Briefkasten (ADR 0003).
  Darauf hört das Büro erst nach zehn Sekunden: Der Hook ist manchmal schneller als das Protokoll, und mit zwei Zeiten wäre es zweimal dieselbe Warnung.
- **Wann es nach einem Limit weitergeht,** steht nur da, wenn es sicher stimmt: Das Limit ist jetzt zu 100 % voll, oder die Meldung nennt es ([Wortlaut](https://code.claude.com/docs/en/errors)) und sein Zeitraum ist noch
  derselbe wie beim Abriss. Sonst steht die Meldung selbst da. Ein fast volles Limit genügt nicht: Ist das für 5 Stunden zurückgesetzt, hielte das Büro sonst die Woche dafür und schickte den Nutzer für Tage weg.
- **Die Warnungen sind eine Quelle wie die anderen** (ADR 0004): Sie liest, was Büros, Personen, Last, Limit und Git zuletzt ergaben, und liest selbst nichts am PC. Eine neue Warnung ist eine Funktion in `domain/alarms.py`, die
  `Lookout` aufruft. Ihr Vorschlag geht an die Person, um die es geht, oder an die Leitung des Büros (`Addressee`).
- **Der Ton ist gerechnet,** zwei kurze Sinustöne über Web Audio, ohne Datei. Er wird nach jedem Mal geschlossen, sonst rechnete er im Leerlauf weiter. Was in den ersten 30 Sekunden nach dem Laden der Seite
  erscheint, klingt nicht: Die Quellen melden sich nacheinander, und es war schon da.

## Folgen

- Startet das Büro neu, beginnt die halbe Stunde für „hängt“ von vorn. Lieber eine späte Warnung als eine falsche.
- Eine Sitzung, die ohne Programm auf eine Antwort aus dem Netz wartet, gilt nach 30 Minuten als hängend. Darum steht im Satz „vielleicht“.
- Lässt sich `warnungen.json` nicht lesen, steht das bei den Quellen, und es gibt so lange keine Warnungen. Sonst kämen alle verstandenen auf einmal zurück.
- Ein voller PC ist ein Anlass, bis er zehn Minuten lang Luft hat. Sonst käme die Warnung mit jedem Rendern wieder. Bis zu [ADR 0092](0092-plaetze.md) zählte stattdessen, ob mehr als vier zugleich arbeiteten. War das Büro so lange zu, hat
  niemand gezählt, und sie kommt noch einmal.
