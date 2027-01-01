# ADR 0083: Für eine Karte startet eine frische Sitzung in ihrem eigenen Worktree

- Status: angenommen
- Datum: 2026-12-31

## Kontext

Neue Sitzungen starteten immer im Ordner des Büros. Bauen dort mehrere zugleich, ändern sie dieselben Dateien, und ein Commit der einen gilt als Stand der anderen ([ADR 0075](0075-abgegebener-stand.md)). Dagegen hilft nur ein eigener Worktree je
Sitzung. Bisher musste ihn die Sitzung selbst anlegen.

## Entscheidung

- **„Dafür jemanden starten“ an der Karte.** Ein Klick, eine Sitzung, ein Worktree. Von selbst geschieht es nie.
- **Den Worktree legt das Büro an, nicht `claude --worktree`.** Claude Code fragt beim Beenden einer benannten Sitzung, ob der Worktree bleiben soll, den es selbst angelegt hat. Das Büro gibt jeder Sitzung einen Namen und beendet sie mit `/exit`
  ([ADR 0049](0049-feierabend.md)): Es bliebe an dieser Frage hängen. Dafür fehlt der Schutz, mit dem Claude Code dort Änderungen am Hauptordner verhindert; der Auftrag bittet darum, im eigenen Ordner zu bleiben. Auch `.worktreeinclude` gilt nicht.
- **Er liegt in `.claude/worktrees` im Ordner des Büros,** wo auch Claude Code seine anlegt. Nur dort erkennt das Büro Protokolle und Personen wieder.
- **Der Branch heißt `karte-12-kran`.** Daran erkennen Git-Ansicht und Zusammenführen die Karte ([ADR 0063](0063-das-buero-fuehrt-zusammen.md)). Er beginnt beim neuesten Hauptbranch, den dieser PC kennt ([ADR 0066](0066-dem-hauptbranch-folgen.md)), ohne `fetch`.
- **Nie ein zweiter Branch zu einer Karte,** solange einer nicht im Hauptbranch ist, auch wenn es ihn nur noch als `origin/…` gibt: Sonst ließe sie sich nicht mehr zusammenführen, und angefangene Arbeit bliebe liegen. Das Büro nennt ihn stattdessen.
- **Erst das Board, dann die Sitzung.** Die Karte ist ihr zugestellt, bevor sie startet, auf demselben Weg wie jede ([ADR 0050](0050-aufgaben-zustellen.md)). Scheitert der Start, ist die Karte wieder frei, und Ordner und Branch verschwinden, wenn noch nichts darin liegt. Nie mit `--force`. Nur wenn Git beim Anlegen nicht zu Ende kam und selbst nichts mehr aufräumt, löscht das Büro den halben Ordner: Es hat ihn selbst leer angelegt, und dort war noch niemand. Es räumt nur diesen einen Ordner, seinen Eintrag in Git und seinen Branch weg, nie mit `git worktree prune`: Das vergäße auch fremde Worktrees, deren Ordner gerade fehlt, etwa auf einer abgezogenen Platte.
- **Scheitert der Start erst im Fenster, nimmt der nächste Klick denselben Ordner wieder.** Dann stehen Ordner und Branch schon, und ob das Fenster wirklich zu ist, weiß das Büro nie ganz sicher: Darum löscht es dort nichts. Beim Anlegen schreibt es sich in den Verlauf des Branches (`reflog`). Steht dort sonst nur, was vom Hauptbranch dazukam, liegt nichts Offenes im Ordner und sitzt dort niemand, auch nicht an der Frage nach dem Vertrauen, geht es dort weiter, vorher mit `merge --ff-only` auf den neuesten Hauptbranch gebracht. Sonst nennt das Büro den Branch wie jeden anderen.
- **Nur diese Karte.** Was eine frühere Sitzung der Rolle in Arbeit hinterließ, geht nicht mit, anders als beim Start mit der Rolle ([ADR 0070](0070-von-selbst-weitermachen.md)): Die Arbeit daran liegt auf einem anderen Branch in einem anderen Ordner, und wer schon eine Karte hat, bekommt keine zugestellt. Der Nutzer gibt sie am Board mit „An … geben“ weiter.
- **Aufräumen bleibt, wie es ist.** Das Büro löscht keinen Worktree, in dem jemand war. Ist der Branch im Hauptbranch, steht er unter „Kann weg“, und „Aufräumen lassen“ gibt der Leitung den Auftrag.

## Folgen

- Das Büro schreibt damit auf Knopfdruck an einer weiteren Stelle ins Projekt: `.claude/worktrees`, ein Branch und der Eintrag dazu in `.git`.
- Was Git nicht kennt, fehlt im neuen Ordner, etwa installierte Pakete oder eine `.env`. Der Auftrag sagt es der Sitzung.
- Ignoriert das Projekt `.claude/worktrees` nicht, zeigt `git status` den Ordner im Hauptordner als neu. Das ist bei den Worktrees von Claude Code genauso.
- Fragt Claude Code erst, ob dem Ordner zu trauen ist, bleibt die Karte bei dieser Sitzung, solange das Fenster offen ist: Antwortet der Nutzer spät, arbeiten sonst zwei daran. Schließt er es oder endet es mit einem Fehler, ist sie wieder frei. Im Hintergrund weiß das Büro das von seinem Terminal ([ADR 0037](0037-terminals-im-hintergrund.md)). In einem gewöhnlichen Fenster hält das Startskript dafür ein eigenes Schloss (`<Kennung>.offen`), solange `claude` läuft; das gilt auch nach einem Neustart des Büros. Es ist nicht das Schloss aus [ADR 0021](0021-sitzungen-starten.md), sonst ließe sich nach `/clear` das erste Gespräch nicht mehr fortsetzen.
- Fehlt ein Terminal nach 15 Sekunden noch, bleiben Karte und Ordner bis zu zwei Minuten bei dieser Sitzung: Vielleicht ist der PC nur langsam. Geht es noch später auf, kann inzwischen jemand anderes dort sitzen.
- Macht die Sitzung danach mit einer anderen Karte weiter ([ADR 0042](0042-frisch-weitermachen.md)), sitzt sie noch in diesem Ordner, und der steht auf dem Branch der alten Karte. Darum sagt es ihr das Büro mit jeder weiteren Karte, die es ihr gibt, auch nach geleertem Kontext, und der Einstieg verlangt nicht mehr, den alten Branch aufzuholen. Wechseln muss sie selbst: Das Büro rührt keinen Ordner an, in dem jemand arbeitet.
- Eine Karte, die mit ihrem Branch zurückkam, geht so nicht: Dafür setzt der Nutzer fort, wer ihn gebaut hat, oder gibt sie jemandem mit „Nächste Karte geben“.
