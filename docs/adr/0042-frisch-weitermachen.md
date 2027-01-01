# ADR 0042: Nach der Karte mit leerem Kontext weitermachen

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Eine Sitzung nimmt mit jeder Antwort ihren ganzen Kontext wieder mit. Ist ihre Karte abgegeben und übergeben, nützt ihr das meiste davon nichts mehr. `/clear` leert ihn im selben Fenster, und der Einstieg vom Board
([ADR 0040](0040-einstieg.md)) sagt ihr danach, wer sie ist. Nur nimmt Claude Code `/clear` von außen nicht an: weder über einen Hook noch als Nachricht ([ADR 0003](0003-briefkasten.md)). Es muss jemand tippen, und bisher tippte
das Büro nirgends.

## Entscheidung

- **Das Startskript tippt, nicht das Büro.** `start.py` läuft ohnehin im Fenster der Sitzung ([ADR 0037](0037-terminals-im-hintergrund.md)) und schreibt mit `WriteConsoleInputW` in seine eigene Konsole. Eine andere erreicht es nicht,
  egal welches Fenster vorn ist. Das Büro legt nur eine Bitte in den Briefkasten (`leeren`), das Skript antwortet daneben (`geleert`).
- **Getippt wird nur `/clear`.** Das Wort steht im Skript. Die Bitte hat kein Feld für einen Text, also kann auch keiner aus einer Karte oder vom Nutzer in die Konsole kommen.
- **Im Zweifel nichts.** Das Skript nimmt zuerst das Zustellschloss des Briefkastens: Solange es das hat, kommt keine Nachricht mehr an, und was der Nutzer jetzt noch schreibt, wartet auf das leere Gespräch. Dann prüft es selbst:
  dieselbe Sitzung, frei und seit dem Blick des Büros durchgehend, kein Hold, keine Rückfrage oder Freigabe, keine wartende Nachricht, die weckt. Zuletzt liest es den Bildschirm: Ist keine Eingabezeile zu erkennen, ist etwas offen; steht Text darin,
  gehört er dem Nutzer. Erst wenn danach genau `/clear` dasteht, drückt es die Eingabetaste.
- **Die Liste der Befehle ist kein Dialog.** Unter einem getippten Befehl klappt Claude Code Vorschläge auf, und die gewählte Zeile beginnt mit `>` oder `❯`, wie die Auswahl in einem Dialog. Unterschieden wird am Schrägstrich: Beginnen Eingabezeile und gewählte Zeile
  damit, ist es die Liste. Die Eingabetaste kommt nur, wenn darin genau das getippte Wort gewählt ist, denn sie gilt der gewählten Zeile. Vorher hielt das Skript die Liste für einen Dialog und drückte nie (TB-175).
- **Das eigene Wort bleibt nicht stehen.** Geht es nach dem Tippen nicht weiter, nimmt das Skript es mit der Rücktaste heraus, Zeichen für Zeichen, und sieht nach jedem nach. Steht etwas anderes da als erwartet, hat der Nutzer mitgetippt, und es hört auf. Dass das Wort seines ist, steht in
  `getippt` im Briefkasten: Nur so räumt es beim nächsten Versuch weg, was etwa unter einem Dialog stehen blieb. Ein `/clear`, das der Nutzer selbst tippte, rührt es nicht an.
- **Kurz vor der Eingabetaste prüft es alles noch einmal.** Kam inzwischen eine Nachricht oder nahm das Büro die Bitte zurück, geschieht nichts.
- **Stille Hinweise halten nicht auf.** Sie wecken niemanden und lägen sonst für immer da. Sie bleiben im Briefkasten und kommen im neuen Gespräch an.
- **Geklappt hat es, wenn sich die `sessionId` ändert,** nicht wenn getippt wurde. Erst dann gilt die Nachricht, die sie zur nächsten Karte weckt. Sie liegt bis dahin unter einem Namen, den kein Hook zustellt.
- **Eine Bitte verfällt nach 30 Sekunden,** das Büro wartet 60. So wirkt nie eine alte neben einer neuen.
- **Was fehlt, steht im Stand** wie bei der Ablösung ([ADR 0035](0035-uebergeben-und-abloesen.md)): `freshness_of` leitet es bei jedem Blick neu ab. Gemerkt wird nur, was das Büro tat (`Fresh` in `personen.json`), und das vor dem Tippen.
- **Uncommittetes, das auch von anderen sein kann, entscheidet der Nutzer.** Im gemeinsamen Ordner sagt Git nicht, wer eine Datei geändert hat. Hielte das den Knopf auf, wartete jeder auf fremde Arbeit. Also bleibt er da, daneben steht, was unklar ist,
  und von selbst geschieht nichts. Wer „von selbst“ will, gibt jeder Sitzung am besten ihren eigenen Worktree.
- **Geht es nicht, bleibt alles, wie es ist,** und die Karte bietet die Ablösung an. Für Fenster in Windows Terminal, Sitzungen aus dem Terminal und solche, die vor diesem Stand gestartet sind, gibt es nur den Hinweis, dass `/clear` jetzt passt.
- **Voreingestellt fragt das Büro.** „Von selbst“ gilt nur mit einer nächsten Karte und nie für die Leitung: Mit ihr spricht der Nutzer.
- **Graue Vorschläge sind im Hintergrund aus** (`CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION=false`). Auf dem Bildschirm sähen sie aus wie ein angefangener Text.

- **Die nächste Karte vergibt das Board,** bevor jemand geweckt wird, auf demselben Weg wie „Nächste Aufgabe von selbst“ ([ADR 0050](0050-aufgaben-zustellen.md)).

## Folgen

- Ändert Claude Code, wie seine Eingabezeile aussieht, erkennt das Skript sie nicht mehr und tippt nichts. Es schlägt also in die sichere Richtung fehl; `prompt` in `clearing.py` ist die eine Stelle zum Nachziehen.
- Tippt der Nutzer genau in dem Augenblick mit, bleibt stehen, was dann dort steht, vielleicht mit `/clear` davor. Abgeschickt wird es nicht.
- Eine laufende Sitzung behält das Startskript, mit dem sie begann. Eine Änderung daran gilt erst für die nächste.
- Bricht das Büro nach der Bitte ab, erledigt das Skript sie allein, samt Nachricht. Bricht das Skript ab, ändert sich die `sessionId` nicht, und nach 60 Sekunden steht da, dass es nicht ging.
- Das alte Gespräch bleibt gespeichert. Öffnen lässt es sich aus der Karte erst, wenn die Person gegangen ist: Sonst arbeiteten zwei mit derselben Rolle an derselben Karte.
- Lief eine Ablösung, endet sie mit dem Leeren. Frisch ist die Sitzung jetzt selbst.
- Ob es sich lohnt, zeigt „Verbrauch“ je Karte. Das Kassenbuch kennt keine Karten: Gezählt wird bei jedem Blick, was die Person laut Board zwischen Nehmen und Abgeben verbrauchte (docs/spec.md, 3.7).
- `/exit` nimmt zum Feierabend denselben Weg ([ADR 0049](0049-feierabend.md)). Mehr als diese beiden Befehle soll nie dazukommen.
