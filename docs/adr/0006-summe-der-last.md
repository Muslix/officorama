# ADR 0006: Die Zeilen der Last ergeben immer den Rechner

- Status: angenommen
- Datum: 2026-12-28

## Kontext

Die Last soll sagen, welche Sitzung schuld ist, und zum Task-Manager passen. Die Werte der Prozesse ergeben zusammen aber nicht den Rechner: Kern, Treiber und gemeinsamer Speicher gehören
keinem, kurzlebige Prozesse stehen in keiner Aufnahme, `dwm.exe` meldet mehr Kartenspeicher, als es gibt, und die GPU hat mehrere Einheiten, deren Prozente sich nicht addieren lassen.

## Entscheidung

- **Der Rechner wird im Ganzen gemessen, „Übriges“ ist der Rest.** Fehlt den Prozessen etwas zur Summe, steht es dort als „Windows“. Melden sie zu viel, werden die Programme unter „Übriges“
  gekürzt. Die Zeile einer Sitzung ändert sich erst, wenn alle Sitzungen zusammen mehr melden, als der Rechner hat.
- **GPU:** Der Rechner zeigt die am stärksten belegte Einheit, wie der Task-Manager. Jeder Prozess bekommt davon den Anteil, den er an der Arbeit aller Einheiten hat. Benutzen alle dieselbe Einheit,
  ist das genau ihr Wert; sonst ist er kleiner als im Task-Manager, dafür stimmt die Summe.
- **Glätten:** vier Aufnahmen im Speicher, gerechnet von der ältesten zur neuesten. So bleibt auch der Mittelwert eine Summe. Speicher wird nicht geglättet, damit Beendetes sofort verschwindet.
- **Zeit ohne Schlaf** (`QueryUnbiasedInterruptTimePrecise`): Im Schlaf steht auch der Leerlauf still, sonst sähe der PC nach dem Aufwachen voll ausgelastet aus.
- **Größe der Karte über DXGI** mit ctypes statt einer neuen Abhängigkeit. `Win32_VideoController` hört bei 4 GB auf.
- **Eine Karte zählt einmal**, auch wenn DXGI sie unter zwei Kennungen nennt (am 30.12.2026 am PC gemessen: 31,5 statt 16 GB). Weggelassen wird nur, wer in den Leistungsindikatoren (`GPU Adapter Memory`) fehlt
  und nach Name und Größe einer Karte gleicht, die dort steht. Zwei gleiche eingebaute Karten stehen beide dort. Liefern die Indikatoren nichts, zählt jede Kennung.

- **Einheiten zählen je Karte.** Jede Karte hat ihre eigene „3D“-Einheit. Zusammengezählt wären zwei halb belegte Karten eine volle.
- **Unter 256 MB ist es kein eigener Kartenspeicher,** sondern der Rest, den Grafik im Prozessor für sich abzweigt. Das Büro sagt dann, dass es keinen gibt, statt einen vollen Balken zu zeigen. Was auf so einer Karte belegt ist, zählt auch nicht mit, sonst wäre mehr belegt als da.

## Folgen

- Je `Session.id` gibt es eine Zeile, auch wenn die Sitzung nach `/clear` beendet und in einem neuen Prozess fortgesetzt wird. Hat eine Person doch mehrere, zählt der Stand sie zusammen. Eine Person hat eine eigene Kennung, die `/clear` übersteht ([ADR 0009](0009-personen.md)); `assemble` ordnet ihr die Zeilen und Plätze aller ihrer Sitzungen zu.
- Hat der PC mehrere Karten, zählt ihr Speicher zusammen. Als GPU gilt die am stärksten belegte Einheit einer einzigen Karte.
