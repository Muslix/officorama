# ADR 0045: Merken, wenn Claude Code sich geändert hat, und Fehler weitergeben

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Das Büro liest Dateien, die Claude Code niemandem zusichert. Ändert ein Update ein Feld, zeigte es bisher still etwas Falsches: Ein unbekannter Zustand galt als „arbeitet“, fehlende Tokens als 0. Ging im Büro selbst etwas schief,
stand es in `programm.log`, das der Nutzer nicht kennt, und Fehler in der Seite standen nirgends.

**Was immer gilt:** Nichts wird verschickt. Die Prüfungen lesen nur und kosten keine Tokens. Im Bericht steht kein Text aus Gesprächen und kein Kennwort.

## Entscheidung

- **Geprüft wird an den Dateien, nicht an einer Liste von Versionen.** Mit `TESTED` oder einer älteren sieht niemand nach. Bei einer neueren zählt nur, ob dasteht, was wir lesen. So meldet sich das Büro nicht bei jedem Update, sondern erst,
  wenn etwas nicht mehr stimmt.
- **Ein Befund gilt je Sitzung** und erst, wenn er zweimal nacheinander da war. Neben einer neuen Sitzung kann eine alte laufen, bei der alles stimmt.
- **Lieber unbekannt als falsch.** Maskiert wird an einer Stelle (`buero/domain/unknown.py`), bevor der Stand entsteht. So sehen Warnungen, Verlauf und Anzeige dasselbe.
- **Der Zweifel an den Tokens überlebt die Sitzung.** Ein Befund endet mit ihr, ihre zu kleinen Buchungen bleiben. Darum schreibt das Kassenbuch je Sitzung auf, wann zuletzt Tokens fehlten und in welchem Büro (`doubt`), und jede Summe, die
  so weit zurückreicht, ist unbekannt. Wie die Stände des Limits bleibt das stehen, wenn das Buch neu beginnt. Es gilt nur für das `TESTED`, mit dem es geschrieben wurde: Wer `TESTED` anhebt, hat auch das Lesen angepasst, und das Buch liest alles neu.
- **Die Meldung eines Fehlers bleibt draußen.** `JSON.parse` und viele Ausnahmen von Python zitieren, was sie lesen, und das kann ein Gespräch oder ein Schlüssel sein. In Ansicht und Bericht stehen nur Art und Stellen im Programm. Der
  Bericht zählt auf, was hineindarf, statt zu filtern, was nicht hineindarf. Die Meldung steht weiter in `programm.log`, das den PC nicht verlässt.
- **Ein Absturz ist, was kein Ende hatte.** `lauf.json` entsteht beim Start und geht beim Beenden. Windows beendet das Büro beim Herunterfahren ohne ein Wort, darum zählt eine liegengebliebene Datei nur bei derselben Anmeldung. Die
  Startzeit des PCs taugt dafür nicht: Mit dem Schnellstart läuft sie weiter.
- **Das Büro misst sich selbst nur,** wenn jemand die Ansicht öffnet oder den Bericht holt.

Verworfen: `faulthandler` (stört auf Windows Bibliotheken, die Ausnahmen selbst fangen, und schreibt auch bei harmlosen), ein Dienst, der Fehler sammelt (nichts verlässt den PC, [ADR 0002](0002-nur-dieser-rechner.md)), und ein Bericht, aus dem Muster wie „sk-…“
gestrichen werden: Was kein Muster kennt, stünde darin.

## Folgen

- Hat jemand alles mit einer neuen Version geprüft, ändert er `TESTED` in `sitzungen/domain/fit.py` und die Version in der Spec (3, 3.14).
- Läuft eine Sitzung mit einer neueren Version nur, während das Büro zu ist, sieht niemand nach: Fehlen ihr Tokens, ist die Summe zu klein.
- Liest das Büro ein neues Feld von Claude Code, gehört es in die Prüfung (`registry_files.py`, `transcript_probe.py`).
- Ob die Hooks sich melden, ist geschlossen und nicht gewusst: Zu einer Sitzung ohne Briefkasten passt ein Start des Büros nur nach der Uhrzeit, höchstens eine Minute vorher. Startet der Nutzer genau dann eine von Hand, kann der Befund die falsche treffen.
- Meldet der Nutzer sich ab, während das Büro abstürzt, gibt es keinen Hinweis. Ein übersehener Absturz ist besser als eine Meldung nach jedem Herunterfahren.
- Ein neuer Satz im Fehlerheft darf keine fremden Texte als Wert haben (`domain/discretion.py`).
