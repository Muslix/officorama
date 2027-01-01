# ADR 0037: Sitzungen laufen im Hintergrund, ihr Terminal zeigt das Büro auf Knopfdruck

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Jede Sitzung hatte ein eigenes Fenster von Windows Terminal, bei neun Leuten neun in der Taskleiste. Gebraucht wird es selten: für Freigaben, die Vertrauensfrage, eine Anmeldung oder einen Fehler beim Start. Am PC des Nutzers
ist geprüft: Eine Konsole mit `CREATE_NEW_CONSOLE` und `SW_HIDE` läuft normal, ihr Fenster ist ein klassisches (`ConsoleWindowClass`) und lässt sich von außen zeigen und verstecken. Eine Sitzung an der Vertrauensfrage steht in
keiner Sitzungsliste. Versteckt bliebe sie unbemerkt stehen.

**Was immer gilt:** Keine Sitzung läuft unbemerkt. Jede versteckte steht im Büro und ist mit einem Klick zu sehen. Versteckt wird nur, was das Büro selbst geöffnet hat.

## Entscheidung

- **Eine eigene Konsole statt Windows Terminal.** Reiter von Windows Terminal lassen sich einzeln nicht verstecken. Das Startskript (ADR 0021) bleibt dasselbe, nur öffnet es niemand mehr sichtbar. Wer lieber Fenster hat, wählt beim
  Starten „im Hintergrund“ ab; dann ist alles wie vorher.
- **Das Startskript sagt, welches Fenster seines ist.** Zu jedem Start gibt es eine Datei `start\<Briefkasten>.fenster` mit einer Zeile JSON je Meldung: Das Büro schreibt Sitzung und Beginn, das Skript die Nummer des Fensters und,
  falls es so kommt, den Fehler. Solange es läuft, hält es die Datei verschlossen. So findet ein neues Büro alle wieder, auch nach einem Absturz, und `officorama fenster` braucht keine Oberfläche.
- **Fensternummern vergibt Windows neu.** Eine gilt nur, solange das Schloss hält oder die Sitzung dazu läuft, und nur für ein klassisches Konsolenfenster. Sonst fasst das Büro sie nicht an.
- **Wer sich nach 15 Sekunden nicht meldet, hebt die Hand.** Das Büro kennt jeden schon vor dem Start (ADR 0033), also setzt es ihn an seinen Tisch und sagt, was es weiß: meldet sich nicht, mit einem Fehler beendet, Terminal ging nicht
  auf. Was Claude Code dort fragt, liest es nicht.
- **Ist ein Büro zu, kommen seine Fenster.** Was in keinem offenen Büro zu sehen ist, wird sichtbar.
- **Nach einem Fehler bleibt das Fenster,** bis der Nutzer die Eingabetaste drückt. Eine gewöhnliche Konsole ginge sofort zu und nähme die Meldung mit.
- **Das X ist ausgeschaltet.** Es beendete die Sitzung, und abfangen lässt es sich nicht: Windows schickt den Prozessen `CTRL_CLOSE_EVENT` und beendet sie nach wenigen Sekunden. Das Startskript nimmt darum den Eintrag „Schließen“ aus dem
  Systemmenü. Die Seite sagt es dazu und nennt `/exit`. Nach einem Fehler geht das X wieder.
- **Ein Klick markiert nichts** (Nachtrag vom 31.12.2026, TB-173). Solange in einer klassischen Konsole etwas markiert ist, hält Windows das Programm darin an, sobald es schreibt. Am PC stand so eine Sitzung still, die eine Nachricht schon abgeholt hatte, und meldete sich weiter als `idle`.
  Das Startskript schaltet darum QuickEdit in seinem Fenster ab (`SetConsoleMode` mit `ENABLE_EXTENDED_FLAGS`), auch in der gewöhnlichen Konsole, die sich ohne Windows Terminal öffnet. Das gilt nur für diese Konsole. Claude Code setzt den Modus danach auf `0x208`. Laut Quelltext von conhost (`SetConsoleInputModeImpl`) ändern sich
  QuickEdit und Einfügemodus nur, wenn eines ihrer eigenen Bits dabei ist, und das ist es dort nicht. Also bleibt QuickEdit aus.
- **Markierungen meldet das Startskript.** Über das Menü geht Markieren weiter, zum Kopieren. Das Skript läuft in derselben Konsole und fragt jede Sekunde `GetConsoleSelectionInfo`; das hält eine Markierung nicht auf. Solange es eine gibt, liegt im Briefkasten `markiert` mit einer Kennung.
  Das Büro bittet mit `entmarken` und derselben Kennung darum, sie aufzuheben, also trifft ein später Klick nie eine neue. Zieht der Nutzer noch mit der Maus oder nimmt Windows die Bitte nicht an, wartet sie, und das Skript versucht es jede Sekunde wieder.
- **Aufheben, ohne dass eine Taste ankommt:** `Esc` allein könnte Claude Code erreichen und dort einen Zug abbrechen, wenn die Markierung im selben Augenblick verschwindet. Das Skript schickt dem Fenster darum erst den Menüpunkt „Markieren“ und dann `Esc`. Dazwischen ist sicher etwas markiert, und so lange behält die Konsole jede Taste für sich.
  Der Menüpunkt „Kopieren“ höbe sie auch auf, überschriebe aber die Zwischenablage.
- **Lesbar wie Windows Terminal:** Cascadia Mono, sonst Consolas, 18 Punkte mal Anzeigegröße, 120 mal 36 Zeichen, 9000 Zeilen zurück, die Farben „Campbell“, UTF-8. Der Titel bleibt der Name der Rolle
  (`CLAUDE_CODE_DISABLE_TERMINAL_TITLE`).

Verworfen: ein Terminal in der Seite (ein eigenes Projekt, und Freigaben liefen dann durch das Büro) und ein Fenster außerhalb des Bildschirms (es stünde weiter in der Taskleiste).

## Folgen

- Bei Wiederholung, vertauschter Reihenfolge und mehreren Büros zugleich zählt, was Windows gerade zeigt, nicht was sich ein Büro gemerkt hat. Zweimal zeigen ist wie einmal.
- Bricht ein Start ab, bevor das Skript sein Fenster nennt, sagt das Büro fünf Minuten lang, dass das Terminal nicht aufging.
- Schießt jemand nur das Startskript ab, läuft Claude Code in dem Fenster weiter. Das Büro kennt es dann, solange es die Sitzung sieht.
- Beim Schließen fragt das Büro, ob die Versteckten weiterlaufen oder ihre Fenster zeigen sollen. Stürzt es ab, bleiben sie versteckt, bis es wieder läuft oder jemand `officorama fenster` aufruft.
- Skripte von früheren Starten schalten QuickEdit nicht ab und melden keine Markierung. Für sie bleibt der Hinweis nach zwei Minuten (ADR 0003).
- Eine Markierung allein ruft den Nutzer nicht: Meist kopiert er gerade etwas. In „Für dich“ steht erst, wer dabei eine Nachricht liegen lässt.
- Emojis und Reiter kann die klassische Konsole schlechter als Windows Terminal. Wen das stört, der wählt „mit Fenster“.
