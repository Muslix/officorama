# ADR 0065: Eine Merge-Schlange je Büro, und was nicht hineinpasst, geht zurück an den, der gebaut hat

Stand: 2026-12-30, TB-118. Löst in [0063](0063-das-buero-fuehrt-zusammen.md) den Punkt „Nur auf Knopfdruck“ ab, wo der Nutzer es einschaltet. Alles andere von dort gilt weiter.

## Kontext

Seit 0063 genügt ein Klick je Karte. Sind über Nacht fünf Karten geprüft, sind das fünf Klicks, und jeder Konflikt landet doch wieder bei der Leitung. Wer gebaut hat, kennt seine Dateien am besten.

**Was immer gilt:** Alles aus 0063. Dazu: Je Büro läuft nie mehr als eines, und jede Karte wird genau einmal zusammengeführt, auch nach einem Neustart mittendrin.

## Entscheidung

- **Ein Schalter je Büro, ab Werk aus.** Er lässt sich nur mit Prüfbefehl einschalten und geht aus, wenn der Nutzer den Prüfbefehl leert: Ohne ihn sähe niemand nach.
- **Es gibt keine gespeicherte Schlange.** Wer wartet, ergibt sich aus dem Board (mit „gut“ unter „Fertig“, nicht zusammengeführt) und aus Git (genau ein offener Branch). Reihenfolge: Priorität, dann das Alter des „gut“. So kann nach einem Neustart nichts doppelt oder verloren sein. Was fehlt, steht dabei, und die nächste Karte kommt dran.
- **Zurück geht es über das Board.** Bei Konflikt, rotem oder zu langsamem Prüfbefehl legt das Büro die Karte mit dem Grund nach „Als Nächstes“, für die Rolle, die sie zum Prüfen gab, sonst für die, für die sie bestimmt war, sonst für die Leitung. Der Grund nennt die Dateien und die Commits der anderen Seite oder das Ende der Ausgabe.
  Die Rolle und nicht die Sitzung, weil die Sitzung inzwischen abgelöst sein kann. Hinaus geht sie auf dem Weg aller Karten ([0050](0050-aufgaben-zustellen.md)), auch wenn „Nächste Aufgabe von selbst“ aus ist: Der Nutzer hat ja gewählt, dass das Büro sich kümmert. Die Grenzen dort gelten.
- **Rot heißt noch nicht schuld.** Ist der Prüfbefehl über das Ergebnis rot, läuft er noch einmal über den Hauptbranch allein. Ist der auch rot, bleibt die Karte, wo sie ist, und die Schlange hält an.
- **Beim zweiten Fehlschlag** geht die Karte an die Leitung, und das Büro führt sie nicht mehr von selbst zusammen. Von Hand geht es weiter. Gezählt wird im Verlauf der Karte, und zwar nur, was beim Zusammenführen scheiterte: Wie oft sie vor dem „gut“ wieder offen war, zählt für die Zustellung danach nicht mehr mit.
- **Ein „gut“ gilt weiter,** wenn nach ihm kein eigener Commit dazukam, nur der Hauptbranch, und jede Datei der Karte dabei gegenüber dem Hauptbranch dieselbe Änderung blieb (gleicher Inhalt, gleiche Rechte). Hat auch der Hauptbranch eine dieser Dateien geändert, sah niemand das Ergebnis, also wird neu geprüft.
  Kommt die Karte aus einer Rückgabe zurück und gilt es weiter, legt das Büro sie selbst unter „Fertig“. Kam nach dem „gut“ mehr dazu, legt es sie unter „Prüfen“. Unmittelbar vor dem Push fragt es noch einmal, ob das „gut“ noch dasteht.
- **Zwei Arten von Halt.** „Anhalten“, „Abbrechen“, ein roter Hauptbranch und ein abgelehnter oder geschützter Push halten, bis der Nutzer „Weiter“ drückt, auch über einen Neustart: Sie stehen beim Büro in `einstellungen.json`, aber nie in der Datei zum Mitnehmen. Feierabend und „Hold“ für alle enden von selbst.
  Was läuft, geht immer zu Ende; ein halbes Zusammenführen hülfe niemandem.
- **Eine Störung ist kein Fehlschlag.** Ist etwa `origin` nicht zu erreichen, wartet die Karte fünf Minuten, ohne dass es zählt, und die nächste kommt dran.
- **Ein Klick bleibt ein Klick.** Er folgt 0063: Es geht nichts zurück, und nichts hält an. Er nutzt dieselbe Sperre, läuft also nie neben der Schlange.

Verworfen: die Schlange in einer eigenen Tabelle (sie könnte dem Board widersprechen); den Branch vorher vom Büro auf den neuesten Stand zu bringen (das schriebe in Branches des Teams); mehrere Karten zugleich zu prüfen (bei Rot wüsste niemand, wer es war).

## Folgen

- Wiederholt: Jede Runde beginnt mit dem Board. Was schon im Hauptbranch ist, wird nur vermerkt. Vertauscht: Kommt eine dringendere Karte dazu, während eine läuft, ist sie die nächste. Gleichzeitig: Büros warten nicht aufeinander, in einem Büro läuft eines. Abgebrochen: wie in 0063; der Vermerk nach dem Push wird nachgeholt, bevor die erste Runde beginnt.
- Ein roter Prüfbefehl kostet die doppelte Zeit, denn er läuft auch über den Hauptbranch.
- Ein Prüfbefehl, der ab und zu grundlos rot ist, trifft irgendwann eine Karte ohne Schuld. Nach dem zweiten Mal sieht die Leitung hin.
- Im Leerlauf fragt es Git nicht: Nur wenn sich Board, Git oder die Leute ändern, sieht es neu nach, sonst alle paar Minuten.
- Das „gut“ prüft es über das Reflog. Weiß das nichts mehr, zählt das Datum des letzten Commits wie in 0063, und eine zurückgekommene Karte wird neu geprüft.
