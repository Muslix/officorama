# ADR 0043: Vorlagen für den ersten Auftrag

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Der Nutzer will jemanden mit einem fertigen Auftrag starten, etwa um Ideen zu sammeln, ohne dafür sein Team zu ändern. Der Auftrag ist freier Text: Anführungszeichen, Zeilenumbrüche, alles kann darin stehen. In einen Befehl darf er nicht
([ADR 0021](0021-sitzungen-starten.md)), und ankommen soll er genau einmal.

## Entscheidung

- **Der Auftrag ist ein Brief,** wie beim festen Team ([ADR 0039](0039-feste-teams.md)). Er liegt im Briefkasten, bevor die Sitzung startet, und wartet dort, solange Claude Code noch nach dem Ordner fragt. Der Briefkasten stellt jeden Brief einmal zu.
- **Die fertigen Vorlagen kennt nur die Seite** (`static/templates.mjs`). Beim Server kommt an, was im Feld steht. So gibt es keinen zweiten Text, der davon abweicht, und die Vorlage spricht die Sprache des Büros ([ADR 0061](0061-sprache-je-buero.md)).
- **Jede fertige Vorlage hat eine eigene Rolle:** „Ideen“, „Durchsicht“, „Auskunft“. Liefe sie als „Leitung“ oder „Prüfer“, nähme sie jemandem den Platz, und das Büro fragte nach. Der Server lässt diese drei fest eingebauten Namen in jedem Büro zu; ungeprüfter Text kommt
  damit weiter in keinen Befehl. Zur Auswahl für andere Aufgaben stehen sie nicht.
- **Eine Vorlage ändert keine Einstellung nebenbei.** Bringt sie Modell und Aufwand mit, ist „Nur für diese Sitzung“ angehakt.
- **„Ideen sammeln“ legt Karten an,** in jedem Büro ([ADR 0073](0073-jedes-buero-am-board.md)). Nutzen, Aufwand und erster Schritt gehen in eigene Angaben ([ADR 0051](0051-ideen-entscheiden.md)).
- **Das Thema ist eine Zeile im Text,** kein Platzhalter in der Vorlage. Der Nutzer sieht den ganzen Auftrag, wie er ankommt, und kann alles daran ändern. Hat er die Zeile selbst umgeschrieben, rührt das Büro sie nicht mehr an.
- **Eigene Vorlagen stehen beim Büro in `einstellungen.json`** und nennen Rollen beim Namen. Wird eine Rolle umbenannt, folgen sie wie die Teams.

## Folgen

- Dass keine Dateien geändert werden, ist eine Bitte. Die Sitzung läuft mit denselben Rechten wie jede andere, und die Seite sagt das.
- Hat ein Team selbst eine Rolle „Ideen“, gilt deren Zeile aus `ABLAUF.md`, und sie steht zwischen den anderen zur Wahl.
- Speichern zwei Fenster dieselbe Vorlage, gilt das letzte.
