# ADR 0063: Das Büro führt einen geprüften Branch zusammen, auf Knopfdruck und in einem eigenen Worktree

Stand: 2026-12-29, TB-117. Löst in [0041](0041-git-ansicht.md) den Punkt „Eingreifen nur über die Leitung“ für das Zusammenführen ab. Seit [0065](0065-merge-schlange.md) geht es auf Wunsch auch von selbst, und ein „gut“ gilt weiter, wenn nur der Hauptbranch hereinkam.

## Kontext

Ist eine Karte geprüft, wartet ihr Branch, bis die Leitung Zeit hat. Die führt ihn in ihrem Gespräch zusammen, das kostet Tokens und hält sie auf. Glatte Fälle brauchen kein Urteil mehr, nur Sorgfalt.

**Was immer gilt:** Nie `--force`, nie geht ein Commit verloren, nie wird mit rotem Prüfbefehl gepusht, nie löst das Büro einen Konflikt, nie löscht es einen Branch. Bis zum Push lässt es sich abbrechen, ohne Spuren.

## Entscheidung

- **Nur auf Knopfdruck und nur, was eindeutig ist.** Die Karte liegt mit „gut“ unter „Fertig“, genau ein offener Branch nennt sie, alles ist committet und gepusht, seit dem „gut“ kam nichts dazu, und niemand arbeitet dort. Wer frei oder gegangen ist, stört nicht. Sonst steht da, was fehlt.
  „Zusammenführen lassen“ bleibt für alles andere.
- **„Kam nichts dazu“ prüft es doppelt.** Schon vor dem Klick zählt, wann der letzte Commit so entstand, wie er ist, nicht, wann er zuerst geschrieben wurde: `--amend` und Rebase lassen das alte Datum stehen. Nach dem Klick fragt es Git, wo der Branch beim „gut“ stand (`<branch>@{<zeit>}`, das Reflog). Das findet auch einen alten Commit,
  der erst danach hereinkam. Am Board steht nur der Stand vom Abgeben ([0075](0075-abgegebener-stand.md)), nicht der vom „gut“; den weiß das Reflog.
- **In einem eigenen Worktree** unter `%LOCALAPPDATA%\Officorama\zusammenfuehren`, je Projekt immer derselbe Ordner, ohne Branch, vom frisch geholten `origin`. So bleiben der Hauptordner und die Worktrees des Teams, wie sie sind, und nach einem Absturz findet das Büro seinen Rest wieder. Es entfernt nur diesen einen Ordner und
  seinen Eintrag; `git worktree prune` nähme auch Einträge des Teams mit. Geholt wird, ohne `origin/main` im Repo zu bewegen.
- **Erst prüfen, dann pushen.** Der Prüfbefehl läuft in diesem Worktree über das Ergebnis, nicht über den Branch allein. Er läuft als Programm auf dem PC, darum kommt er nie aus einer eingelesenen Datei. Nach dem Zeitlimit endet er samt allem, was er startete. Ohne Prüfbefehl fragt der Knopf nach.
- **Ein gewöhnlicher Push** mit der Kennung des Commits. Ob inzwischen etwas dazukam, entscheidet der Server, nicht ein Vergleich vorher. Dann beginnt alles von vorn, auch die Prüfung, höchstens dreimal.
- **Eine Notiz vor dem Push.** Endet das Büro zwischen Push und Vermerk, holt es ihn nach: beim nächsten Start, wenn das Repo hier den Commit bei `origin` kennt, sonst fragt der nächste Klick dort nach. Der Vermerk an der Karte ist der Commit, und derselbe steht seit dem letzten „gut“ nie zweimal da.
- **Ein Merge-Commit, kein Squash.** Die Commits des Teams bleiben, und `git branch -d` erkennt den Branch als übernommen.
- **Pull Requests gehen vor.** Ist beim verbundenen Dienst einer offen, führt das Büro nicht zusammen und öffnet dessen Seite. Der Klick fragt immer frisch. Antwortet der Dienst nicht, gilt das nicht als Ja, auch wenn er vorhin noch „keiner offen“ sagte. Ebenso, wenn dort mehr offen sind, als er aufzählt (50 bei GitHub, 20 bei Forgejo). Verlangt der Hauptbranch einen, zeigt das erst der abgelehnte Push; dann führt der Knopf zu der Seite, auf der er sich anlegen lässt.
  Selbst anlegen kann das Büro ihn nicht: Seine Zugänge dürfen nur lesen ([0059](0059-pull-requests.md)).
- **Den Hauptordner zieht es nur nach,** wenn dort der Hauptbranch liegt, nichts geändert ist und niemand arbeitet, und nur mit `--ff-only`. Die eigene Kopie des Boards (Spec 3.10) hält das nicht auf. Sonst steht da, dass er zurückliegt. Das Zusammenführen ist trotzdem fertig.
- **Hooks und Anmeldung des Nutzers gelten.** Ohne den Hook von Git LFS fehlten große Dateien bei `origin`. Nach einem Kennwort fragt Git nie, dann scheitert es und sagt, warum. Eine gemerkte Konfliktlösung (`rerere`) wendet es nicht an.
- **Je Büro eines zugleich.** Der zweite Klick erfährt, wofür schon eines läuft.

Verworfen: im Hauptordner zusammenzuführen (dort arbeitet die Leitung), `git merge-tree` ohne Ordner (dann gäbe es nichts zu prüfen) und die Schnittstelle des Dienstes (die Projekte liegen teils ohne Pull Requests auf einem Forgejo, und die Zugänge lesen nur).

## Folgen

- Wiederholt: Was schon im Hauptbranch ist, wird nur noch an der Karte vermerkt. Vertauscht: Jeder Versuch beginnt beim neuesten `origin`. Gleichzeitig: Je Büro eines; pusht ein anderer Rechner, lehnt der Server unseren Push ab. Abgebrochen: Vor dem Push bleibt nichts, danach hilft die Notiz.
- Ein abgebrochener Versuch hinterlässt im `.git` des Projekts Objekte, auf die nichts zeigt. Git räumt sie selbst weg.
- Ohne Verbindung (Spec 3.16) weiß das Büro nichts von offenen Pull Requests. Führt es dann einen Branch zusammen, schließt der Dienst den Pull Request meist selbst als zusammengeführt.
- Ob ein Hauptbranch geschützt ist, erkennt es an den Worten von GitHub, Forgejo und GitLab. Andere Ablehnungen zeigt es wörtlich.
- Der Prüfbefehl beginnt in einem frischen Ordner. Was nicht committet ist, etwa der Import von Godot oder `node_modules`, muss er selbst herstellen.
- Weiß das Reflog nichts mehr, etwa weil der Branch hier erst nach dem „gut“ entstand, bleibt nur das Datum des Commits.
- Was der Prüfbefehl im Hintergrund lässt, beendet das Büro. Unter Windows entgeht ihm ein Prozess, dessen Vorgänger schon wieder weg war, bevor es ihn sah; er kann den eigenen Ordner bis zum nächsten Klick offen halten. Ein Job-Objekt schlösse die Lücke und bräuchte eigenen Windows-Code.
- `shared/git.py` liest weiter nur. Geschrieben wird allein in `git/adapters/git_bench.py`.
