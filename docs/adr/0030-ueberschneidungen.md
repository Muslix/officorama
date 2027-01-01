# ADR 0030: Überschneidungen kommen allein aus Git, gewarnt wird erst bei einem Konflikt

- Status: angenommen
- Datum: 2026-12-28, am selben Tag geändert (TB-87)

## Kontext

Nutzer und Leitung sollen früh merken, dass zwei am selben Skript arbeiten (Spec 3.4 und 11). Dateien vorher zu reservieren kostet die Sitzungen Tokens (`docs/vorbilder.md`). Git weiß es auch so, es darf dabei aber keine
Sitzung stören. Eine Warnung, die falsch ist oder zu oft kommt, liest bald niemand mehr: Übergaben und Status ändern alle ständig, Zusammengeführtes steht noch lange in alten Branches.

Die erste Fassung warnte bei jeder gemeinsamen Datei. Bei 17 offenen Branches waren das 51 Warnungen auf einmal. Von 49 Paaren hatten 35 gar keinen Konflikt, 8 nur einen in einer Übergabe und 6 wirklich einen.

## Entscheidung

- **Verglichen wird jeder mit jedem:** alle Branches dieses Rechners, die nicht in `main` (sonst `master`) sind, auch die ohne Worktree, und alle Worktrees mit ihrem Uncommitteten, auch der Hauptordner. Das macht
  `git/adapters/git_overlaps.py`, nur lesend und über `shared/git.py` wie alles andere (ADR 0012).
- **Committet** ist, was `git diff --name-only main...<branch>` nennt, ohne das, was in `main` schon genauso dasteht. So verschwindet ein Branch meist auch nach einem Squash. Umbenanntes zählt mit altem und neuem Namen: Wer die
  alte Datei weiter ändert, stößt damit zusammen.
- **Ist eine Datei auf beiden Seiten committet, entscheidet Git:** `git merge-tree --write-tree` führt die beiden Commits zur Probe zusammen und nennt die Dateien mit Konflikt. Gefragt wird nur, wenn beide dieselbe Datei geändert haben.
  Was bei einem der beiden nur noch so dasteht wie in `main`, zählt auch hier nicht.
- **Die Probe schreibt nie ins Projekt.** Git legt dabei Objekte ab. `GIT_OBJECT_DIRECTORY` zeigt darum auf einen eigenen Ordner für nur diese eine Frage, `GIT_ALTERNATE_OBJECT_DIRECTORIES` auf den des Repos, den Git nur liest. Auch `GIT_WORK_TREE` ist der
  eigene Ordner: So gilt keine `.gitattributes`, und kein Programm läuft, das der Nutzer dort zum Zusammenführen eingetragen hat.
- **Kann Git es nicht sagen,** weil es älter als 2.38 ist oder zu lange braucht, zählt wie früher dieselbe Datei. Das gilt, bis sich einer der beiden Branches bewegt.
- **Uncommittetes** kann Git nicht zur Probe zusammenführen. Dort zählt dieselbe Datei, aber nur, solange auf beiden Seiten eine Sitzung läuft, im Worktree oder im Hauptordner; eine abgelöste ([ADR 0035](0035-uebergeben-und-abloesen.md)) zählt nicht. Liegen gelassene Änderungen stören niemanden, bis jemand weitermacht.
- **Baut ein Branch auf einem anderen auf,** zählt nur, was jeder seit der Trennung geändert hat. Mitten in einem Merge zählt nicht, was nur von drüben kommt, und mitten in einem Rebase ist es noch derselbe Branch.
- **Was viel kostet, fragt Git erst bei einem Verdacht:** neue Ordner aufklappen, nach einem Merge sehen. Was Git über zwei Commits sagt, ändert sich nie und wird gemerkt. Ohne neuen Commit bleibt je Worktree das `git status`,
  das die Ampel ohnehin braucht.
- **Wer es ist,** steht nur da, wenn genau eine Person in diesem Worktree arbeitet. Im Hauptordner arbeiten oft mehrere, dort wäre ein Name geraten (ADR 0012). Sonst steht der Branch da.
- **Was alle ändern,** ist keine Überschneidung: ab Werk `docs/team/` und `docs/STATUS.md`. Bis zu [ADR 0070](0070-von-selbst-weitermachen.md) gehörte auch `docs/*/UEBERGABE.md` dazu. Je Büro stellt der Nutzer das mit `gemeinsame_dateien` in `einstellungen.json` ein (Spec 3). Gefiltert
  wird im Büro, nicht in `git/`: Eine Änderung gilt damit sofort, auch für die Karte.
- **Mehr als drei Paare eines Büros sind ein Eintrag.** Gemerkt und verstanden wird trotzdem je Paar: „Verstanden“ gilt für alle, die darin stehen, und kommt danach eines dazu, steht nur dieses da. Die Kennung nennt das Büro und die Zeit des
  jüngsten Paars. Kommt eines dazu, ist es ein neuer Anlass, geht eines, nicht.
- **Die Karte zeigt dasselbe wie die Warnung.** Sonst stünde dort je Branch eine Zeile, die niemandem hilft.
- **Gemerkt wird je Paar.** Das Paar sind die beiden Branches, nicht die Personen. `warnungen.json` merkt sich seine Dateien und seit wann es sie gibt; daraus entsteht die Kennung (ADR 0023). Weniger Dateien sind nichts Neues,
  eine weitere ist ein neuer Anlass. „Verstanden“ gilt, solange das Paar gemerkt ist, auch über die 30 Tage der anderen Warnungen hinaus.
  Sieht das Büro zehn Minuten lang keine gemeinsame Datei mehr, vergisst es das Paar. Sonst bliebe bei Branches, die lange leben, jede spätere Überschneidung stumm.
  Ist nur gerade niemand da, bleibt das Paar gemerkt: Wer nach der Pause weitermacht, ist kein neuer Anlass.
- **„Leitung fragen“ statt „Anstupsen“:** Keiner der beiden kann allein entscheiden, wer wartet. Die Nachricht geht den Weg der anderen vorbereiteten Nachrichten an die Leitung (ADR 0020), der Nutzer schickt sie selbst ab.

## Folgen

- Bei Uncommittetem heißt dieselbe Datei nicht, dass es einen Konflikt gibt: Zwei können verschiedene Stellen ändern. Nach dem Commit geht die Warnung dann von selbst.
- Regeln aus `.gitattributes` wie `merge=union` kennt die Probe nicht und meldet dort einen Konflikt, den es nicht gäbe. Eine solche Datei gehört in `gemeinsame_dateien`.
- Die Probe kostet je Paar mit gemeinsamer Datei einen Aufruf, aber nur, wenn sich einer der beiden bewegt hat.
- `main` ist der auf diesem Rechner. Hängt er hinter der Gegenstelle her, nennt das Büro auch, was dort schon zusammengeführt ist. Wir fragen sie nie selbst (ADR 0002).
- Kam ein Branch per Squash nach `main` und ändert dort danach noch jemand dieselbe Datei, steht sie dort anders da als im Branch. Der fertige Branch zählt dann wieder mit, bis er gelöscht ist. Git könnte die Änderungen
  selbst vergleichen (`git patch-id`), das kostet je Verdacht mehrere Aufrufe. Es lohnt erst, wenn es im Alltag stört.
- Ohne `main` und `master` zählt nur Uncommittetes. Ein Branch ohne gemeinsamen Anfang mit `main`, etwa `gh-pages`, zählt nicht.
- Vergessene Branches zählen mit. Zu jedem Paar reicht einmal „Verstanden“, oder der Branch wird gelöscht.
- Ist das Büro ein Unterordner des Repos, zählt nur, was darin liegt.
- War das Büro zu, während ein Paar kurz keine gemeinsame Datei hatte, merkt es das nicht. Dann bleibt es derselbe Anlass.
