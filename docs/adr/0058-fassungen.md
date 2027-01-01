# ADR 0058: Jede Version in ihrem eigenen Ordner, umgeschaltet mit einer Datei

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Bisher holte der Nutzer Neues mit `git pull`. Das ersetzt den Code unter laufenden Sitzungen, die `.venv` entsteht neu, und klappt etwas nicht, steht das Büro. Gewünscht ist ein Klick vor und ein Klick zurück, während Claude-Sitzungen weiterlaufen: Sie rufen bei jedem Schritt Hook und Board auf, mit Pfaden, die sie seit ihrem Start kennen.

**Was immer gilt:** Zu jedem Zeitpunkt gilt genau eine vollständige Version, auch wenn mittendrin der Strom ausfällt.

## Entscheidung

- **Bezug aus dem eigenen Repo, über `gh`.** Bis zum 01.01.2027 war es privat, und die Releases sah nur, wer dafür angemeldet war. Seit es öffentlich ist ([ADR 0078](0078-offenes-repo.md)), genügt jedes Konto bei GitHub. `gh` hat die Anmeldung schon und hält sie im Tresor von Windows; das Büro kennt weder Kennwort noch Schlüssel. Das Repo steht fest im Code, unter seinem neuen und seinem alten Namen ([ADR 0085](0085-name-officorama.md)), `GH_HOST` und `GH_REPO` zählen nicht. Verworfen: ein eigener Schlüssel in den Einstellungen (ein Geheimnis mehr, das jemand erneuern muss) und `git pull` im Ordner des Nutzers (kein Weg zurück, und seine Änderungen darin stören).
- **Am Release hängt ein Zip und seine Prüfsumme** (`scripts/publish.py`), beides seit der Umbenennung unter zwei Namen ([ADR 0085](0085-name-officorama.md)). Es ist ein Entwurf, bis alles oben ist. Die Prüfsumme liegt am selben Ort wie das Zip: Sie schützt vor halben und beschädigten Dateien, nicht vor jemandem, der in das Repo schreiben darf.
- **Jede Version bekommt einen eigenen Ordner** unter `%LOCALAPPDATA%\Officorama\fassungen`, mit eigener `.venv`, von Anfang an unter ihrem endgültigen Namen, denn eine `.venv` lässt sich nicht verschieben. Sie muss einmal die Vorführung zeigen, bevor sie gelten darf (Marke `fertig`).
- **Welche gilt, steht in `fassung.txt`.** Umschalten heißt, diese eine Datei zu ersetzen. `Officorama starten.bat` liest sie, ebenso Hook und Board jeder laufenden Sitzung: Bei jedem Aufruf sehen sie nach und reichen an die geltende Version weiter (`shared/pointer.py`, im Hook noch einmal, weil er ohne das Paket läuft). Fehlt die Datei, gilt der Ordner, aus dem jemand startet. Der Ordner des Nutzers bleibt, wie er ist; Verknüpfungen zeigen weiter dorthin.
- **Umschalten macht ein kleines Skript** (`fassung/adapters/switch.py`) mit dem Python, das ohne `.venv` auskommt. Es wartet, bis das Büro zu ist, schaltet um, startet die andere Version und fragt sie nach ihrem Stand. Kommt sie nicht, dreht es alles zurück und startet die alte. Das Büro selbst kann das nicht, denn es muss sich dafür beenden.
- **Beim Zurückgehen kommt nur zurück, was sonst niemand lesen könnte.** Vor jedem Wechsel sichert das Büro `board.db`, `verlauf.db` und alle eigenen `.json` und schreibt dazu, welchen Aufbau die laufende Version kennt. Hat sich der Aufbau einer Datei seitdem geändert, ersetzt die Sicherung sie, und die jetzige bleibt daneben (`board.danach.db`). Sonst bleibt alles, wie es ist, und nichts geht verloren. Verworfen: immer alles zurückholen (kostete bei jedem Rückweg die Arbeit seit dem Update) und Umbauten rückwärts (je Schritt ein zweiter, den niemand übt).
- **Erst der Zeiger, dann die Daten.** Sonst öffnete ein Aufruf aus einer Sitzung die zurückgeholte Datei noch mit der neuen Version und baute sie gleich wieder um.
- **Nie, während jemand startet:** Eine frisch bestellte Sitzung soll ihren ersten Aufruf nicht in den Wechsel hinein machen, und das Büro soll wissen, wen es erwartet. Darum hat das Starten eine Tür, die nur zugeht, wenn niemand unterwegs ist, und zu bleibt, bis das Büro endet.
- **`verbrauch.db` fehlt in der Sicherung:** Passt ihr Aufbau nicht, baut jede Version sie aus den Protokollen neu, auch beim Update.

## Was bei Störungen geschieht

| Fall | Folge |
| --- | --- |
| zweimal gedrückt, zwei Fenster | der zweite Klick bekommt eine Absage |
| ein anderes Fenster hat umgeschaltet | jede offene Seite fragt nach der Version, sobald sie wieder verbunden ist, und lädt sich neu |
| abgebrochen beim Laden, Einrichten, Ausprobieren | die alte läuft; beim nächsten Mal beginnt die halbe Version von vorn |
| Strom weg vor oder nach dem Zeiger | es gilt die alte oder die neue, ganz |
| Strom weg zwischen Zeiger und Daten (nur beim Rückweg) | die alte Version sagt „von einem neueren Officorama“; Sicherung und jetziger Stand liegen beide da |
| neue Version startet nicht | die alte läuft wieder, mit ihren Daten |
| Büro gleich nach dem Wechsel geschlossen | die neue gilt |

## Folgen

- **Ein neuer Aufbau einer Datei zählt ihre Nummer hoch** und steht in `open_installations` (`__main__.py`). Ohne neue Nummer hält der Rückweg die Datei für lesbar.
- **Der Aufruf bleibt:** `python -m officorama start`, vor der Umbenennung `python -m teambuero start` ([ADR 0088](0088-bruecke-vom-alten-namen.md)), mit `--port`, `--fenster`, `--nach-update` und `--vorfuehrung` kennt jede Version, ebenso `/health`, `/`, `/api/stand` und den Aufbau von `fassung.txt`. Damit startet die eine die andere.
- Was `src/` außerhalb seiner selbst braucht, muss in der Liste in `scripts/publish.py` stehen.
- Der Weg zurück reicht eine Version weit. Eine Version, zu der niemand zurückgeht, verliert ihre Pakete; den Code behält sie 30 Tage, falls eine alte Sitzung noch auf ihn zeigt.
- Releases bis `v0.12.0` haben kein Zip. Das erste Mal kommt diese Funktion noch mit `git pull`.
- Nach außen geht das Büro sonst nur für Pull Requests, wenn der Nutzer sie einschaltet ([ADR 0002](0002-nur-dieser-rechner.md)).
