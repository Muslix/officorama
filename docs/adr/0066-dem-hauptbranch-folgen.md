# ADR 0066: Das Büro sagt, dass der Hauptbranch weiter ist, hereinholen muss ihn die Sitzung

Stand: 2026-12-30, TB-119. Ergänzt [0040](0040-einstieg.md), [0041](0041-git-ansicht.md), [0050](0050-aufgaben-zustellen.md) und [0063](0063-das-buero-fuehrt-zusammen.md).

## Kontext

Kommt etwas in den Hauptbranch, wissen es die anderen nicht. Bisher sagte es die Leitung herum, oder jemand merkte es erst beim Konflikt. Branches, die lange warten, liegen dann so weit zurück, dass sie niemand mehr anfassen will.

**Was immer gilt:** Das Büro holt nie selbst den Hauptbranch in einen Branch des Teams. Es sagt nur, dass es nötig ist. Wer nicht betroffen ist, hört nichts, und ein Hinweis weckt niemanden.

## Entscheidung

- **Gefragt wird der Hauptbranch, nicht das Zusammenführen.** Das Büro merkt sich je Person, bis zu welchem Commit sie im Bild ist, und fragt Git, was seitdem kam. So ist es gleich, wer zusammenführte und ob als Squash. Git fragt es nur, wenn sich in der gewohnten Runde ([0012](0012-git-lesen.md)) etwas bewegt hat.
- **Der neueste Stand** ist `origin/main`, wenn der lokale dessen Vorfahr ist, sonst der lokale. Nach einem Push aus einem Worktree hinkt der lokale oft hinterher; wer nur lokal arbeitet, hat kein `origin`. Kein `fetch`: Das wäre eine Verbindung nach außen, die der Nutzer nicht bestätigt hat.
- **Betroffen ist, wessen Branch dieselbe Datei ändert,** mit dem, was im Worktree noch nicht committet oder ganz neu ist: An einer neuen Datei gleichen Namens bräche das Hereinholen ab. Der Branch einer Person ist der in ihrem Worktree. Im Hauptordner arbeiten oft mehrere, dort gehört er niemandem. Ein per Squash übernommener Branch ändert gegenüber dem Hauptbranch nichts mehr und betrifft darum seine eigene Sitzung nicht.
- **Eine Minute sammeln, dann ein Hinweis.** Der Weg ist derselbe wie bei Hinweisen aus dem Team. Ist der letzte noch ungelesen, nimmt ihn das Büro zurück und schreibt einen neuen ab dessen Anfang.
- **Der Merkpunkt steht nur im Speicher.** Nach einem Neustart beginnt er beim jetzigen Stand. Was in der Zwischenzeit kam, fängt der erste Schritt auf. Einen eigenen ungelesenen Hinweis erkennt es an seinem ersten Satz und ersetzt ihn beim nächsten Mal.
- **Aufholen als erster Schritt** steht in jeder Nachricht mit einer Karte und im Einstieg. Der Einstieg läuft auch ohne Büro und kennt kein Git ([0033](0033-board-fuer-sitzungen.md)); darum legt ihm das Büro eine kleine Datei neben den Zugang der Person und schreibt sie nur, wenn sich etwas ändert.
  Der Einstieg kommt beim Start, bevor das Büro die Sitzung sieht. Darum fragt es Git vor jedem Start nach dem Branch in ihrem Ordner und schreibt die Datei vorher. Wer gegangen ist, dessen Datei rührt die Runde nicht an.
  Der Schritt gilt auch bei einem Branch, der im Hauptbranch schon angekommen ist: Die Sitzung arbeitet dort ja weiter. Eigens gebeten wird für so einen niemand. Ohne gemeinsamen Anfang gibt es weder Schritt noch Bitte, Git lehnte es ab.
- **Eine Reihe auf Klick.** Je Büro ist immer nur eine Bitte unterwegs: Zwei, die zugleich aufholen, stießen danach oft miteinander zusammen. Fertig ist ein Branch, wenn der Hauptbranch, wie er bei der Bitte war, darin liegt. Sonst liefe er einem Ziel hinterher, das sich bewegt. Aufgegeben ist er erst, wenn die Gebetene zwei Minuten am Stück frei war oder danach eine neue Karte hat: Eine Rückfrage an den Nutzer mittendrin beendet nichts. Steht sie nach der Bitte still ([0003](0003-briefkasten.md)), zählt das wie frei: Sonst wartete die ganze Reihe auf sie. Neu gebeten wird niemand, der stillsteht.
- **Die Reihe steht nur im Speicher.** Nach einem Neustart schickt das Büro nichts, woran sich der Nutzer nicht mehr erinnert.
- **Reihenfolge nach wartenden Karten,** auch mittelbar. Eine fertige Karte zählt als Ziel mit: Solange ihr Branch nicht im Hauptbranch ist, fehlt er denen, die auf ihr bauen.

Verworfen: ein Hinweis an alle (er kostet alle Tokens und sagt den meisten nichts), das Aufholen durch das Büro selbst (einen Konflikt versteht nur, wer den Code schrieb) und die Leitung als Umweg (genau sie soll entlastet werden).

## Folgen

- Wiederholt: Zweimal gedrückt steht ein Branch einmal in der Reihe. Vertauscht: Ist er schon aufgeholt, bevor er dran ist, fällt er heraus, und eine ungelesene Bitte kommt zurück. Gleichzeitig: Eine Runde und ein Klick warten aufeinander, der Stand auf keinen von beiden. Abgebrochen: Nach einem Neustart ist die Reihe leer, was gelesen wurde, macht die Sitzung zu Ende.
- „Dahinter“ in der Git-Ansicht zählt weiter gegen den lokalen Hauptbranch, Knopf, Reihenfolge und Bitte gegen den neuesten Stand. Hinkt der lokale hinterher, kann der Knopf an einem Branch stehen, der laut Ansicht nichts verpasst hat, und die Bitte nennt eine größere Zahl. Dass bei `origin` mehr liegt, steht oben in der Ansicht.
- Was jemand auf einem anderen Rechner zusammenführt, bemerkt das Büro erst nach dem nächsten `fetch` hier.
- Ist das Büro zu, kann die Notiz für den Einstieg veraltet sein. Dann holt die Sitzung etwas herein, das sie schon hat; Git tut dann nichts. Dasselbe gilt, wenn Git beim Start nicht antwortet: Sie startet trotzdem, mit dem, was zuletzt dastand.
