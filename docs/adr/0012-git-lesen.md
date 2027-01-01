# ADR 0012: Git nur lesen, Commits über den Worktree zuordnen, die Ampel ausrechnen

- Status: angenommen
- Datum: 2026-12-28
- Ergänzt durch: [ADR 0072](0072-uebergaben-nur-am-board.md) (Übergaben stehen nur am Board)

## Kontext

Bei jeder Person soll stehen, was sie heute fertig hat, und oben, ob der PC aus kann (Spec 3.4 und 8). Alle Sitzungen committen mit demselben Namen, Git sagt also nicht, wer es war.
Gleichzeitig arbeiten sie im selben Repo: Eine Sperre von uns ließe ihren Commit scheitern.

## Entscheidung

- **Aufrufe** gehen alle durch `shared/git.py`: `--no-optional-locks`, ohne fsmonitor-Dienst, ohne Nachladen aus dem Netz. Nach 8 Sekunden wird Git samt Kindern beendet.
  Ausgenommen ist das Auszählen für `officorama pruefen` und für eine Runde (`verlauf/`): Es liest die ganze Geschichte und darf 30 Sekunden je Aufruf brauchen. Die Ampel wartet nicht darauf.
  Das Paket `git/` fragt je Projekt Worktrees, Commits seit gestern und Ungepushtes. Die Historie liest es nur neu, wenn sich ein Branch bewegt hat.
  Bewegt sich nichts, bleiben je Runde drei Aufrufe und ein `git status` je Worktree, alle 30 Sekunden. Jeder Aufruf startet Programme, und der Virenschutz prüft jeden Start. Am PC des Nutzers waren es bis dahin rund 216 in
  der Minute (gemessen am 28.12.2026). Deshalb starten wir unter Windows auch das eigentliche Git und nicht `Git/cmd/git.exe`, das es nur noch einmal startet.
- **Wo ein Commit entstand,** sagt das Reflog des Worktrees, auch wenn der Branch längst im Hauptbranch ist. Wer dort arbeitet, dem gehört er; das merken wir uns, solange das Büro läuft.
  Übernimmt ihn jemand (cherry-pick), bleibt er bei dem, der ihn geschrieben hat; ist das unklar, gehört er dem, der ihn übernahm. Eine Übergabe schuldet auch, wer ihn übernommen hat.
- **Sonst** entscheidet der Ordner unter `docs`, der heißt wie die Rolle. Kommen mehrere oder niemand in Frage, gehört der Commit dem Team. Wir raten nicht.
- **Die Übergabe** steht am Board, mit der Zeit, zu der sie geschrieben wurde. Git sagt nur, was die Rolle danach noch committet hat.
  Ampel und Karte rechnen das an derselben Stelle aus (`buero/domain/handovers.py`), damit sie sich nie widersprechen.
- **Die Ampel** ist keine eigene Quelle, sondern eine reine Funktion (`buero/domain/closing.py`) über Büros, Personen, Last, Team und Git. So gilt sofort, was die schnellste Quelle weiß.
  Wer nach dem letzten Blick ins Git fertig wurde, hält sie auf, bis Git wieder gelesen ist. Fertig ist jemand, sobald wir es sehen, nicht schon mit dem Ende des Zuges: Ein Befehl im Hintergrund kann länger laufen.

## Folgen

- Übergaben prüft die Ampel nur für Rollen, die seit gestern committet haben. Älteres gilt als erledigt.
- Nach einem Neustart des Büros gehört ein Commit der Person, die jetzt in seinem Worktree arbeitet. Einen gelöschten Worktree kennt Git nicht mehr, dann entscheidet der Ordner der Rolle.
- Findet Git ein `.git`, mit dem es nichts anfangen kann, ist das Repo beschädigt und die Ampel nicht grün. Für Git selbst sieht das aus wie ein Ordner ohne Git.
- Worktrees im Hauptordner zählen dort nicht als neue Dateien, auch wenn das Projekt sie nicht ignoriert.
- Ein Stash zählt nicht als ungesichert, Dateien aus `.gitignore` auch nicht.
- Was gepusht ist, wissen wir nur vom letzten Kontakt zur Gegenstelle: Wir fragen sie nie selbst (ADR 0002).
