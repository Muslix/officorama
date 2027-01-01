# ADR 0013: Karte und Leisten zeigen den Stand, ohne ihn zu deuten

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Der Stand kommt bis zu zweimal je Sekunde als Ganzes (ADR 0004). Karte und Leisten bestehen aus Text und Knöpfen: Wer sie jedes Mal neu baut, verliert Fokus, Rollstand und manchmal einen Klick. Die
Texte stammen aus Protokollen und Team-Dateien und sind beliebig lang. Und was vor dem Öffnen der Seite gesagt wurde, kennt der Browser nicht: Ereignisse werden nicht nachgeliefert.

## Entscheidung

- **Worte und Zahlen entstehen in `facts.mjs`**, als reine Funktionen aus dem Stand, geprüft mit `node --test`. `panels/` setzt sie nur noch in HTML ein. Neue Ansichten machen es genauso.
- **Angefasst wird nur, was sich ändert** (`dom.mjs`): Listen behalten je Kennung ihr Element (`keyed`), Abschnitte entstehen nur neu, wenn sich ihr Inhalt geändert hat (`refill`). Kein Rahmenwerk, denn
  das hieße Build-Schritt oder fremder Code im Repo.
- **Nachrichten stehen im Stand**, die letzten acht je Person. Jede Person merkt sich ihre eigenen (`Person.after`), Quelle ist dieselbe wie für die Ereignisse. So zeigt die Karte sie auch nach dem Neuladen,
  und die Vorführung kann sie für jede Sekunde ausrechnen. Bei acht Personen mit je acht Nachrichten sind das höchstens etwa 20 KB, auf demselben Rechner ohne Belang.
- **Der ganze Text kommt erst beim Aufklappen** (TB-35). Im Stand stehen 140 Zeichen und `gekuerzt`, den Rest holt die Karte über `GET /api/personen/<id>/texte/<id>`. Der Server hat ihn schon im Speicher, denn jede
  Person merkt sich ihre letzten acht Nachrichten ganz: Kein Protokoll wird dafür gelesen, und der Stand bleibt klein. Protokolle geben einer Nachricht keine Kennung, die beide Seiten kennen. Darum ist sie ein Hash aus Zeit,
  Absender, Empfänger und Text und nach jeder Lesung dieselbe.
- **Aufklappen macht `panels/unfolding.mjs`** für jede Liste gleich, was offen ist, weiß `unfolded.mjs`. Solange etwas offen ist, hält die Karte die Lesestelle selbst (`keepReading`): Der Browser tut es nicht, wenn ganz oben
  etwas dazukommt. Sind mehrere Texte offen, hält sie den, der am meisten Platz einnimmt.
- **Überstehendes und Kontrast prüft die Abnahme:** `tests/acceptance/protruding.js` sucht bei absichtlich maßlosen Texten nach allem, was herausragt. axe-core prüft Kontrast und Bedienung in Hell und Dunkel. Es
  kommt mit `axe-playwright-python` als Abhängigkeit nur für Tests und liegt ganz im Paket, lädt also nichts aus dem Netz.

## Folgen

- Ganz zu lesen ist nur, was im Speicher steht. Nach einem Neustart oder acht neueren Nachrichten sagt die Karte „nicht mehr zu finden“; was schon offen ist, bleibt stehen. Der Tagesverlauf
  benutzt dieselbe Liste und findet auch ältere Texte, denn er sucht sie im Protokoll ([ADR 0028](0028-tagesverlauf.md)).
- Nach einem Neustart des Büros beginnt die Liste der Nachrichten leer. Ältere stehen in `verlauf.db` (ADR 0011), gezeigt werden sie im Tagesverlauf.
- Verbrauch und Kontext werden weitere Abschnitte der Karte, Nachrichtenfeld und Hold kommen unter ihren rollenden Teil. Reiter der Büros und „Für dich“ gehören in die obere Zeile neben den Namen. Neue Tasten
  trägt man in `keys.mjs` ein.
- axe sieht Text über dem Canvas nicht vor seinem Hintergrund. Namensschilder haben deshalb eine eigene Fläche.
