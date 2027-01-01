# ADR 0046: Einstellungen an einem Ort

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Was sich einstellen ließ, lag verstreut: Schalter in der Leiste, Modelle in der Karte, der Ordner für Sicherungen in ihrer Ansicht, `gemeinsame_dateien` nur in der Datei. Helligkeit, Bewegung und Ton merkte sich der Browser, alles andere der Server.
Weitere Schalter kommen mit fast jedem Item.

**Was immer gilt:** Eine unverständliche oder neuere `einstellungen.json` wird nie überschrieben. Unbekannte Felder bleiben stehen.

## Entscheidung

- **Eine Liste** (`buero/domain/known_settings.py`) sagt je Einstellung Schlüssel, Bereich, Art mit Grenzen, Name, Erklärung und Voreinstellung. Prüfung, Speichern, die Zeile in der Ansicht, Suche, Zurücksetzen und die Datei zum Mitnehmen entstehen
  daraus. Die Seite kennt nur die sieben Arten, keine einzelne Einstellung. Wer mehr auslöst als ein Speichern (Sprache, Ordner für Sicherungen, Autostart, Kopie ins Projekt), steht zusätzlich in `Preferences`.
- **Der Schlüssel ist das Feld in der Datei.** Die alte Datei gilt darum ohne Umbau weiter. `fassung` gibt es für den Tag, an dem sich der Aufbau wirklich ändert; neue Einstellungen ändern sie nicht.
- **Gespeichert wird nur, was abweicht,** und je Büro nur, was sich geändert hat. `kept_json.py` vergleicht, was in der Datei steht, was das Büro davon verstand und was jetzt gilt,
  und schreibt nur den Unterschied, bis in den einzelnen Eintrag. Wer das Modell des Büros ändert, verliert so weder eine Rolle mit einem Aufwand, den erst ein neueres Officorama kennt, noch ein Feld, das es in eine Vorlage schrieb. Jedes neue Feld kommt dort in die Beschreibung `OFFICE_SHAPE` und mit einem Beispiel in `tests/unit/test_brought_offices.py`: Der Test dort wird rot, wenn es beim Einlesen weder ankommt noch gemeldet wird.
  Gelesen werden muss danach genau das Gespeicherte: Galt ein alter Wert nur nicht, weil daneben etwas Unverständliches stand oder die Liste schon voll war, und gälte er jetzt, fällt er weg (TB-128). Was niemand versteht, bleibt auch dann.
- **Der Server merkt sich alles, auch was nur die Seite braucht.** Die Seite bekommt es schon mit dem HTML, damit sie nicht erst hell und dann dunkel erscheint, und danach mit jedem Stand. `aenderung` zählt hoch: Ein Stand von vor dem eigenen Klick
  dreht ihn nicht zurück, und zwei Fenster zeigen am Ende beide das Letzte. Sie zählt jedes Speichern in der Datei, gleich von wo: Kein Teil des Programms muss die Ansicht eigens benachrichtigen.
- **Der Ton gilt damit in jedem Fenster, klingen darf nur eines.** Die Fenster einigen sich über eine Sperre des Browsers (`navigator.locks`), wer es ist. Früher klangen zwei Fenster zugleich, sobald beide neu geladen waren.
- **Was der Browser sich früher merkte, bringt die Seite einmal hin** und löscht es dort erst, wenn es gespeichert ist. Bricht es dazwischen ab, versucht sie es beim nächsten Öffnen noch einmal. In die Vorführung zieht nichts um, ihr Gedächtnis endet mit ihr.
- **Ist unklar, wie lange Sicherungen bleiben sollen, geht keine.** Der Nutzer könnte mehr gewollt haben als die Voreinstellung.
- **Den Autostart merkt sich nur Windows.** Es ist dieselbe Verknüpfung wie die von `scripts/verknuepfung.ps1`; das Büro sieht nach, ob sie da ist.
- **Zum Mitnehmen kommt nur, was angemeldet ist.** So kann nie ein Schlüssel in die Datei geraten, den ein anderer Teil des Programms danebenlegt. Beim Einlesen ändert die Datei nur, was sie nennt, je Eintrag: Eine ältere
  Datei, die keine Teams kennt, löschte sonst alle (`brought_offices.py`). Darum steht beim Mitnehmen auch die Voreinstellung darin, wo sie gilt. Vorhandene Büros bekommen keine Rollen: Das legt Übergaben an und benennt Karten um
  ([ADR 0074](0074-rollen-am-board.md)). Die Kopie ins Projekt schaltet nur ihr eigener Schalter ein, denn sie schreibt ins Projekt.

Verworfen: alles auf einmal mit einem Knopf „Speichern“ (zwei Fenster überschrieben einander), und eine zweite Datei für die Seite (dann gäbe es wieder zwei Orte).

## Folgen

- Ein neuer Schalter ist eine Anmeldung und zwei Texte je Sprache. Zustellen (TB-58) und Verbindungen (TB-61) melden sich mit ihren Items an. Was auf dem Tisch einer Rolle steht, gehört zur Zeile „Rollen“, die in die Ansicht „Team“ führt.
  „Verbindungen“ gehört zu jedem Büro. Die Diagnose ([ADR 0045](0045-diagnose.md)) hat eine eigene Ansicht, „Über“ führt dorthin.
- Eine Einstellung mit Zugangsdaten gehört nicht in diese Liste, sonst stünde sie in der Datei zum Mitnehmen.
- Ein älteres Officorama lässt neue Felder stehen, versteht sie aber nicht.
