# ADR 0029: Team einrichten schreibt nur, was fehlt

- Status: abgelöst durch [ADR 0086](0086-team-ohne-dateien.md), was das Anlegen von Dateien betrifft: Es entsteht keine mehr. Es gilt weiter, wie der Vorschlag zum Projekt entsteht und wie Rollen heißen dürfen
- Datum: 2026-12-28

## Kontext

„Team einrichten“ (Spec 10) ist die einzige Stelle, an der das Programm in ein Projekt schreibt. Dort arbeiten zur selben Zeit Sitzungen, die dieselben Dateien anlegen können. Eine überschriebene Datei wäre
verlorene Arbeit, denn committet ist sie womöglich noch nicht. Und die Vorlagen müssen genau so aussehen, wie das Büro sie liest (ADR 0007), sonst beginnt ein neues Team mit Warnungen.

## Entscheidung

- **Anlegen heißt `open("xb")`,** nie Schreiben über eine zweite Datei und Umbenennen: Ob es die Datei gibt, prüft das Dateisystem im selben Schritt, in dem es sie anlegt. Gibt es sie, bleibt sie. Ein Verweis ohne
  Ziel gilt als vorhanden.
- **`ABLAUF.md` entsteht zuletzt und ist das Zeichen, dass ein Team eingerichtet ist** (`ablauf` im Stand). Vorher bietet das Büro es an, auch wenn ein Teil schon dasteht, danach antwortet der Server mit 409. So
  braucht ein Abbruch kein Aufräumen: Der nächste Versuch legt dazu, was fehlt.
- **Eine Sperre je Programm** um das Anlegen: Von zwei Anfragen mit verschiedenen Rollen gewinnt eine ganz, die andere bekommt 409.
- **Das Programm löscht nur eine Datei, die es in diesem Augenblick selbst angelegt hat** und nicht zu Ende schreiben konnte, etwa weil die Platte voll ist.
- **Die Art des Projekts erkennt der Server nur an Namen** in den oberen zwei Ebenen, höchstens 500 je Ordner aus höchstens 50 Ordnern. Er öffnet keine Datei, folgt keinem Verweis und lässt Verstecktes, Fremdes und
  Gebautes aus (`node_modules`, `dist`). Es ist nur ein Vorschlag, darum reicht das: Irrt er sich, stellt der Nutzer die Art um. Passen zwei, geht vor, was weiter oben liegt:
  Eine Webseite hat eher ein Spiel in `demo` als ein Spiel eine `package.json` über sich. Auf gleicher Höhe gilt Spiel vor Programm vor Texten, denn Unity legt selbst eine `.sln` an, und Programme haben oft viele Dokumente, umgekehrt ist es selten.
- **Eine Quelle für beide Einstiege.** Auch ein Büro ohne eigene Rollen bietet den Vorschlag an, nicht eine feste Liste aus einem Spieleprojekt. `ProposedRoles` fragt dafür jeden solchen Ordner höchstens alle 30 Sekunden. Der Vorschlag steht nie in `einstellungen.json`: Er ist nur gelesen, und mit der ersten Änderung
  des Nutzers wird die Liste seine eigene. Ist der Ordner nicht da oder noch nicht gelesen, gelten die Rollen der Art „Noch offen“.
- **Anbieten und Erkennen sind zweierlei.** Erkannt wird in jedem Büro jede bekannte Rolle, auch „Industrie“ in einer Webseite. Wer sie hat, behält Namen, Tisch und Karten, und solange steht sie mit zur Auswahl. Sonst verlöre ein Büro, das vor dieser Regel anfing, seine Leute.
- **Auf der Seite liegen die Änderungen des Nutzers über dem Vorschlag,** statt ihn zu ersetzen. So kann die Art oder die Sprache wechseln, ohne dass etwas verloren geht, was er selbst angehakt oder geschrieben hat.
- **Der Satz zu einer Rolle kommt Zeichen für Zeichen wieder heraus,** egal was darin steht (`cell` in `markdown.py`). Maskiert wird nur, wenn ihn das Büro sonst anders läse, denn die Datei lesen auch Menschen. Zeilenumbrüche werden
  Leerzeichen, Steuerzeichen fallen weg. Was `team/` für leer hielte („nichts“, ein Strich), lehnt der Server ab.
- **Rollen bestehen aus Buchstaben, Ziffern, Leerzeichen und Bindestrichen.** Alles andere bedeutet in Tabellen, unter „Wer“ oder in Pfaden etwas. Ordner haben keine Umlaute, keine Namen, die Windows für sich
  behält, und keiner kommt zweimal vor.
- **Jede gewählte Rolle bekommt einen eigenen Platz,** in der Reihenfolge der Tabelle ([ADR 0048](0048-plaetze-und-rollen.md)). Die Vorschau sagt schon, welchen, damit die Farbe in der Ansicht stimmt.
- **Die Vorlagen gibt es auf Deutsch und Englisch,** und zwar in der Sprache des Büros, nicht der Oberfläche ([ADR 0061](0061-sprache-je-buero.md)). Auch der vorgeschlagene Satz, was eine Rolle macht, folgt ihr. Diese Sätze hat nur die Seite: Er ist für das
  Büro freier Text, und am Board steht genau, was der Nutzer im Feld sah.

## Folgen

- `AUFGABEN.md` und `BRETT.md` legt es nicht mehr an: Jedes Team arbeitet am Board ([ADR 0073](0073-jedes-buero-am-board.md)). `RUECKBLICK.md` und `PRUEFUNG.md` auch nicht, seit Meetings und Änderungen dort stehen ([ADR 0077](0077-meeting-mit-moderator.md)). Es entsteht nur noch `ABLAUF.md`; das Anlegen kann weiter mehrere, falls wieder eine dazukommt.
- Tests legen ein Team an und lassen `team/` es lesen, für jede erlaubte Auswahl von Rollen. Wer den Aufbau in Spec 3.3 ändert, merkt dort, dass die Vorlage nicht mehr passt.
- Die Dateien nennen keine Rollen mehr, die stehen am Board. Auch später trägt das Büro in `ABLAUF.md` nichts ein ([ADR 0074](0074-rollen-am-board.md)).
- Legt eine Sitzung genau während des Einrichtens selbst eine `ABLAUF.md` an, gilt ihre.
- Vom leeren Tisch aus startet das Büro jede gewählte Rolle ([ADR 0021](0021-sitzungen-starten.md)). Die Sitzung heißt nach ihr, daran erkennt es auch eigene Rollen sofort.
- Am ersten Satz („Du bist Ton“, „You are Sound“) erkennt es eigene Rollen nicht, ebenso wenig „Ton“, „Recherche“ und „Texte“ aus dem Vorschlag: Dort kann jedes Wort stehen, das zufällig eine Rolle ist. Wer sie von Hand startet, vergibt sie in der Karte; darauf weist die Ansicht hin.
