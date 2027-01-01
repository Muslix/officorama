# ADR 0019: Ein Kassenbuch zählt jede Antwort einmal

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Der Nutzer will sehen, was das Team heute, seit dem Rückblick und in sieben Tagen verbraucht hat. Das steht nur in den Protokollen: bis zu 700 MB je Datei, jede Antwort mehrfach, und wer eine Sitzung fortsetzt oder abzweigt,
nimmt die alten Zeilen in ein neues Protokoll mit. ADR 0011 zählt für den Prüfer jedes Mal alles neu. Für eine Zahl, die immer dasteht, ist das zu teuer. Und wie schnell das Limit steigt, steht nirgends: `usage.json` kennt nur jetzt.

## Entscheidung

- **Eigenes Paket `verbrauch/` mit `verbrauch.db`.** Es bucht je `message.id` eine Zeile, über alle Protokolle und Büros hinweg. Kommt dieselbe Antwort noch einmal, gilt die größte Summe und die früheste Zeit. Damit ist doppeltes
  Lesen folgenlos, egal in welcher Reihenfolge.
- **Buchungen und Lesezeichen in einer Transaktion.** Bricht das Büro mittendrin ab, fehlt beides oder keines, und es liest dort weiter. Passt ein Lesezeichen nicht mehr zur Datei, liest es sie noch einmal.
- **In Stücken nachlesen:** höchstens 32 MB je Büro und Runde, alle 3 Sekunden, bis alles gelesen ist, danach alle 10 Sekunden das Neue. In einer großen Datei sucht es den Anfang des Zeitraums über die Zeiten der Zeilen, statt sie
  ganz zu lesen.
- **Eine übernommene Antwort gehört dem Original.** Kopien erkennt man am Anfang des Protokolls (`sitzungen`, wie beim Prüfer). Originale kommen zuerst dran; kam die Kopie doch früher, wechselt die Buchung den Besitzer.
- **Eine Sitzung gehört dem Büro, das sie zuletzt gelesen hat,** und je Protokoll gibt es genau ein Lesezeichen. Hängt der Nutzer einen Unterordner als eigenes Büro an (ADR 0017), liest es dessen Sitzungen von vorn
  und übernimmt Buchungen und Lesezeichen. Schließt er es wieder, holt sie das obere Büro ebenso zurück. Finden zwei offene Büros dasselbe Protokoll, etwa weil ein Worktree ein eigenes Büro ist, liest es nur das innere.
- **Gewichtet gespeichert, mit Fingerabdruck.** Die Version der Datei ist eine Prüfsumme aus Aufbau, Preisliste und der geprüften Version von Claude Code. Ändert sich eines davon, fängt das Buch leer an und liest neu, denn alles darin steht auch in den Protokollen. Nur die
  Stände des Limits und die Zweifel an den Tokens einer Sitzung ([ADR 0045](0045-diagnose.md)) stehen nirgends sonst, sie bleiben.
- **Die Vorhersage rechnet mit gemessenen Ständen des Limits, nicht mit unseren Tokens.** Das Limit gilt für das ganze Konto, und wie Claude es berechnet, ist nicht dokumentiert. Das Tempo kommt aus 24 Stunden, damit Nacht und
  Pausen mitzählen. Lieber keine Vorhersage als eine aus fünf Minuten.
- **`shared/database.py`** öffnet beide Datenbanken gleich: kurze Verbindungen, Transaktion, eine beschädigte Datei wird zur Seite gelegt.

## Folgen

- Beim allerersten Start steigen die Zahlen einige Minuten lang, solange steht der Grund unter `quellen`. Danach kostet ein Neustart fast nichts.
- Weiter als 30 Tage reicht es nicht zurück, so lange hebt Claude Code die Protokolle auf. Ein Rückblick, der länger her ist, zählt ab dort.
- **Grenze beim Schließen eines Unterordner-Büros:** Das obere Büro findet Sitzungen in einem Unterordner nur über ihre Person, denn „Spiel, Ordner Werkzeuge“ und „Spiel-Werkzeuge“ heißen bei den Protokollen gleich. Wer beim
  Schließen nicht mehr im Büro ist, dessen Verbrauch bleibt darum im Buch des Unterordner-Büros und fehlt in allen Summen, bis er zurückkommt oder dieses Büro wieder offen ist. Doppelt zählt nichts. Für Worktrees gilt die
  Grenze nicht, die erkennt man am Namen.
- **Grenze bei Fortsetzungen ohne `forkedFrom`:** Übernimmt ein neues Protokoll alte Zeilen unverändert und ohne es zu sagen, ist nicht zu erkennen, welches das Original ist. Beim ersten Einlesen bekommt dann das länger nicht
  benutzte die gemeinsamen Antworten. Das ist die falsche Sitzung, wenn jemand `s-1` in `s-2` fortgesetzt und danach `s-1` noch einmal benutzt hat. Gezählt wird trotzdem nur einmal, und was schon gebucht ist, bleibt, wo es ist.
- Der Prüfer (ADR 0011) zählt weiter unmittelbar aus den Protokollen: Er braucht feste Zeiträume und darf nicht davon abhängen, ob das Büro lief. Zählregeln und Preisliste liegen für beide in `sitzungen/domain`.
- Verbrauch und Limit teilen sich die Datei. Legt eine der beiden Quellen sie beschädigt beiseite, erkennt das Kassenbuch am fehlenden Büro, dass sie neu begann, und liest alles noch einmal.
- War das Büro aus, fehlen Stände des Limits. Die Vorhersage nimmt dann den letzten davor, sofern er zum selben Zeitraum gehört, höchstens 8 Tage alt.
- Der Hinweis „Limit vor dem Zurücksetzen aufgebraucht“ (Spec 11) kann `aufgebraucht_um` aus dem Stand nehmen.
