# ADR 0061: Jedes Büro hat eine eigene Sprache

- Status: angenommen; seit [ADR 0086](0086-team-ohne-dateien.md) entstehen keine Team-Dateien mehr, und `ABLAUF.md` sagt nichts mehr über die Sprache
- Datum: 2026-12-29

## Kontext

Seit [ADR 0024](0024-zwei-sprachen.md) spricht die Oberfläche Deutsch und Englisch. Rollen, Team-Dateien und Board blieben deutsch, einiges an die Sitzungen folgte der Oberfläche: Ein deutsches Projekt bekam englische Aufträge, sobald
der Nutzer umschaltete, und ein englisches ließ sich gar nicht führen.

**Was immer gilt:** Ein Projekt, an dem niemand etwas umstellt, verhält sich wie vorher. Ein Wechsel der Sprache benennt keine Rolle, keine Karte und keine Datei um.

## Entscheidung

- **Zwei Sprachen, zwei Fragen.** Was der Nutzer liest, folgt der Oberfläche. Was in das Projekt oder an eine Sitzung geht, folgt dem Büro (`sprache` je Büro, „Sprache im Projekt“): erster Satz, Aufträge aus den fertigen Vorlagen und aus „Branches“, Meeting, Feierabend,
  Bitte um die Übergabe, Antworten, Nachricht zu geänderten Rollen, Vorschläge der Warnungen, die ersten Regeln eines Teams, Einstieg und Werkzeuge des Boards, `BOARD.md`. Im Server heißt das `speaking(office.language)`, auf der Seite `textFor(office, …)`.
- **Vorgeschlagen wird sie einmal, beim Eröffnen,** aus dem Anfang von `CLAUDE.md`, sonst README. Gezählt werden häufige kurze Wörter, Codeblöcke nicht. Eine muss mindestens doppelt so oft vorkommen, sonst zählt die
  nächste Datei, am Ende die Oberfläche. Danach ändert sie nur der Nutzer: Ein neuer Satz in der README soll kein laufendes Team umstellen. Ein Büro von früher hat keine Angabe und bleibt deutsch.
- **Eine Rolle ist der Name, der im Projekt steht.** `shared/roles.py` nennt nur, wie eine neue heißt und welche zwei Namen dieselbe Aufgabe meinen. Die vorgeschlagenen Rollen eines Büros ohne `ABLAUF.md` behalten die Sprache vom Eröffnen (`rollen.sprache`).
- **Erkannt wird in beiden Sprachen, benannt wie hier.** „You are the lead“ meint in einem deutschen Büro die Leitung. Gibt es beide Namen, gilt der genaue. In einem deutschen Büro zählt ein englischer Name nur, wo es eine solche Rolle hat: „Review“ und „Test“ stehen über
  mancher Wegwerf-Sitzung. „You are the lead developer“ und „If you are the lead“ sagen niemandem, wer er ist.
- **Am Board ist nur die Leitung in beiden Sprachen dieselbe,** denn an ihr hängen Rechte. Karten für andere Rollen gehören genau dem Namen, der daran steht.
- **Dateien heißen in jeder Sprache gleich** (`ABLAUF.md`, `RUECKBLICK.md`), ebenso Werkzeuge und Angaben am Board und das Kennzeichen `[Büro …]`. An ihnen hängen Pfade, Freigaben und laufende Sitzungen. Englisch sind Überschriften, Spalten und Text.
- **Gelesen wird immer beides,** Zeile für Zeile, gleich, was eingestellt ist. Zuerst zählt die deutsche Überschrift, dann die englische: So liest das Büro jede Datei von früher genau wie vorher. „Review“ ist nur dann der Rückblick, wenn kein „Rückblick“ da ist.
- **Eine Sitzung behält die Sprache ihres Starts.** Beschreibungen der Werkzeuge lädt Claude Code nur einmal. Darum steht die Sprache neben ihrem Zugang (`<person>.rolle.json`), und das Board spricht mit ihr so weiter, bis sie neu startet. Was der Nutzer ihr
  schickt, kommt gleich in der neuen.
- **Die englischen Beschreibungen der Werkzeuge stehen in `tools.en.json`,** nur die Texte: Der Aufbau in `tools.json` gilt für beide, sie können nicht auseinanderlaufen.

Verworfen: die Sprache bei jedem Text neu zu erkennen (niemand wüsste, was als Nächstes kommt), Rollen beim Umschalten zu übersetzen (Karten, Ordner und Gespräche hängen am Namen) und englische Dateinamen (zwei Pfade für dieselbe Datei).

## Folgen

- Ein neuer Text an eine Sitzung nimmt `speaking(…)` oder `textFor(…)`, nie die Sprache der Oberfläche. Eine neue Rolle bekommt in `shared/roles.py` zwei Namen und in `static/roles.mjs` denselben Satz für beide.
- Eine neue Überschrift oder Spalte in den Team-Dateien braucht ihren englischen Namen in `markdown.py` oder am `Title`. Geschrieben werden sie nicht mehr, aber zum Übernehmen gelesen: `tests/unit/test_project_language.py` liest englische ohne Warnung. Jedes vorgeschlagene Team und seine ersten Regeln prüft `test_team_founding.py` in beiden Sprachen.
- Die Vorführung mit `--sprache en` hat englische Büros samt Rollen. `test_english.py` nimmt nichts mehr aus.
- Datum und Uhrzeit in den Texten des Boards folgen dem Büro wie jeder andere Satz: `28.12. 12:11` oder `28 Dec, 12:11`, aus `shared/moments.py`. Befehle, Bericht, Ordnerdialog und `Officorama starten.bat` liest der Nutzer, sie folgen der Oberfläche.
