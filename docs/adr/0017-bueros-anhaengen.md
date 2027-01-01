# ADR 0017: Büros anhängen, wechseln und alle zugleich sehen

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Ein neues Projekt soll in zehn Sekunden sein Büro haben. Der Browser darf aber keinen Pfad eines Ordners verraten, die Einstellungen darf der Nutzer weiter von Hand schreiben, und ein Netzlaufwerk ohne Server
lässt jede Frage nach einem Ordner bis zu einer Minute hängen.

## Entscheidung

- **Der Server zeigt den Ordnerdialog,** nicht die Seite: Server und Browser laufen auf demselben PC. Es ist der Dialog von Windows (`IFileOpenDialog`) über `ctypes`, ohne neue Abhängigkeit. Er läuft in einem eigenen
  Thread, auf den beim Beenden niemand wartet. Ein unsichtbares Fenster, das immer vorn ist, holt ihn vor den Browser. Es gibt höchstens einen zugleich.
- **Vorschläge kommen aus den Protokollen.** Aus dem Namen eines Ordners unter `~/.claude/projects` lässt sich der Pfad nicht zurückrechnen, er steht aber als `cwd` in den Zeilen. Gelesen werden je Projekt nur 64 KB vom Anfang und
  vom Ende des neuesten Protokolls, und nur, wenn der Nutzer „Büro eröffnen“ aufklappt oder noch kein Büro hat.
- **Eine Änderung an den Einstellungen ist Lesen, Ändern und Schreiben unter einer Sperre** (`Settings.change_offices`), geschrieben über eine zweite Datei. Zwei Änderungen zugleich gehen beide ein, ein Abbruch lässt die alte
  Datei stehen, und eine Datei, die das Programm nicht versteht, ändert es nicht.
- **Ob ein Ordner da ist,** fragt je Ordner ein eigener Thread (`Folders`). Antwortet er nicht in zwei Sekunden, gilt der Ordner als nicht da. Ein hängendes Laufwerk hält so weder die Quelle noch die anderen Büros auf.
- **Die Wandfarbe steht in den Einstellungen.** Ein neues Büro bekommt die erste, die noch keines hat, ab dem siebten die seltenste. Schließt ein anderes, bleibt seine Farbe, wie sie ist.
- **Welches Büro zu sehen ist, merkt sich der Browser** (`place.mjs`, `localStorage`), nicht die Adresse. Ein Wechsel ist kein Eintrag im Verlauf, sonst dürfte das Fenster sich nicht selbst schließen (ADR 0014).
- **Gezeichnet wird nur, was zu sehen ist.** `Room` ist ein Raum auf seinem Canvas; das Büro zeigt einen, das Gebäude einen je Kachel. Das Gebäude zeichnet reihum, höchstens 8 ms je Bild, und nur Kacheln im sichtbaren Teil.
  Stand, Verbrauch und „wartet auf dich“ kommen für alle Büros vom Server und hängen daran nicht.

## Folgen

- Mit zwanzig Büros kostet ein Bild des Gebäudes hier 5 ms, das Büro allein 4 ms. Reicht die Zeit nicht für alle Kacheln, bewegen sich alle etwas langsamer, keine bleibt stehen.
- Wer ein Büro betritt, findet alle schon an ihrem Platz. Gänge, die in der Zwischenzeit begonnen hätten, holt niemand nach.
- Der Dialog ist nur unter Windows zu prüfen (`tests/windows/test_windows_folder_dialog.py`). In der Vorführung „wählt“ er den ersten Vorschlag, sonst fehlt der Knopf, und es bleibt das Feld für den Pfad.
- Projekte in WSL lehnt das Büro ab: Ihre Sitzungen stehen nicht in der Liste, die es liest.
