# ADR 0032: Antworten auf Fragen aus den Aufgaben gehen gesammelt an die Leitung

- Status: abgelöst durch [ADR 0073](0073-jedes-buero-am-board.md) und [ADR 0071](0071-antworten-zustellen.md), mit TB-132 am 2026-12-30 entfernt
- Datum: 2026-12-28

## Kontext

Unter „Fragen an den Nutzer“ sammelt ein Team in `AUFGABEN.md`, was nur er entscheiden kann (Spec 3.3). Er will die Antwort anklicken und nicht tippen. Die Datei gehört der Leitung: Das Büro darf sie nicht
ändern, weiß also nur aus dem eigenen Gedächtnis, was schon beantwortet ist. Nummern werden wieder vergeben, Fragen umformuliert, Dateien halb geschrieben gelesen, und die Leitung kann gehen, bevor sie eine Nachricht bekam.

## Entscheidung

- **Die Auswahl steht in der Datei, in der Spalte „Antworten“.** Aus dem Text der Frage rät das Büro nichts: Ein falscher Knopf wäre schlimmer als keiner. Ohne die Spalte gibt es nur, was immer passt: „Wie empfohlen“ und „Später“.
- **„Wie empfohlen“ schickt die Empfehlung mit, die der Nutzer vor sich hatte.** Die Leitung kann sie ändern, während die Frage dieselbe bleibt. Ohne den Text stimmte er etwas zu, was er nie sah. Passt er nicht mehr, geht nichts hinaus.
- **Eine Frage ist ihr Text,** wie bei ADR 0023, nicht ihre Nummer. So ist sie nach jeder Änderung von selbst wieder offen.
- **Gesammelt und eine Nachricht,** über den Briefkasten (ADR 0003). Zehn Antworten sollen die Leitung nicht zehnmal unterbrechen. Es gilt alles oder nichts: Passt eine nicht, geht keine hinaus.
- **Der Server schreibt den Text,** auch den zum Kopieren. So steht in beiden Fällen dasselbe. Er ist immer deutsch, denn er geht an eine Sitzung (ADR 0024). Worte aus der Datei stehen darin in Anführungszeichen, auch die gewählte Antwort; nur was der Nutzer selbst schrieb, steht ohne da.
- **Erst die Nachricht, dann das Merken,** beides unter einer Sperre. Bricht es dazwischen ab, bekommt die Leitung eine Antwort womöglich zweimal; andersherum stünde „Beantwortet“ da, und niemand hätte sie bekommen. Der zweite von zwei
  schnellen Klicks findet die Fragen beantwortet und bekommt 409.
- **Gemerkt wird in `%LOCALAPPDATA%\Officorama\antworten.json`,** bis die Frage eine Minute lang nicht mehr in der Datei steht. Eine halb geschriebene Datei macht so nichts wieder auf. Vergessen wird nur, was wir wissen: Ist das Büro geschlossen, lässt sich
  `AUFGABEN.md` seit dem Start nicht lesen oder versteht das Büro ihre Tabelle nicht (`questions_known`), bleibt alles.
- **„Beantwortet“ heißt: Die Leitung hat es oder bekommt es noch.** Zieht der Nutzer die Nachricht zurück, ist die Frage sofort wieder offen; geht die Leitung vor der Zustellung, etwa zwei Minuten
  später. Das sagt ihr Briefkasten und nicht die Liste der Personen: Er verschwindet erst, wenn ihre Sitzung sicher zu Ende ist (ADR 0003). Sind die Briefkästen nicht zu lesen, ändert sich nichts.
- **Einer nicht steuerbaren Leitung** kann nur der Nutzer schreiben. Er bekommt den Text in die Zwischenablage und ihr Fenster. Beantwortet ist damit nichts, denn das Büro sieht nicht, ob er ihn einfügt.

## Folgen

- Wer den Text einer beantworteten Frage nur verbessert, bekommt sie noch einmal gestellt.
- Eine Auswahl, die noch nicht abgeschickt ist, liegt nur im Speicher der Seite und ist nach dem Neuladen weg.
- Bestehende Teams haben die Spalte erst, wenn ihre Leitung sie ergänzt. Bis dahin bleiben „Wie empfohlen“, „Später“ und die eigene Antwort.
- Eine `antworten.json` von früher bleibt im eigenen Ordner liegen. Niemand liest sie mehr, und löschen kann der Nutzer sie jederzeit.
- Das galt für `AUFGABEN.md`. Am Board schreibt der Klick die Antwort dorthin, und das Büro merkt sich hier nichts ([ADR 0038](0038-board-ansicht.md)).
