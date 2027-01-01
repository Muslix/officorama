# ADR 0078: Das Repo wird öffentlich, unter MIT, und die CI wechselt dabei zu GitHub

- Status: angenommen
- Datum: 2026-12-31
- Ergänzt: [ADR 0001](0001-schlankes-geruest.md) (wo die CI läuft)

## Kontext

Der Nutzer will Officorama veröffentlichen. Bisher laufen die Prüfungen auf seinem Server und seinem PC, und in Pull Requests steht, was nur ihn angeht. In einem öffentlichen Repo kann jeder einen Pull Request öffnen, und sein Code läuft dann in der CI.

**Was immer gilt:** Fremder Code läuft nie auf einem Rechner des Nutzers. Öffentlich wird das Repo nur auf sein Wort (gegeben am 01.01.2027).

## Entscheidung

- **Ein neues Repo statt des alten** (Nutzer, 01.01.2027). `Muslix/officorama` beginnt mit dem geprüften Stand als erstem Commit. In der Historie, in Pull Requests und in CI-Protokollen des alten stand, was nur den Nutzer angeht, und bei GitHub bliebe es auch nach dem Bereinigen sichtbar. `Muslix/teambuero` bleibt privat liegen: Von dort holt sich eine ältere Version noch ihr letztes Update ([ADR 0085](0085-name-officorama.md)). Nummern wie „TB-62“ und „#95“ in der Doku stammen von dort.
- **Nach außen Englisch** (Nutzer, 01.01.2027): README, Anleitung, CONTRIBUTING, Titel der Pull Requests und damit die Releases ([ADR 0001](0001-schlankes-geruest.md)). README und Anleitung gibt es auch auf Deutsch. Spezifikation, Entscheidungen und Kommentare bleiben deutsch: Sie sind für die, die daran arbeiten, und eine zweite Fassung liefe auseinander.
- **Regeln für Agenten liegen nicht im Repo** (Nutzer, 01.01.2027), weder `CLAUDE.md` noch `.claude`; `ci.sh pruefungen` prüft es. Was für jeden gilt, steht in [docs/development.md](../development.md).
- **Bilder** für README und Anleitung macht `scripts/pictures.py` aus der Vorführung, nie jemand von Hand: So zeigen sie nur Erfundenes.
- **MIT-Lizenz.** Was davon abweicht, steht in [docs/lizenzen](../lizenzen/README.md). `LICENSE` liegt auch im Zip des Releases.
- **Ob das Repo privat ist, entscheidet, wo die CI läuft** (`github.event.repository.private` in jedem `runs-on`). Mit dem Öffnen wechselt sie von selbst, ohne Commit und ohne dass jemand an eine Variable denken muss. Windows läuft dann auf einem Rechner von GitHub, weiter erst nach dem Merge. Solange es privat ist, bleibt Windows allein beim PC, denn dort kostete bei GitHub jede Minute Geld.
- **Der Wechsel im Workflow schützt nicht vor Fremden.** Ein Pull Request bringt seinen eigenen Workflow mit und kann `runs-on: self-hosted` hineinschreiben. Sicher ist nur, dass das Repo keinen eigenen Runner mehr hat: **zuerst abmelden, dann öffnen.** Das neue Repo hatte nie einen. Dazu startet die CI für Leute von außen erst nach einer Freigabe.
- **Rechte je Job.** Oben steht `permissions: {}`, jeder Job nennt seine. Schreiben darf nur `changelog`, und der läuft nie im Pull Request. Fremde Aktionen stehen auf einem festen Commit. Beides und den Wechsel prüft `tests/unit/test_workflows.py`.
- **`scripts/check_private.py` sucht nach Privatem.** In `ci.sh pruefungen` nur im jetzigen Stand; mit `--alles` in der ganzen Historie, in Pull Requests, Releases, CI-Protokollen und Bildern, vor dem Öffnen von Hand. Private Namen bekommt es aus einer Datei außerhalb des Repos, sonst verriete die Liste, was sie schützen soll.

## Folgen

- Die Suche erkennt Muster und genannte Wörter. Was sie nicht kennt, findet sie nicht: Bilder und Texte sieht sich vor dem Öffnen zusätzlich ein Mensch an.
- Auch frühere Datei- und Ordnernamen und jeder Versuch eines CI-Laufs gehören zur Suche. Dateien, die kein Text sind, durchsucht sie nicht, sondern zählt sie auf.
- Branches geschlossener Pull Requests (`refs/pull/*`) und die Bearbeitungen ihrer Texte bleiben bei GitHub sichtbar, auch wenn jemand die Historie bereinigt.
- Auf den Rechnern von GitHub sind Chromium und seine Bibliotheken jedes Mal neu zu laden; die Abnahme dauert dort länger.
