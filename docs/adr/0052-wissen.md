# ADR 0052: Wissen am Board – Entscheidungen, Techniken und Stolperfallen

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Was sich bewährt hatte, stand in `BRETT.md`, was der Nutzer entschied, in `AUFGABEN.md` oder nur in einer beantworteten Frage. Beide Dateien wuchsen, jede Sitzung las sie ganz, und niemand sah, was davon noch gilt.

**Was immer gilt:** Entscheidungen des Nutzers ändert keine Sitzung. Sie kann ihm nur eine neue Frage stellen. Architektur und Anleitungen bleiben in der Doku des Projekts.

## Entscheidung

- **Ein Eintrag liegt in `board.db`** (Tabelle `insight`, eigener Schritt in `STEPS`) und teilt sich die Nummern mit Karten und Fragen. So liest ihn das Werkzeug `karte`, und Sicherung, Verlauf und Kopie ([ADR 0034](0034-sicherung.md)) gelten auch für ihn.
- **Ein Eintrag ändert seinen Text nie.** Stimmt er nicht mehr, ersetzt ihn ein neuer, oder er gilt als überholt. Damit braucht er keine Fassung, und was früher galt, bleibt lesbar. Ein ersetzter gilt nicht wieder, sonst gälte beides.
- **Wer darf was:** Entscheidungen legt nur der Nutzer an und ändert nur er. Techniken und Stolperfallen legt jeder an; ersetzen und für überholt erklären können sie ihr Verfasser, seine Rolle, die Leitung und der Nutzer. Die Regeln stehen in
  `board/domain/knowledge.py`.
- **Aus einer Antwort wird eine Entscheidung, wenn der Nutzer es ankreuzt.** Antwort und Eintrag entstehen in einer Transaktion. Ändert er die Antwort später, ersetzt die neue Entscheidung die alte auch ohne Häkchen: Sonst stünde im Wissen das
  Gegenteil dessen, was gilt. Dieselbe Antwort noch einmal legt nichts an.
- **Wissen nimmt jedes Board an,** auch wenn sonst nichts daran hängt ([ADR 0073](0073-jedes-buero-am-board.md)).
- **Gesucht wird nach Wörtern, ohne Index.** Jedes Wort muss vorkommen, auch mitten in einem anderen; „Türen“, „TÜREN“ und „tueren“ sind gleich. Die Volltextsuche von SQLite kennt weder Wortteile noch „ue“, und mehr als ein paar hundert
  Einträge hat kein Büro. Sitzungen sucht der Server, dem Nutzer die Seite, die ohnehin alle hat. Beide falten Wörter gleich (`folded`).
- **Gelesen ist ein Eintrag, wenn eine Sitzung ihn ganz liest** oder der Nutzer sagt, dass er noch gilt. Dass jemand den Titel in einer Liste sah, zählt nicht. Geschrieben wird es höchstens einmal am Tag und ohne Verlauf: Sonst holte die Seite nach
  jedem Lesen das Board neu. Nach 60 Tagen ohne Leser schlägt das Büro ihn zum Prüfen vor. Es ändert nichts selbst.
- **Der Einstieg nennt höchstens drei Titel** ([ADR 0040](0040-einstieg.md)): zuerst, was Wörter mit der Karte gemeinsam hat, dann was ausdrücklich für die Rolle ist. Wird es eng, weichen sie als erste Liste.
- **Übernommen wird auf Knopfdruck,** nie von selbst, und die Dateien bleiben, wie sie sind. Jeder Eintrag merkt sich, aus welchem Text er kam (`origin`): Wer noch einmal drückt, bekommt nichts doppelt, auch nichts, was inzwischen überholt ist. Nur was beim Zurückholen einer Sicherung ausgeblendet wurde, darf noch einmal kommen.
  Was zu lang ist, bleibt in der Datei, und das Büro nennt es. Zettel gelten als Technik von der Rolle in „Von“; was unter „Entschieden“ steht, gilt als Entscheidung des Nutzers.
- **Seit [ADR 0057](0057-beitraege.md) gibt es Vorschläge:** Was Sitzungen mit `aufgefallen` melden, gilt gleich und heißt „Vorschlag“, bis der Nutzer es bestätigt.

Verworfen: Einträge als Karten in einer eigenen Spalte (sie werden nie fertig, und jede Regel für Karten bräuchte eine Ausnahme), und Dateien im Projekt (die liest wieder jeder ganz).

## Folgen

- **Die Werkzeuge kosten mehr:** gemessen 1.718 Tokens für die Leitung und 1.461 für alle anderen ([ADR 0033](0033-board-fuer-sitzungen.md)). Unter 1.500 kommt die Leitung nur, wenn ihr Angaben fehlen, die laufende Sitzungen schon kennen. Dafür
  liest niemand mehr `BRETT.md`.
- Das schwarze Brett zeigt nur noch das Wissen und die Änderung aus dem letzten Rückblick. Was nur in `BRETT.md` steht, hängt dort erst nach dem Übernehmen; die Ansicht sagt, wie viel fehlt.
- Schreibt ein Team weiter in `BRETT.md`, meldet die Ansicht es wieder.
- **„Aufs Board holen“** ([ADR 0073](0073-jedes-buero-am-board.md)) bringt Zettel und Entscheidungen gleich mit ins Wissen.
- Ändert jemand den Wortlaut eines Zettels in der Datei, gilt er als neu und lässt sich noch einmal übernehmen.
