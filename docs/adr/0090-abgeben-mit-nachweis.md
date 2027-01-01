# ADR 0090: Beim Abgeben sieht das Büro selbst nach

- Status: angenommen
- Datum: 2027-01-01
- Ergänzt: [ADR 0075](0075-abgegebener-stand.md) (was das Werkzeug Git fragt), [ADR 0033](0033-board-fuer-sitzungen.md) (die Angaben von `abgeben`)

## Kontext

„Fertig“ stand an einer Karte, sobald eine Sitzung es sagte. Unter „Prüfen“ lag dann auch, was nicht committet, nicht gepusht oder noch mitten im Testlauf war. Das merkte erst, wer prüfte, und dessen Zeit war vertan.

**Was immer gilt:** Unter „Prüfen“ liegt nach `abgeben` nur, was sich prüfen lässt, oder es steht dabei, warum nicht. Was das Büro nicht weiß, hält niemanden auf, steht aber an der Karte.

## Entscheidung

- **`abgeben` sieht fünf Dinge nach:** ob es zur Karte einen eigenen Commit gibt ([ADR 0075](0075-abgegebener-stand.md)), ob er gepusht ist, ob im Ordner der Sitzung noch etwas uncommittet ist, ob ein Befehl von ihr im Hintergrund läuft und ob in `geprueft` steht, wie sie geprüft hat. Ob das stimmt, beurteilt weiter, wer prüft.
- **Fehlt etwas, nennt die Antwort alles davon auf einmal,** und die Karte bleibt bei ihr. Geht es wirklich ohne, nennt sie in `ohne` den Grund. Er steht samt dem, was fehlte, an der Karte. Fehlt nichts, verfällt der Grund.
- **Ein Grund gilt für alles, was fehlt.** Je Mangel einen zu verlangen, kostete bei jedem Schritt Tokens für die Beschreibung, und der Prüfer sieht ohnehin beides nebeneinander.
- **Gefragt wird nur, was hier bekannt ist.** Gepusht heißt: Ein Branch unter `refs/remotes/` enthält den Commit. Ins Netz geht niemand ([ADR 0002](0002-nur-dieser-rechner.md)). Ohne Gegenstelle gibt es nichts zu pushen, und ein früher abgegebener Stand, der schon im Hauptbranch ist, braucht keinen Push mehr.
- **Uncommittetes zählt nur im eigenen Worktree.** Im Hauptordner und wo noch jemand arbeitet, sagt Git nicht, von wem es ist. Dann steht es als unklar an der Karte. Zog sie um und liegt ihr Commit noch im Worktree, in dem ihre Sitzung begann, sieht es in beiden nach.
- **Was nur das Büro weiß, legt es dem Werkzeug hin:** welche Befehle im Hintergrund laufen und wer den Ordner teilt, neben dem Ordner der Person (`<person>.umfeld.json`, siehe 0075). Es gilt zwei Minuten. Ist das Büro zu, steht an der Karte, dass es das nicht wusste. Für jemanden, der arbeitet, schreibt das Büro es alle 30 Sekunden neu, sonst nur, wenn sich etwas ändert.
- **Welche Befehle laufen, steht im Protokoll:** Das Ergebnis eines Aufrufs nennt die Kennung (`backgroundTaskId`), sein Ende eine Meldung mit `status` oder das Werkzeug, das ihn beendete. Mit dem Prozess der Sitzung enden auch sie.
- **Der Nachweis ist ein Teil der Karte** (`Card.evidence`): wie geprüft wurde, die neuesten zehn Commits mit Titel, wie viele Commits und Dateien es sind, was fehlte und warum, was unklar blieb. Jede Abgabe ersetzt ihn ganz, und wer die Karte von Hand unter „Prüfen“ legt, nimmt ihn weg: Dann hat niemand nachgesehen. Auf einem Branch zählen die Commits, die kein Hauptbranch hat, weder der hier noch der bei `origin`, seit die Karte zum ersten Mal genommen wurde; wer direkt auf dem Hauptbranch baut, dessen eigene.
- **Kam Arbeit nur per Merge herein,** etwa von Helfern in eigenen Worktrees, fehlt kein Commit. Dass sie zur Karte gehört, weiß Git aber nicht, also steht es als unklar daran, mit den Commits, die kein Hauptbranch hat. Gepusht sein müssen auch sie. Der Hauptbranch allein zählt weiter nicht.
- **Bilder und Filme, die in `geprueft` stehen,** zeigt die Karte gleich dort, wie in jedem Text am Board.

Verworfen: den Zustand erst beim Prüfen nachzusehen. Dann wäre die Sitzung, die es beheben kann, schon bei der nächsten Karte. Verworfen auch, die Tests selbst laufen zu lassen: Das Programm sieht nur zu, und welcher Befehl prüft, weiß das Projekt.

## Wenn etwas dazwischenkommt

| | Was geschieht |
| --- | --- |
| Zweimal abgegeben | Das zweite Mal lehnt das Board ab, der erste Nachweis bleibt. Kam die Karte zurück, gilt der neue, auch ohne neuen Commit: Dann zählt der Stand vom letzten Mal, mit seinen Commits und Dateien. |
| Vertauschte Reihenfolge | Erst `abgeben`, dann der Push: Die Antwort sagt es, und danach geht es. |
| Zwei zugleich | Nachgesehen wird vor der Transaktion. Nahm jemand ihr die Karte inzwischen weg, lehnt das Board ab, und es steht kein Nachweis da. |
| Abbruch in der Mitte | Karte, Stand und Nachweis sind eine Transaktion. Bricht es vorher ab, ist die Karte noch in Arbeit. |
| Git antwortet nicht oder nur halb | Was es sagte, gilt. Der Rest fehlt ihr nicht, steht aber als unklar an der Karte. Kommt sie zurück und antwortet Git dann, braucht sie einen Commit wie beim ersten Mal. |
| Die Notiz des Büros ist alt oder kaputt | Sie gilt nicht. An der Karte steht, dass niemand weiß, ob noch etwas lief. |
| Die neue Spalte in `board.db` | Sie kommt in einem Schritt dazu, der ganz oder gar nicht geschieht ([0034](0034-sicherung.md)). Karten von früher haben keinen Nachweis. |

## Folgen

- Sitzungen, die schon liefen, kennen `geprueft` noch nicht. Die Antwort nennt ihnen das Wort, und sie geben noch einmal ab.
- Die Beschreibungen der Werkzeuge sind nach Zeichen hochgerechnet 2.599 Tokens (Leitung) und 2.048 (alle anderen) lang, die Ziele bleiben. Dafür wurden ein paar andere kürzer. Was `ohne` heißt, steht nur in der Antwort: Davor braucht es niemand.
- Ist der Branch hier und bei `origin` schon gelöscht, findet niemand mehr einen Commit. Dann braucht es einen Grund.
- Führte jemand den Branch per Squash zusammen und räumte ihn bei `origin` weg, bevor sie zum ersten Mal abgab, gilt ihr Commit als nicht gepusht. Ob ein neuer Stand schon im Hauptbranch ist, trägt erst das Büro ein (0075), das Werkzeug fragt nicht danach. Dann braucht es einen Grund.
- Kam die Arbeit nur per Merge herein, hat die Karte weiter keinen abgegebenen Stand ([ADR 0075](0075-abgegebener-stand.md)), und „Fertig“ genügt, wer auf sie wartet. Wer das nicht will, committet selbst etwas dazu.
- Beginnt das Büro erst mitten in einem Protokoll zu lesen, kennt es ältere Befehle nicht und hält niemanden ihretwegen auf.
- Ein Server, den die Sitzung absichtlich laufen lässt, hält sie auf, bis sie ihn beendet oder den Grund nennt. Das ist gewollt: Er hält sonst Ports und Dateien fest, die der Prüfer braucht.
