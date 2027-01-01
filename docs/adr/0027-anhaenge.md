# ADR 0027: Anhänge liegen im eigenen Ordner, die Nachricht nennt nur den Pfad

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Der Nutzer will einer Sitzung einen Fehler zeigen, statt ihn zu beschreiben. Ein Hook kann nur Text mitbringen (ADR 0003), ein Bild also nicht. Claude Code liest aber jede Datei, deren Pfad in der Nachricht steht. So macht
es auch Pixel Agents ([vorbilder.md](../vorbilder.md)). Was der Nutzer einfügt, kommt aus der Zwischenablage oder aus fremden Ordnern: Name, Größe und Inhalt sind beliebig.

## Entscheidung

- **Erst beim Abschicken** gehen die Dateien an den Server, jede einzeln und unverpackt (`POST /api/anhaenge`, Schutz nach ADR 0002), danach die Nachricht mit ihren Kennungen. Einen Weg, sie wieder abzurufen, gibt es
  nicht. Scheitert die Nachricht, merkt sich der Entwurf, was schon dort liegt.
- **Der Name kommt vom Programm:** Zeit, Zufall, Endung. Von der Datei bleibt höchstens die Endung, bis zu zehn Buchstaben und Ziffern. Bei Bildern entscheidet der Inhalt: Heißt etwas nur `.png`, bekommt es `.bin`, damit die
  Sitzung nicht versucht, es als Bild zu lesen.
- **Ganz am Ende der Nachricht** steht „Angehängt, bitte ansehen:“ und je Zeile ein voller Pfad. Aus genau dieser Form liest der Briefkasten zurück, was daran hängt; eine zweite Liste, die davon abweichen könnte, gibt es nicht. Mit fünf
  Anhängen bleibt auch die längste Nachricht unter dem, was der Hook auf einmal weitergibt. Diese Zeile liest nur die Sitzung, sie ist in jeder Sprache der Oberfläche dieselbe ([ADR 0024](0024-zwei-sprachen.md)).
- **Zurückgezogen** wird zuerst die Nachricht, dann gehen die Anhänge, die in keinem Briefkasten mehr stehen. Eine Nachricht an alle nennt überall dieselben Dateien: Wer sie schon bekam, kann sie weiter ansehen.
- **Aufgeräumt** wird nach jedem neuen Anhang und jede Stunde: was älter als sieben Tage ist, dann das Älteste, bis alles in 1 GB passt. Das Alter steht im Namen. Was anders heißt, fasst das Büro nicht an.
- **Die Vorschau malt die Seite auf eine Leinwand.** Ein `blob:`-Bild ließe die Content-Security-Policy nicht zu, und dafür lockern wir sie nicht.

## Folgen

- Sitzungen starten im Auto-Modus und lesen Dateien außerhalb ihres Ordners dort ohne Rückfrage (Doku von Claude Code, „Permission modes“, 28.12.2026). Stellt der Nutzer den Modus um, kann eine Freigabe nötig werden.
- Sieben Tage gelten auch für eine Nachricht, die so lange wartet, etwa an jemanden auf Hold. Die Sitzung findet die Datei dann nicht mehr und sagt es.
- Bricht etwas zwischen Ablegen und Abschicken ab, bleibt eine Datei liegen, die niemand nennt. Das Aufräumen nimmt sie mit.
- „Text kopieren und Fenster nach vorn“ nimmt nur den Text mit. Bei Sitzungen, die das Büro nicht gestartet hat, lässt sich darum nichts anhängen.
- In der Vorführung merkt sich das Büro nur, dass es den Anhang gibt, und legt nichts ab.
