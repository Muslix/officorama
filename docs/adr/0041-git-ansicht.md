# ADR 0041: Die Git-Ansicht fragt erst, wenn sie offen ist, und schreibt nie ins Repo

Stand: 2026-12-29, TB-60. Das Zusammenführen auf Knopfdruck regelt seit TB-117 [0063](0063-das-buero-fuehrt-zusammen.md); die Ansicht selbst liest weiter nur. Alte Branches aufholen zu lassen kam mit TB-119 dazu ([0066](0066-dem-hauptbranch-folgen.md)).

## Kontext

Der Nutzer will ohne Terminal sehen, welche Branches es gibt, wem sie gehören, was noch nicht zusammengeführt oder gesichert ist und was weg kann. Die Runde alle 30 Sekunden ([0012](0012-git-lesen.md), [0030](0030-ueberschneidungen.md))
ist knapp bemessen: Jeder Aufruf startet unter Windows ein Programm. In seinem Projekt liegen 16 Branches und Hunderte Commits.

## Entscheidung

- **Die Zahl an der Wand kostet keinen Aufruf.** Welche Branches es gibt und welche nicht in `main` sind, weiß die Runde schon. Alles Teure (vor und hinter, `origin`, Merge-Probe gegen `main`, Verlauf) fragt nur die offene Ansicht.
  Antworten zu einem Paar aus zwei Commits ändern sich nie und bleiben gemerkt.
- **Die offene Ansicht fragt neu, wenn sich `git.aenderung` im Stand ändert.** Ein eigener Takt wäre doppelte Arbeit. Neues steht darum bis zu 30 Sekunden später da.
- **Übernommen ohne `--merged`.** Nach einem Squash kennt Git die Commits nicht. Ergibt die Merge-Probe genau den Baum von `main`, ist alles da. Hat `main` dieselben Stellen danach geändert, meldet die Probe einen Konflikt; dann gilt der
  Branch als übernommen, wenn jede seiner Dateien in den letzten 1.000 Commits von `main` schon einmal genau so stand und danach nichts davon zurückgenommen wurde. Das erkennt es daran, dass eine Datei wieder dasteht wie vor dem Branch, oder am Titel „Revert …“. Das kostet mehr und läuft nur in der Ansicht; die Wand übernimmt ihr Ergebnis.
  Im Zweifel steht ein Branch unter „wartet“, nie unter „kann weg“.
- **Kein Objekt im Repo.** Die Merge-Probe schreibt in einen eigenen Ordner außerhalb, wie in 0030. Kein `fetch`: `origin` ist, was dieser Rechner zuletzt davon sah. Programme, die im Repo für Vergleiche eingetragen sind, laufen nicht.
- **Kennungen und Pfade aus der Adresse** gehen nie als Option an Git: Eine Kennung sind nur Hexziffern, ein Pfad gilt wörtlich.
- **Bilder aus dem Commit, nicht aus der Mediathek.** Die kennt nur, was jetzt im Hauptordner liegt, und fast alles entsteht in Branches. Welche Arten es gibt und als was der Browser sie bekommt, sagt aber dieselbe Liste
  ([0039](0039-mediathek.md)).
- **Eingreifen nur über die Leitung.** „Zusammenführen lassen“ und „Aufräumen lassen“ bereiten eine Nachricht vor. Glatte Branches geprüfter Karten führt das Büro auf Knopfdruck selbst zusammen ([0063](0063-das-buero-fuehrt-zusammen.md)). Was nur als Squash übernommen ist, steht darin für sich, denn dort braucht es `git branch -D`, und vorher soll jemand nachsehen.
- **Keine Bibliothek für das Bild.** Die Spuren rechnet `branches.mjs`, gezeichnet wird SVG je Zeile.

## Folgen

- Wer den Bildschirm nie anklickt, merkt nichts. Ist die Ansicht offen, kostet eine Änderung je Branch, der sich bewegt hat, eine Merge-Probe.
- Vor der ersten geöffneten Ansicht kann die Wand Branches mitzählen, die nach einem Squash weitergeändert wurden.
- Pull Requests und Prüfungen stehen seit TB-61 im zweiten Reiter ([0059](0059-pull-requests.md)). Erst sie fragen das Netz; alles hier Beschriebene bleibt ohne.
- Nimmt jemand einen Squash von Hand zurück, ohne „Revert“ im Titel und zusammen mit anderen Änderungen an derselben Datei, merkt das Büro es nicht. Darum steht in der Nachricht, vor `-D` erst nachzusehen.
