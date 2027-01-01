# ADR 0025: Modell und Aufwand wählt der Nutzer im Büro, Claude Code bekommt sie beim Start

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Der Nutzer will je Teammitglied sagen, welches Modell es benutzt und wie gründlich es denkt (Spec 4 und 8), mal auch nur für eine Sitzung. Claude Code hat dafür mehrere Stellen: seine `settings.json`, `/model` und
`/effort` im Terminal, Umgebungsvariablen und `--model`/`--effort` beim Start. `/model` und `/effort` merkt es sich als Voreinstellung für alle neuen Sitzungen, ein fortgesetztes Gespräch behält sonst sein altes Modell.
Nachgelesen am 28.12.2026: <https://code.claude.com/docs/en/model-config>.

## Entscheidung

- **Immer beide Argumente, auch bei der Voreinstellung.** Sonst hinge es daran, was der Nutzer zuletzt in irgendeinem Terminal gewählt hat. Sie gelten nur für diese eine Sitzung. Eigene Einstellungen von Claude Code ändert das
  Büro nie, und einer laufenden Sitzung zeigt es nur den Befehl zum Kopieren.
- **Kein freier Text im Befehl** (ADR 0021). Eine `ModelChoice` gibt es nur mit einem Namen aus der Liste oder einer Kennung aus Kleinbuchstaben, Ziffern und Bindestrichen hinter `claude-`, höchstens 60 Zeichen, dahinter
  allenfalls `[1m]`, und mit einer der fünf Stufen. Anderes lehnt sie beim Bauen ab, egal ob es aus der Seite oder der Datei kommt.
- **Ob es ein Modell noch gibt, prüft das Büro nicht.** Eine Liste im Programm wäre bald falsch, und fragen dürfte es niemanden (ADR 0002). Die Kennung geht unverändert an Claude Code, und das sagt im Terminal, wenn es
  sie nicht mehr kennt.
- **Gespeichert je Büro** in `einstellungen.json`, nur was von der Voreinstellung abweicht. So wirkt eine neue Voreinstellung auch bei allen, die nie gewählt haben. Ein unverständlicher Eintrag kostet nur die Wahl, nicht das Büro.
- **Wählen und Starten sind zwei Aufrufe.** Der Start nennt immer ausdrücklich, womit (`mit`), und ändert keine Wahl. Erst wenn er geklappt hat, merkt sich die Seite die Wahl für die Rolle, außer mit dem Haken „Nur für diese
  Sitzung“. Wer es sich bei einer Rückfrage anders überlegt, hat so auch nichts gewählt. Bestätigt er sie, gilt, was dann im Fenster steht.
- **Was läuft, sagt nur das Protokoll:** das Modell der letzten eigenen Antwort und der Aufwand der Anfrage davor. Antworten von vor dem Start des Prozesses zählen nicht, denn fortgesetzt läuft vielleicht ein anderes. Welche
  Version hinter `opus` steckt, nimmt das Büro aus dem Kassenbuch (ADR 0019).
- **„Wie für alle“ ist keine eigene Art von Wahl.** Die Ansicht „Team“ schickt dann, was für alle gilt, und der Server merkt sich für die Rolle nichts. Wer dort ausdrücklich dasselbe nimmt, hat darum danach auch keine eigene.
- **Eine Wahl gilt auf der Seite sofort** (TB-128), nicht erst, wenn der Stand sie nennt: Der kommt bis zu eine halbe Sekunde später, und der Start schickte so lange das alte Modell mit. Alle Fenster teilen sich darum
  `static/chosen-models.mjs`. Dort bleibt die Wahl, bis der Stand sie auch sagt, der Server sie ablehnt oder zehn Sekunden vorbei sind, falls inzwischen ein anderes Fenster etwas anderes gewählt hat.
  Ausgenommen ist „Einstellungen“: Dort sind Modell und Aufwand für alle zwei einzelne Werte mit „Zurücksetzen“ und eigenem Weg zum Server (ADR 0046). Der Startdialog kennt sie erst mit dem nächsten Stand.

## Folgen

- Bricht es zwischen Start und Merken ab, läuft die Sitzung wie gewollt, und die Rolle behält ihre alte Wahl.
- Zwischen Start und erster Antwort zeigt die Karte nur, was gewählt ist, nicht, was läuft.
- Kommt eine Familie oder Stufe dazu, ändern sich `steuerung/domain/models.py` und `static/models.mjs` zusammen; ein Test vergleicht sie. Neue Versionen brauchen nichts.
- Opus 4.6 und Sonnet 4.6 kennen `xhigh` nicht und laufen dann mit `high`. Diese eine Ausnahme kennt die Seite, damit dort nicht für immer „ab dem nächsten Start“ steht.
