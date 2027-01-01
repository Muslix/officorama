# ADR 0009: Eine Person ist mehr als eine Sitzung

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Der Nutzer denkt in Personen: „Grafik“ ist auch nach `/clear` noch Grafik. Claude Code kennt nur Sitzungen, und deren Kennung wechselt mit `/clear`. Prozessnummern vergibt Windows neu, Einträge
beendeter Sitzungen bleiben liegen. Sitzungsliste und Protokoll widersprechen sich manchmal: Wird eine Sitzung mitten im Zug beendet, steht im Protokoll für immer „arbeitet“ oder „wartet auf dich“.

## Entscheidung

- **Eigene Kennung je Person** (`Acquaintance` in `buero/domain/acquaintance.py`), gemerkt in `personen.json` mit den Kennungen aller ihrer Protokolle. Wiedererkannt wird sie zuerst am Prozess (Nummer und
  Startzeit): Trägt er eine Kennung, die niemand kennt, war es `/clear`. Danach an der Kennung: So kommt jemand in einem neuen Prozess zurück. Jede Kennung und jeder Prozess gehört höchstens einer
  Person, sonst zählten Last und Verbrauch doppelt.
- **Es lebt, wessen Prozess lebt.** `RunningSessions` vergleicht Nummer und Startzeit. Fehlt die Startzeit im Eintrag, gilt ein Prozess als fremd, der erst nach dessen letzter Änderung begann. Ein Eintrag,
  der gerade neu geschrieben wird, lässt niemanden gehen.
- **Wer es besser weiß, geht vor** (`buero/domain/doing.py`): erst die Meldungen der Hooks (ADR 0003), dann die Sitzungsliste, dann das Protokoll. Eine offene Freigabe aus dem
  Hook gilt nur, bis die Sitzungsliste etwas Neueres sagt: Nach dem „Ja“ im Terminal meldet sich der Hook erst wieder, wenn das Werkzeug fertig ist.
- **Nie aus Stille schließen.** Nur `waiting` oder eine offene Rückfrage heißen „wartet auf dich“. Diese beiden gelten auch, wenn nebenbei ein Programm der Sitzung rechnet: Der Nutzer muss trotzdem antworten.
- **Der Stand übersetzt.** Last, Godot-Plätze und Verbrauch bleiben unter der Kennung der Sitzung, `assemble` rechnet sie der Person zu. So stimmt es auch, wenn eine Quelle später von `/clear` erfährt.
- **Kennung eines Büros aus dem Ordner** (Hash des Pfads in Kleinbuchstaben). Sie muss nirgends stehen, und niemand kann denselben Ordner zweimal anhängen.
- **Zwei Dateien in JSON** statt SQLite: Es sind wenige Zeilen, und der Nutzer kann die Einstellungen lesen und ändern. Geschrieben wird erst daneben, dann ersetzt. Eine unverständliche `personen.json`
  wird als `personen.defekt.json` aufgehoben, unverständliche Einstellungen werden nie überschrieben.

## Folgen

- Wird `/clear` zweimal gedrückt, während das Büro nicht läuft, fehlt ihm die mittlere Kennung und damit deren Verbrauch.
- Zieht jemand mit `/resume` im selben Terminal zu einem alten Gespräch um, geht die eine Person und die andere kommt.
- Außerhalb von Windows gibt es keine echten Personen, denn `procStart` lässt sich dort nicht vergleichen. Tests spielen den Rechner mit `tests/claude.py` nach.
