# ADR 0085: Das Programm heißt Officorama

- Status: angenommen
- Datum: 2026-12-31, der alte Name ganz entfernt am 2027-01-01
- Ergänzt: [ADR 0014](0014-starten-und-beenden.md) (Startdatei, Fenstertitel), [ADR 0058](0058-fassungen.md) (Zip und Repo), [ADR 0034](0034-sicherung.md) (Kopie im Projekt)

## Kontext

Der Arbeitsname war ein deutsches Wort mit Umlaut. Vor dem Öffnen des Repos ([ADR 0078](0078-offenes-repo.md)) hat TB-70 ihn geprüft: Ein öffentliches Projekt mit fast derselben Idee heißt genauso, und Englischsprachige können ihn weder tippen noch sicher aussprechen. Von acht geprüften Namen wählte der Nutzer am 31.12.2026 „Officorama“ (Office und Panorama): in beiden Sprachen verständlich, in DPMAregister, PyPI, npm und auf GitHub ohne Treffer. Das war eine Vorprüfung, keine Rechtsberatung.

## Entscheidung

**Überall steht derselbe Name:** Oberfläche, Paket und Befehl `officorama`, MCP-Server, Datenordner `%LOCALAPPDATA%\Officorama`, Schlüsselspeicher `Officorama:<Server>`, Zip am Release, Marken in Dateien und Repo `Muslix/officorama`. „Das Büro“ bleibt das Wort für den Raum.

**Die Startdatei heißt `start_officorama.bat`** (Nutzer, 01.01.2027): englisch, ohne Leerzeichen und Umlaute. So lässt sie sich in jeder Konsole ohne Anführungszeichen tippen.

**Den Arbeitsnamen kennt das Programm nicht mehr** (Nutzer, 01.01.2027). Ein paar Tage lang fand es unter ihm noch Datenordner, Verknüpfungen, Tokens und das alte Paket. Die einzige Installation, die es so gab, ist umgezogen.

## Folgen

- Wer v0.25.0 als Ordner mit `git clone` hat, findet nach `git pull` nur noch die neue Startdatei. Eine Verknüpfung auf die alte legt `scripts/verknuepfung.ps1` neu an.
- Wer aus dem Programm aktualisiert, merkt davon nichts: Sein Ordner und seine Startdatei bleiben, wie sie sind ([ADR 0058](0058-fassungen.md)).
