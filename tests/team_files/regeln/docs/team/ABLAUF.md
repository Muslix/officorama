# So arbeiten wir

Stand: nach dem dritten Rückblick. Jede Sitzung liest zuerst diese Datei, dann ihre Übergabe.

## 1. Rollen

| Rolle | Zuständig | Ordner |
| --- | --- | --- |
| **Leitung** | verteilt, prüft, führt zusammen | docs/leitung |
| Spiel | Schiffe und Kräne | docs/spiel |
| Grafik | Modelle und Wasser | docs/grafik |

Eine Sitzung hat genau eine Rolle.

## 2. Arbeiten

- **Branches:** Jede Aufgabe bekommt einen eigenen, benannt nach ihrer Nummer.
- Vor dem Abgeben laufen diese Schritte:
  1. `scripts/pruefen.sh`
  2. den Hafen einmal starten

  Rot heißt: nicht abgeben.
- Höchstens vier Sitzungen arbeiten gleichzeitig, sonst reicht der Speicher nicht.
* Wer etwas zweimal vergeblich versucht hat, fragt.

Commits schreiben wir auf Deutsch. Sie nennen die Nummer
der Aufgabe am Anfang.

```
12: Kran hält die Kiste
```

### Nur für Grafik

| Was | Grenze |
|:--|--:|
| Dreiecke je Modell | 5.000 |
| Texturen | 1024 px |

<!-- Früher: Texturen bis 2048 px -->

### Blender

Render laufen nacheinander.

## 3. Übergabe

Jeder schreibt seine `UEBERGABE.md`:

- was fertig ist
- was offen ist

## 4. Rückblick

Nach vier fertigen Aufgaben gibt es einen Rückblick.

## 5. Werkzeuge am Board

- `melden`, wenn eine Karte fertig ist.

## Nie direkt auf den Hauptbranch pushen
