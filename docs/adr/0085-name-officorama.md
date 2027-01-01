# ADR 0085: Das Programm heißt Officorama, der alte Name führt weiter hinein

- Status: angenommen
- Datum: 2026-12-31
- Ergänzt: [ADR 0014](0014-starten-und-beenden.md) (Startdatei, Fenstertitel), [ADR 0058](0058-fassungen.md) (Zip und Repo), [ADR 0034](0034-sicherung.md) (Kopie im Projekt)

## Kontext

Das Programm hieß „Teambüro“. Vor dem Öffnen des Repos ([ADR 0078](0078-offenes-repo.md)) hat TB-70 den Namen geprüft: Ein öffentliches Projekt mit fast derselben Idee heißt genauso, und Englischsprachige können ihn weder tippen noch sicher aussprechen. Von acht geprüften Namen wählte der Nutzer am 31.12.2026 „Officorama“ (Office und Panorama): in beiden Sprachen verständlich, in DPMAregister, PyPI, npm und auf GitHub ohne Treffer. Das war eine Vorprüfung, keine Rechtsberatung.

**Was immer gilt:** Die Installation des Nutzers startet weiter, auch über seine alte Verknüpfung und den alten Autostart. Es gibt genau einen Datenordner, und kein Board, Verlauf oder Schlüssel geht verloren.

## Entscheidung

Umbenannt wird in drei Schritten, denn eine ältere Version startet die neue und laufende Sitzungen kennen alte Pfade ([ADR 0058](0058-fassungen.md)):

| Schritt | Was umzieht |
| --- | --- |
| 1, TB-183 | alles, was man liest: Oberfläche, Fenstertitel, Diagnose, Texte an Sitzungen, Doku, Startdatei und Verknüpfung |
| 2, TB-184 | Paket und Befehl `teambuero`, der MCP-Server ([ADR 0088](0088-bruecke-vom-alten-namen.md)) |
| 3, TB-185 | Datenordner für neue Installationen, Schlüsselspeicher, Repo und Zip beim Aktualisieren, Marken in Dateien |

Die Doku nennt in Pfaden den neuen Datenordner. „Das Büro“ bleibt das Wort für den Raum. Das Repo `Muslix/officorama` entstand erst beim Öffnen, neu und ohne die Historie ([ADR 0078](0078-offenes-repo.md)); nichts hier hängt davon ab.

Was vom alten Namen im ersten Schritt weiter gilt:

- **`Teambüro starten.bat` ruft nur `Officorama starten.bat` auf,** mit allen Angaben. Verknüpfungen und Autostart zeigen auf sie.
- **`Teambüro.lnk` im Autostart zählt als eingeschaltet,** und Ausschalten entfernt sie. Das gilt, wenn ihr Ziel und ihr Ordner dieses Büro sind, gleich mit welchen Angaben: Bei belegtem Port rät die README selbst zu `--port`. Eine andere mit diesem Namen gehört dem Nutzer und bleibt, im Autostart wie auf dem Desktop. Legt `verknuepfung.ps1` eine neue an, auch für das Büro, übernimmt die neue die Angaben, und die alte geht erst danach weg. Bricht es dazwischen ab, liegen kurz beide da; Ausschalten nimmt beide, Einschalten lässt eine.
- **Ein Fenster mit dem alten Titel ist auch unseres:** Beim Update kann noch eines offen sein, das sich nicht neu geladen hat.
- **Den alten Verweis in `AUFGABEN.md`** erkennt das Büro weiter als seinen eigenen, ebenso die alten Vorlagen für `UEBERGABE.md`. Sie stehen schon in Projekten.

Im dritten Schritt gilt: **Neues entsteht unter dem neuen Namen, und was es schon gibt, bleibt, wo es ist.**

- **Der Datenordner zieht nicht um.** Gibt es `%LOCALAPPDATA%\Teambuero`, bleibt er in Gebrauch, sonst entsteht `%LOCALAPPDATA%\Officorama`. Laufende Sitzungen, `fassung.txt` und die vorige Version kennen den alten Pfad. Die Regel steht zweimal, in `own_folder()` und in `Officorama starten.bat`, denn die läuft vor dem Programm. Gibt es beide, gilt der alte: So sind sich alle Versionen einig, und `Officorama` bleibt unberührt liegen. Ein Büro entscheidet einmal je Lauf und wechselt nicht, wenn der alte daneben entsteht.
- **Tokens im Schlüsselspeicher** legt das Büro unter `Officorama:<Server>` ab und liest `Teambuero:<Server>`, wenn es dort keins gibt. Trennen löscht beide, den alten zuerst: Bricht es dazwischen ab, gilt nie wieder ein altes Token.
- **Beim Aktualisieren fragt es zuerst `Muslix/officorama`,** und nur bei „gibt es nicht“ `Muslix/teambuero`. Geladen wird von dort, wo die Releases standen. Am Release hängt dasselbe Zip unter beiden Namen, denn eine Version von vor diesem Schritt sucht nur `teambuero-<Version>.zip`.
- **Marken in Dateien:** Die Datei mit den Einstellungen und `BOARD.md` entstehen mit dem neuen Namen, der alte wird weiter erkannt. Eine `BOARD.md` von früher behält ihre erste Zeile, sonst hielte die vorige Version sie nach dem Zurückgehen für fremd.
- **Zusammengeführt wird in `officorama-merge-…`.** Was eine ältere Version unter `teambuero-merge-…` liegen ließ, räumt das Büro weiter auf, und ihre Notiz über einen angekommenen Push gilt.

Verworfen: den Datenordner umbenennen oder kopieren (laufende Sitzungen schrieben weiter in den alten) und einen Verweis vom neuen auf den alten legen (zwei Wege zu denselben Datenbanken).

Alles andere sperren `scripts/check_texts.py` (in keinem Katalog steht noch „Teambüro“) und `tests/unit/test_name.py`, das die Dateien nennt, in denen der alte Name noch stehen darf.

## Folgen

- Wer über das Büro aktualisiert, behält seinen Ordner, wie er ist. Dort liegt nur die alte Startdatei, und „Mit Windows starten“ legt noch „Teambüro“ an, denn das Skript kommt aus diesem Ordner. Beides startet die geltende Version. Erst `git pull` bringt die neuen Namen dorthin.
- Geht der Nutzer auf eine Version vor der Umbenennung zurück, kennt die den neuen Titel nicht. Hat sich das offene Fenster noch nicht neu geladen, öffnet sie ein zweites.
- Einstellungen, die eine ältere Version herausgab, lassen sich weiter einlesen. Umgekehrt nicht: Eine Version von vor TB-185 hält eine neue Datei für fremd.
- Wer nach TB-185 ein Projekt neu verbindet oder erstmals eine Kopie ins Projekt legen lässt und dann auf eine Version davor zurückgeht, muss dort neu verbinden, und die Kopie steht still, bis er wieder aktualisiert. Verloren geht nichts.
- Startet jemand auf einem neuen PC eine Version von vor TB-185, legt sie `Teambuero` an, und danach gilt dieser Ordner. Die Daten in `Officorama` sind noch da: Löscht er bei geschlossenem Büro den neuen `Teambuero`, gelten sie wieder.
- Das zweite Zip kann weg, wenn keine Installation mehr eine Version von vor TB-185 hat.
- `CHANGELOG.md` und alte Releases behalten den Namen, unter dem sie erschienen.
