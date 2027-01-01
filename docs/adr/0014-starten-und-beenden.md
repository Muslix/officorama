# ADR 0014: Doppelklick, eigenes Fenster, ein Knopf zum Beenden

- Status: angenommen
- Datum: 2026-12-28
- Ergänzt durch: [ADR 0085](0085-name-officorama.md) (der Name, die alte Startdatei)

## Kontext

Das Büro soll sich starten lassen wie jedes andere Programm. Es ist aber ein Server mit einer Seite im Browser, hat ohne Konsole keinen Ort für Fehlermeldungen, und wer ungeduldig zweimal klickt, startet zweimal.

## Entscheidung

- **Eine `.bat` statt eines Installationsprogramms.** Sie ruft jedes Mal `uv sync` auf. Ist nichts zu tun, kostet das Millisekunden und braucht kein Netz, und nach einem `git pull` stimmen die Pakete von selbst. Gilt eine Version, die das Büro selbst eingerichtet hat, startet sie die ([ADR 0058](0058-fassungen.md)). Danach startet
  sie `pythonw.exe`, das nie eine Konsole hat, mit `officorama start --fenster`. Die Datei enthält nur ASCII, denn `cmd` liest sie in der Zeichentabelle des PCs.
- **Der Port ist das Schloss** (`programm/adapters/local_port.py`). Wer ihn bekommt, ist das Büro, und zwar bevor es eine Quelle liest. Wer ihn nicht bekommt, fragt `/health`: Antwortet dort sofort ein Officorama, holt er
  das Fenster nach vorn. Antwortet es erst nach einer Weile, startet es gerade und bringt sein Fenster selbst mit. Eine Sperrdatei bliebe nach einem Absturz liegen, der Port nicht.
- **Das Fenster ist Edge, Brave oder Chrome mit `--app=`,** im normalen Profil des Nutzers. Ein eigenes Profil wäre ein zweiter ganzer Browser im Speicher. Eine Bibliothek wie pywebview wäre eine Abhängigkeit mehr für dasselbe Bild.
- **Das offene Fenster findet es am Titel:** Er endet mit „Officorama“, dahinter steht nichts. Fenster mit dem früheren Namen erkennt es auch ([ADR 0085](0085-name-officorama.md)). In einem gewöhnlichen Browserfenster folgt noch der Name des Browsers.
- **Beenden geht über `POST /api/beenden`** mit dem Schutz aus ADR 0002, nie über das Abschießen des Prozesses. So enden Ströme, Quellen und Verlauf geordnet.
  Ab dem Knopfdruck hält die Seite jede andere Anfrage zurück (`Gate` in `connection.mjs`), denn der Server nimmt schon vor seiner Antwort nichts mehr an. Scheitert das Beenden, gehen sie hinaus. Darum fragt die Seite immer über `server.fetch`.
- **Ohne Konsole** schreibt das Protokoll nach `programm.log`, zwei Dateien zu höchstens 2,4 MB. Lässt sich das Büro nicht öffnen oder stürzt es ab, zeigt Windows eine Meldung.

## Folgen

- Beim Doppelklick blitzt das Konsolenfenster der `.bat` kurz auf. Über die Verknüpfung bleibt es klein in der Taskleiste.
- Ändert sich ein Paket, während das Büro läuft, kann `uv sync` dessen Dateien nicht ersetzen. Die `.bat` sagt dann, dass es zuerst beendet werden muss.
- Wer den Fenstertitel ändert, lässt ihn mit „Officorama“ enden. Sonst öffnet der zweite Doppelklick ein zweites Fenster.
- Ein Fenster darf sich nur selbst schließen, wenn es nichts zum Zurückblättern hat. Die Seite wechselt das Büro deshalb nie über die Adresse (ADR 0017).
- „Büro schließen“ fragt nach, wenn jemand angehalten ist (Spec 8, ADR 0020). Wer nur das Fenster schließt, wird nicht gefragt: Das Programm läuft weiter.
- `scripts/teambuero.ico` ist `static/icon.svg`, in acht Größen von 16 bis 256 Pixel gerendert. Ändert sich das eine, dann auch das andere.
