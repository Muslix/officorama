# ADR 0049: Feierabend mit einem Knopf

- Status: angenommen
- Datum: 2026-12-29

## Kontext

„Feierabend“ war ein Entwurf an die Leitung ([ADR 0021](0021-sitzungen-starten.md)). Ob danach jeder übergeben und alles gepusht hatte, musste der Nutzer an der Ampel ablesen und jedes Fenster selbst schließen. Jetzt hören es alle
gleichzeitig, das Büro sieht zu, wie sie fertig werden, und beendet, wessen Arbeit gesichert ist. Dabei darf nie etwas verloren gehen.

## Entscheidung

- **Jeder hört es direkt,** über den Briefkasten ([ADR 0003](0003-briefkasten.md)). Die Leitung bekommt einen eigenen Text und ist als Letzte fertig: Solange jemand noch arbeitet oder gerade geht, wartet sie. Wer frei ist, alles gesichert und
  übergeben hat, wird nicht geweckt.
- **Wie weit jemand ist, wird bei jedem Blick neu abgeleitet** (`homeward.py`), das meiste aus der Feierabend-Ampel. So sagen Ampel, Liste und Karte nie Verschiedenes. Nach dem Bescheid zählt nur eine Übergabe, die jünger ist als er.
- **Gemerkt wird nur, was das Büro tat** (`Evening` in `einstellungen.json`): wer wann welchen Text bekam, bis wann und mit welcher Kennung. Es wird gemerkt, bevor geschrieben wird. Nach einem Abbruch holt das Büro nach, wer nichts hörte, und erkennt
  an Text und Zeit, was schon im Briefkasten liegt: Niemand hört es zweimal, niemand gar nicht.
- **Beendet wird mit `/exit`, auf dem Weg von `/clear`** ([ADR 0042](0042-frisch-weitermachen.md)): Bitte in den Briefkasten (`gehen`), Startskript prüft und tippt, Antwort daneben (`gegangen`). `/exit` ist das zweite feste Wort, ein drittes gibt es
  nicht. Das Büro beendet keinen Prozess: Claude Code hört selbst auf und behält das Gespräch.
- **Nach Hause geht nur, wer nichts verliert:** frei, kein Helfer, nichts Uncommittetes oder Ungepushtes, Übergabe da, keine Rückfrage, Freigabe oder Nachricht offen. Das gilt auch für den Knopf in der Karte. Weiß die Ampel etwas nicht, geht niemand. Versteht das Büro bei jemandem den Zustand nicht mehr, bleibt er; melden sich
  seine Hooks nicht ([ADR 0045](0045-diagnose.md)), sagt es ihm der Nutzer und beendet ihn selbst.
- **Uncommittetes und Ungepushtes, das auch von anderen sein kann, entscheidet der Nutzer,** wie beim Weitermachen nach der Karte: Von selbst geht sie dann nicht, der Knopf bleibt. Arbeitet sonst niemand mehr in dem Ordner, muss sie es sichern, auch im
  Hauptordner. Dort nennt die Ampel für Ungepushtes nur das Team.
- **Eine offene Frage am Board hält niemanden auf.** Die Antwort geht nicht verloren: Sie steht am Board und kommt mit dem Einstieg zur nächsten Sitzung ([ADR 0040](0040-einstieg.md)).
- **Dreimal, dann der Nutzer.** Lehnt das Startskript ab, etwa weil Text in der Eingabezeile steht, oder läuft die Sitzung nach 90 Sekunden noch, versucht das Büro es noch zweimal. Danach steht oben, woran es liegt.
  Hängen mehrere am selben Grund, liegt es kaum an ihnen, sondern am Büro oder an einer neuen Fassung von Claude Code. Dann steht es auch in „Für dich“, mit dem Weg von Hand (`staying.py`).
- **Stille Hinweise gehen mit ihr.** Wer geht, liest sie nicht mehr, und der nächste Einstieg vom Board sagt dasselbe. Eine Nachricht, die weckt, hält sie dagegen immer hier, auch wenn sie erst nach dem Tippen von `/exit` kommt.
- **Wer den Abend aufhält, über den entscheidet der Nutzer.** Nach der Zeit geschieht nichts von selbst. „Ohne sie weiter“ lässt die Sitzung laufen; niemand wartet mehr auf sie, auch die Leitung nicht.
- **„Doch weitermachen“** nimmt den Bescheid zurück, wo ihn noch niemand gelesen hat, und schreibt allen anderen, auch wer nur den ersten Bescheid las und „Zwischenstand sichern und Schluss“ noch nicht. Wer gerade beendet werden soll, bleibt: Das Büro nimmt zuerst jede Bitte `gehen` zurück.
- **Wer gegangen ist und wiederkommt, bleibt.** Der Nutzer hat ihn zurückgeholt, also gilt für ihn dasselbe wie nach „Ohne sie weiter“, bis der Nutzer „Doch auf sie warten“ wählt. Dafür merkt sich das Büro, wer weg war.
- **Er endet von selbst,** wenn danach jemand Neues kommt, spätestens nach 16 Stunden. So schickt ein vergessener Feierabend am nächsten Tag niemanden nach Hause.
- **Mit dem Büro geht auch sein Feierabend.** Wer es schließt und wieder eröffnet, bekommt dasselbe Büro ohne Feierabend und kann ihn neu beginnen.
- **Währenddessen beginnt niemand von selbst die nächste Karte** (`goes_alone` in `freshening.py`), und das Büro stellt niemandem etwas zu ([ADR 0050](0050-aufgaben-zustellen.md)). Endet der Feierabend von selbst, ruht das Zustellen weiter: Karten gehen erst wieder hinaus, wenn der Nutzer es sagt.

## Folgen

- Wer im Terminal gestartet wurde, hört nichts und wird nicht beendet. Für ihn steht der Text zum Kopieren da. Ein sichtbares Fenster in Windows Terminal und Sitzungen, die vor diesem Stand gestartet sind, bekommen den Bescheid, `/exit` tippt dort der Nutzer.
- Alles, was von selbst Aufgaben zustellt, muss `office.evening` achten.
- Zwischen „alle fertig“ und „der Erste geht“ liegt das Meeting, wenn der Nutzer eines will ([ADR 0069](0069-meeting-und-tagesabschluss.md)).
- Zwei Büros nacheinander: Jedes hat seinen eigenen Feierabend, die Ampel gilt für den ganzen PC. „PC kann aus“ steht erst da, wenn in allen niemand mehr arbeitet. Ausschalten muss ihn der Nutzer.
