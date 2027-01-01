# ADR 0038: Der Nutzer arbeitet am Board, und je Büro gilt genau eine Quelle

- Status: angenommen
- Datum: 2026-12-29

## Kontext

Das Board gibt es ([ADR 0026](0026-board.md)), Sitzungen arbeiten daran ([ADR 0033](0033-board-fuer-sitzungen.md)), nur der Nutzer sah es nicht. Aufgabenwand und „Für dich“ kamen aus `AUFGABEN.md`. Während der Nutzer liest, zieht
und schreibt, ändern bis zu sechs Sitzungen dasselbe Board.

## Entscheidung

- **Es gilt nur das Board,** in jedem Büro ([ADR 0073](0073-jedes-buero-am-board.md)). Beides zusammenzulegen hieße raten, ob Karte 12 die Aufgabe 12 ist.
  Ließ sich `board.db` seit dem Start nie lesen, zeigt das Büro keine Aufgaben und sagt, warum.
- **Die Karten holt die Seite selbst.** Im Stand stehen nur Zahlen und `aenderung`; weicht die ab, holt `KnownBoards` das Board neu, je Büro höchstens eine Anfrage zugleich. 200 Karten zweimal je Sekunde zu schicken wäre Verschwendung.
  Raum, große Ansicht, Karte der Person und „Für dich“ lesen alle dasselbe `kanban` am Büro.
- **Was geht, sagt die Seite sofort, was gilt, sagt der Server.** `kanban.mjs` kennt die Schritte und nennt beim Ziehen den Grund. Alles andere, etwa dass eben jemand schneller war, entscheiden die Regeln in `rules.py`.
- **Wer zieht, sieht ein stehendes Bild.** Der neue Stand wird erst nach dem Loslassen gezeichnet. Losgelassen nennt die Seite beide Nachbarn: Ist einer inzwischen weg, gilt der andere.
- **Ein Entwurf kennt die Fassung, auf der er beruht.** Kommt eine Absage, bleibt der Text. Nur was beide geändert haben, muss der Nutzer ansehen; alles andere schickt die Seite gleich noch einmal.
- **Ziehen mit dem Browser** (HTML Drag and Drop), ohne Bibliothek: Es gibt keinen Build-Schritt, und der Nutzer sitzt an einem PC mit Maus. Für die Tastatur gibt es eigene Wege.
- **Commits kommen aus dem Verlauf** ([ADR 0028](0028-tagesverlauf.md)), erkannt am Titel. Dazu kommen die von heute aus dem Stand, die der Verlauf noch nicht mitschrieb: Er schreibt nur alle paar Sekunden, die Seite fragt sofort. Git für jede geöffnete Karte zu fragen dauert in großen Projekten zu lange. „#12“ allein zählt nicht: So heißen Pull Requests.
- **Die Vorführung zeigt ein Board.** Mit `--ohne-board` stehen dieselben Aufgaben noch in `AUFGABEN.md`: So bleibt auch das Übernehmen geprüft.

## Folgen

- Was noch in `AUFGABEN.md` steht, sieht der Nutzer erst am Board, wenn er es holt. Der Knopf über der Wand nennt, wie viel es ist ([ADR 0073](0073-jedes-buero-am-board.md)).
- Der Rückblick kommt weiter aus den Team-Dateien, das schwarze Brett seit [ADR 0052](0052-wissen.md) vom Board. Auch bis zum nächsten Meeting zählt das Board.
- Zu einer Karte stehen nur Commits der letzten 30 Tage da und nur solche, die das Büro sah.
- „Alle Büros“ braucht eine Anfrage je Büro.
- Was die Seite nicht hat, kann sie nicht filtern. Beschreibung, Dateien, Kommentare und Übergaben durchsucht seit [ADR 0076](0076-suche-am-board.md) der Server.
- Ein Entwurf lebt in der Seite. Lädt sie neu, ist er weg.
