# ADR 0044: Helfer aus Protokoll und Prozess

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Die Sitzungen geben Arbeit ab: an Codex (`codex exec`) und an Unteragenten von Claude. Das Büro sah davon nur Last und Verbrauch, nicht, wer da woran arbeitet. Codex schreibt je Auftrag ein Protokoll. Es nennt weder, wer ihn geschickt hat, noch die
Nummer seines Prozesses, und manchmal endet es ohne Abschluss. Das Format ist nicht versprochen, nachgelesen ist es im Quelltext von Codex.

**Was immer gilt:** Das Büro liest nur, nie eine Datei ganz, und unter `.codex` nur `sessions`. Was es nicht weiß, sagt es nicht: Ein Auftrag ohne bekannte Sitzung ist Gast und wird niemandem zugeschrieben.

## Entscheidung

- **Eigenes Paket `codex/`** für die Protokolle von Codex. Unteragenten gehören zu `sitzungen/`, denn ihre Protokolle sind die von Claude Code. Was beide gemeinsam haben (`Does`, `Stage`), steht in `sitzungen/domain/helper.py`. Im Büro führt die
  Quelle „Helfer“ beides zusammen, alle zwei Sekunden.
- **Ein Ende im Protokoll gilt, sonst entscheidet der Prozess.** Darum fragt das Büro erst nach den Prozessen und liest dann: Endet ein Auftrag dazwischen, steht sein Abschluss schon da. Ist der Prozess weg und nichts steht da, ist er abgebrochen.
- **Prozess und Auftrag finden sich über die Zeit.** `codex exec` hat genau einen Auftrag und beginnt ihn gleich nach dem Start. Zwei zugleich gehen der Reihe nach: Wer zuerst startete, schrieb zuerst. Vertauscht sein können sie nur, wenn sie
  fast gleichzeitig starten; gehören beide zu einer Sitzung, merkt es niemand. Einmal gefunden bleibt es dabei, auch wenn der Prozess endet.
- **Ein Codex mit Oberfläche** (Terminal, VS Code) führt viele Gespräche. Welches er gerade führt, ist nicht zu sehen, darum gehört ein Gespräch nur dann zu einer Sitzung, wenn alle in Frage kommenden Prozesse zu derselben gehören.
- **Zehn Minuten Stille** heißen abgebrochen, wo der Prozess nichts sagt: bei Unteragenten, denn sie haben keinen eigenen, und bei Codex, wenn das Büro seinen nie sah. Läuft bei einem Unteragenten ein Werkzeug, zählt die Stille nicht.
  Ebenso bei einem Gespräch mit Codex: Dass irgendwo ein VS Code mit Codex offen ist, sagt nichts über ein Gespräch im Terminal, das jemand geschlossen hat.
- **Einstieg mit Anfang und Ende der Datei** wie bei den Protokollen der Sitzungen ([ADR 0005](0005-protokolle-mitlesen.md)), hier je 1 MB: Vorn stehen Ordner und Auftrag, hinten Stand und Tokens. Das Merken der Stelle ist dasselbe und
  liegt darum jetzt in `shared/` (`places.py`, `tails.py`).
- **Im Stand steht nur das Kurze,** der ganze Auftrag und das Ergebnis kommen auf Abruf. Sonst ginge mit jeder Änderung jeder Auftrag noch einmal hinaus.
- **Tokens von Codex stehen für sich,** ungewichtet und mit eigenem Limit. In einer Summe mit Claude hätten sie keinen Sinn, denn es sind zwei Abos.

Verworfen: `CODEX_HOME` auswerten (der Nutzer setzt es nicht), die Datenbank von Codex lesen (gehört ihm, und ihr Aufbau ändert sich öfter) und den Auftrag aus der Befehlszeile des Prozesses nehmen (oft kommt er über die Standardeingabe, und die
Befehlszeile fremder Prozesse zu lesen kostet jedes Mal einen eigenen Zugriff).

## Folgen

- **Nach einem Neustart des Büros** weiß es von beendeten Aufträgen nicht mehr, wer sie geschickt hat: Sie sind Gäste. Laufende findet es wieder.
- Ein Auftrag zählt mit allen Tokens an dem Tag, an dem er aufhört. Über Mitternacht teilt ihn das Büro nicht.
- Länger als sieben Tage laufende Gespräche sieht es nicht.
- Wird ein Gespräch geschlossen, während ein Werkzeug läuft, gilt es als arbeitend, solange noch ein älteres Codex offen ist.
- Begann ein Auftrag im Stück, das beim Einstieg fehlt, und war davor schon einer zu Ende, steht er ohne Text da. Der alte Text wäre falsch.
- Nur unter Windows sind Prozesse zu sehen. Auf Linux gilt bei Codex die Stille.
- Ändert Codex sein Format, fehlen Angaben; versteht das Büro schon die erste Zeile nicht, sagt es die Quelle „Helfer“.
- Wie die Helfer im Raum aussehen, steht in [ADR 0056](0056-helfer-im-raum.md). Der Raum braucht dafür nur `helfer` und `gaeste` aus dem Stand.
