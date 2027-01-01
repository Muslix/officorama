# ADR 0075: Der abgegebene Stand hängt an der Karte, und wer sie braucht, wartet auf den Hauptbranch

- Status: angenommen
- Datum: 2026-12-30
- Ergänzt durch: [ADR 0090](0090-abgeben-mit-nachweis.md) (Abgeben mit Nachweis)

## Kontext

Eine Karte wurde frei, sobald die andere unter „Fertig“ lag. Zusammengeführt war deren Branch da oft noch nicht, bei einem Konflikt tagelang. Wer die nächste Karte nahm, fand den Code nicht vor, auf den sie baut, und baute ihn noch einmal oder daneben. Welcher Branch zu einer Karte gehört, riet das Büro bisher am Namen. Das geht schief, sobald eine Rolle mehrere Karten auf einem Branch baut oder der Tester dieselbe Karte nennt.

**Was immer gilt:** Keine Karte wartet auf etwas, das niemand mehr zusammenführt, ohne dass der Grund dasteht. Eine schon begonnene Karte nimmt das Büro niemandem weg.

## Entscheidung

- **Beim Abgeben merkt sich die Karte den Stand:** den letzten Commit und den Branch der Sitzung, die sie gebaut hat (`Card.handed_in`). Es zählt immer der neueste. Eine Einstellung oder eine zweite Art Voraussetzung gibt es nicht.
- **Das Werkzeug `abgeben` fragt Git selbst,** im Ordner der Sitzung und bevor es das Board öffnet. Kein Aufruf von Git läuft in einer Transaktion. Zog die Sitzung in einen anderen Worktree um, weiß das nur das Büro: Es legt den Ordner jeder Person neben ihren Zugang (`<person>.ordner.txt`). Hat sie dort nichts gemacht, zählt noch der Ordner, in dem ihre Sitzung begann, aber nur, wenn er ein eigener Worktree ist. Im Hauptordner führt auch die Leitung zusammen und committen andere, und das Reflog sagt nicht, wer.
- **Als gebaut zählt nur ein eigener Commit, seit sie die Karte nahm.** Das steht im Reflog des Worktrees, denn das Datum eines Commits sagt nicht, wer ihn wo machte. Den Hauptbranch hereinzuholen, ist noch keine Arbeit an der Karte, auch nicht mit gelöstem Konflikt. Kam sie nach einem Konflikt zurück, zählt auch das. Schrieb ein Rebase den eigenen Commit danach neu, gilt der neue. Wechselte die Sitzung den Branch, gilt der, auf dem ihr Commit liegt, notfalls der bei `origin`.
- **Ohne eigenen Commit genügt „Fertig“ wie bisher**, seit [ADR 0090](0090-abgeben-mit-nachweis.md) mit einem Grund an der Karte: Recherche, ein Projekt ohne Git, Karten von vor diesem Update und solche, die jemand von Hand unter „Prüfen“ legte. Hatte die Karte schon einen Stand, behält sie ihn.
- **Ob er im Hauptbranch ist, trägt das Büro an der Karte ein** (`Arriving`, in derselben Runde, die die Karten verteilt): `offen`, `konflikt`, `im_hauptbranch`, `kommt_nicht` oder `unbekannt`. Es gilt die Regel aus der Git-Ansicht ([0041](0041-git-ansicht.md)), auch nach einem Squash, und es zählt der Hauptbranch hier ebenso wie `origin/main`. Wer zusammenführte, ist egal. Kam auf dem Branch danach etwas dazu, zählt für Squash und Konflikt der ganze Branch: So käme er auch an.
- **Wer wartet, steht an einer Stelle** (`waits_for`), und die rechnet nur mit dem, was am Board steht. Darum geben Nehmen von Hand, die Werkzeuge, das Zustellen, „Frisch weitermachen“ und der Einstieg dieselbe Antwort, auch wenn das Büro zu ist.
- **Was nicht mehr kommt, hält niemanden auf:** Der Branch ist weg und sein Commit liegt auf keinem anderen, er hat mit dem Hauptbranch nichts gemeinsam, oder es gibt keinen Hauptbranch.
- **Schweigt Git, gilt zwei Minuten lang, was es zuletzt sagte.** Sonst nähme jemand die nächste Karte, nur weil ein Aufruf einmal zu lange brauchte. Danach genügt „Fertig“, und es steht dabei. „Frei: 8 ist fertig“ schreibt das Büro erst, wenn es feststeht, also nur einmal.
- **Wer nicht warten will,** nimmt die Voraussetzung von der Karte. Das dürfen Leitung und Nutzer.

Verworfen: den Commit erst beim „gut“ zu vermerken. Der Prüfer sitzt woanders, und bis dahin kann der Branch weiter sein. Verworfen auch, Git erst beim Nehmen zu fragen: Dann antwortete jede Stelle für sich, und ein langsames Git hielte das Board auf.

## Wenn etwas dazwischenkommt

| | Was geschieht |
| --- | --- |
| Zweimal dasselbe | Dieselbe Auskunft ändert nichts und steht nicht noch einmal im Verlauf. Zweimal abgegeben: Es zählt der neueste Stand. |
| Vertauschte Reihenfolge | Zusammengeführt vor dem „gut“: Mit dem „gut“ ist sofort frei, wer wartet. Kommt eine Auskunft zu einem älteren Stand, verfällt sie. |
| Zwei zugleich | Eintragen und Freigeben sind eine Transaktion. Kommen zwei Voraussetzungen zugleich an, wird die Karte einmal frei. |
| Abbruch in der Mitte | Stand und Auskunft stehen am Board. Nach dem Neustart sieht das Büro nach, was noch offen ist. |
| Git antwortet beim Abgeben nicht | Die Karte ist trotzdem abgegeben. Ein Stand fehlt dann, das steht an ihr, auch im Nachweis, und „Fertig“ genügt. |
| Wieder geöffnet nach dem Zusammenführen | Wer noch nicht begonnen hat, wartet wieder, bis sie fertig und ein neuer Stand im Hauptbranch ist. |
| Die neue Spalte in `board.db` | Sie kommt in einem Schritt dazu, der ganz oder gar nicht geschieht, auch wenn zwei Programme zugleich beginnen. Vorher sichert das Büro die Datei ([0034](0034-sicherung.md)). |
| Eine Sicherung kommt zurück | Der Stand von damals gilt wieder. Was Git seitdem über genau diesen Commit sagte, bleibt. |

## Folgen

- `board/` kennt zum ersten Mal Git, aber nur dessen Wörter (`git/domain/reach.py`) und lesend. Die Werkzeuge brauchen weiter nur die Standardbibliothek ([0033](0033-board-fuer-sitzungen.md)); dafür steht der Teil von `shared/git.py` ohne `psutil` in `shared/git_command.py`.
- Ist das Büro zu, bemerkt niemand, dass etwas im Hauptbranch ankam. Dann gilt die letzte Auskunft, bis es wieder läuft.
- `abgeben` dauert ein paar Aufrufe von Git länger, jeder höchstens drei Sekunden, alle zusammen höchstens 15. Danach gilt: Git antwortete nicht.
- Im Leerlauf kostet es nichts: Git fragt das Büro nur, wenn sich im Repo etwas bewegte oder ein neuer Stand dazukam, und nach dem Hauptbranch nicht mehr.
- Bauen mehrere zugleich im selben Ordner, kann ein Commit der einen als Stand der anderen gelten. Dagegen hilft nur ein eigener Worktree je Sitzung.
- Gibt jemand eine Karte mit Commits unfertig zurück und eine andere Person gibt sie ohne eigenen Commit ab, hat die Karte keinen Stand, und „Fertig“ genügt. Schon beim Zurückgeben einen zu merken, wäre schlechter: Wer zwei Karten hat und eine unberührt zurückgibt, hängte ihr sonst die Commits der anderen an.
- Räumt Git das Reflog auf, bevor jemand abgibt (voreingestellt nach 90 Tagen, für Weggefallenes nach 30), gilt die Karte als eine ohne Commit.
