# ADR 0011: Verlauf in SQLite, Zahlen aus den Quellen

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Der Prüfer soll vor jedem Meeting Zahlen bekommen, die man nachzählen kann, auch für Tage, an denen das Büro nicht lief. Claude Code löscht Protokolle nach 30 Tagen, verglichen werden soll aber über Monate.
Manches steht nirgends: wie lange Godot für wen lief und wann jemand worauf wartete.

## Entscheidung

- **Was in Protokollen und Git steht, kommt immer von dort**, nie aus unserer Datenbank. Sonst hinge jede Zahl davon ab, ob das Büro gerade lief. Das gilt für alles, was gezählt wird;
  der Tagesverlauf zeigt auch Mitgeschriebenes ([ADR 0028](0028-tagesverlauf.md)).
- **`verlauf/` zählt, `verlauf.db` hält nur den Rest:** Zustände, Last je Minute, Anfänge von Nachrichten für 30 Tage, dazu die Zahlen je Runde für immer, als der JSON-Bericht von damals. Ändert sich später eine
  Zählregel, bleiben alte Runden, wie sie gezählt wurden; der Satz, wie gezählt wurde, liegt mit darin.
- **Ein Durchgang je Datei:** Protokolle werden zeilenweise gelesen, ein Vergleich zählt beide Zeiträume dabei zugleich. Nur für „wieder da“ kommt ein zweiter Durchgang über die Zeilen mit einem Fehler.
- **Ein Zeitraum sieht nichts nach seinem Ende**, aber alles davor, ohne es zu zählen: Eine Nachricht vom Freitag, die am Montag ankommt, gehört zum Freitag, und eine Rückfrage wartet an jedem Tag, an dem sie
  offen ist. Darum ergibt derselbe Zeitraum später dieselben Zahlen.
- **Alte Protokolle nur überfliegen:** Wurde ein Protokoll seit dem Beginn nicht mehr beschrieben, zählen darin nur Nachrichten, Namen und Rückfragen. Ein Suchmuster findet ihre Zeilen, das dauert etwa ein Siebtel der Zeit.
- **Nachrichten ohne die Sitzungsliste zuordnen:** Sie zeigt nur, wer jetzt läuft, und nach `/clear` eine andere Kennung. Zusammen gehören gleicher Text und passende Zeit; wie eine Sitzung hieß, verraten Texte, die
  nur sie gesendet hat. Die Liste gibt dem Ergebnis nur Namen, sonst hinge die Anzahl davon ab, wann man fragt.
- **Mitschreiben am fertigen Stand:** Das Gebäude zeigt einem `Witness` alle 2 Sekunden den Stand und jedes Ereignis genau einmal, auch ohne offene Seite. Quellen und Seite wissen davon nichts. Klappt das Schreiben nicht,
  steht „Verlauf“ unter `quellen`, das Büro läuft weiter.
- **Eine Datei, kurze Verbindungen:** Jeder Zugriff öffnet die Datenbank neu und schließt sie wieder, in einer Transaktion. Damit dürfen Büro und `officorama pruefen` gleichzeitig daran.
- **Runden nebenher:** Ein neues Meeting am Board ([ADR 0086](0086-team-ohne-dateien.md)) startet das Auswerten in einem eigenen Thread. Wird das Büro dabei geschlossen, fehlt die Runde, und der nächste Start holt sie nach; ihr Ende ist dann dieser Start.

## Folgen

- Eine Sitzung, die mit einer offenen Rückfrage beendet wurde, zählt als „Rückfrage ohne Antwort“, bis ihr Protokoll gelöscht ist. Dass sie beendet ist, steht nur in der Liste von jetzt.
- Steht dasselbe kurze Wort („Ok“) bei mehreren Absendern und kommt es erst nach über einem Tag an, zählt es zweimal, solange der Name des Absenders aus keiner anderen Nachricht bekannt ist.
- Nach einem Absturz fehlt höchstens die angefangene Minute.
- Fertige Aufgaben zählt der Bericht seit TB-132 nicht mehr, das tut das Board ([ADR 0073](0073-jedes-buero-am-board.md)). Runden in der Ablage behalten ihre Zahlen von damals.
- Ein gelöschter Branch nimmt seine nicht übernommenen Commits und gemeinsamen Dateien mit. Wer Runden vergleicht, hat sie trotzdem in der Ablage.
- Eine schnell vorgespulte Zusammenführung (fast-forward) hinterlässt keine Zeit. Ihre Commits gelten dann seit ihrem eigenen Datum als im Hauptbranch.
- Ändert sich der Aufbau der Datenbank, zählt `PRAGMA user_version` hoch, und `history_file.py` bringt alte Dateien nach. Runden dürfen dabei nicht verloren gehen.
- Neue Zahlen bekommen einen Eintrag als `Figure` mit einem Satz, wie sie gezählt werden, und eine Zeile in `tests/golden`, von Hand nachgerechnet.
