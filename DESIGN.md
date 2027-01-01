# Gestaltung

Ein ruhiger, heller Raum, in dem man auf einen Blick sieht, was los ist. Kein Spiel und keine Tabelle.

## Raum

- Isometrisch 2:1, ein einziger Raum, von schräg oben, passt ohne Scrollen in 1920 × 1080 und bleibt ab 1280 × 720 lesbar. Unter 1280 × 560 Punkten steht oben eine leise Zeile, dass mit Strg und Minus alles hineinpasst; der Raum bekommt keine zweite Anordnung.
- Alles selbst gezeichnet (Canvas 2D, Formen aus Code). Keine fremden Bilder außer denen des Projekts auf dem Regal, keine Emoji als Symbole.
- Weiche, klare Körper mit drei Helligkeiten je Fläche (oben hell, links mittel, rechts dunkel) und einem weichen Bodenschatten. Keine Pixelgrafik, keine Umrisslinien.
- Menschen etwa eine Tischhöhe größer als der Tisch: Kopf, Haare, Oberkörper, Arme, Beine einzeln bewegt. Jede Person ist an Haar, Kleidung und Tischfarbe
  wiederzuerkennen, auch ohne Namensschild.
- Tische, Wege und Plätze stehen als Maße in `static/room/floorplan.mjs`, Farben der Plätze und Wände in `static/room/colours.mjs`. Die Farbe gehört dem Platz, und einen Platz hat je Büro nur eine Rolle: So
  hat eine Rolle überall dieselbe, am Tisch, auf Karten, Bändern und Nachrichten. Tische ohne Rolle sind grau und leer, bis jemand daran sitzt.
- Was auf einem Tisch steht, sagt, was dort gemacht wird (Spec 2). Es bleibt klein und am Rand, verdeckt nie Bildschirm, Hände oder Papierstapel und leuchtet nur, wenn jemand da sitzt.
- Namensschilder hängen über den Köpfen: Name, darunter, was die Person tut. Keines verdeckt ein anderes, keines ragt über den Rand.
  An Testrechnern und Renderplatz hängen sie daneben: Büroname und laufende Schirme bleiben frei.
  Stehen zwei beieinander, hängen ihre Schilder voneinander weg, damit man beide Gesichter sieht.
  Eine dritte Zeile in Petrol hat nur, wer nicht mit der Voreinstellung läuft („Sonnet, medium“).
- Sprechblasen stehen über dem Schild dessen, der spricht, mit der Spitze zu ihm: im Hellen Petrol mit weißer Schrift, im Dunkeln umgekehrt. Höchstens drei Zeilen, im Meeting sieben, der ganze Text steht im Tooltip.
  Fragt jemand den Nutzer etwas, ist die Blase bernsteinfarben wie sein Schild und etwas schmaler. Die anderen Schilder machen ihr und dem Gesicht darunter Platz, sie selbst bleibt bei ihrer Person.
  Weil sie stehen bleibt, hängt sie an keinem Tisch vor einer der Tafeln: Dort rückt sie zur Seite, das Schild bleibt über dem Kopf.
  Sie liegen über allen Schildern. An den Testrechnern dürfen sie für diese Sekunden den Büronamen verdecken.
- Der Papierstapel neben dem Bildschirm zeigt, wie voll der Kontext ist: weiß, von einem Blatt bis zu sechs Lagen, frei von allem anderen auf dem Tisch. Er hat keine Zahl und keine Warnfarbe, beides steht in der Karte.
- Der Nutzer selbst („Du“) trägt helle Kleidung, die sonst niemand hat. Sein Schild ist schmal, ohne zweite Zeile und kein Knopf.
- Zettel mit einer Nachricht sind petrolfarben wie die Blasen. Weiß gehen sie zwischen den Papieren auf dem Tisch unter.
- Am Besprechungstisch bleiben die Gesichter frei: Ein Schild hat dort nur, wer dran ist, wer auf den Nutzer wartet und wessen Karte offen ist. Auf ihm steht unter dem Namen die Rolle.
  Wer vorn sitzt, hat es rechts neben sich, sonst läge es über denen gegenüber.
- Neue Ideen sind ein Glas auf dem Besprechungstisch, vorn, frei von Kanne, Karaffe und Tassen: je Idee ein gefalteter Zettel, bis sieben. Darüber ein kleines rundes Schild mit der Zahl in Petrol, nie Bernstein: Ideen haben Zeit.
- Unter dem schwarzen Brett hängt ein kleiner Kasten mit Schlitz. Je offenem Beitrag schaut ein weißer Zettel heraus, höchstens so viele, wie hineinpassen. Eine Zahl steht nicht daran: Was auffiel, drängt nicht.
- Karten an der Aufgabenwand haben die Tischfarbe ihrer Person, fertige sind blasser und haben einen Haken. Zettel am Brett sind weiß mit einer Nadel in der Tischfarbe, die Änderung aus
  dem letzten Rückblick ist petrol und hängt vorn. Text steht darauf erst in der großen
  Ansicht, im Raum sind es Striche. Alle drei Tafeln sind auch am Abend beleuchtet. Ihre Überschriften sind eng gesetzt und ab 1280 × 720 ganz zu lesen.
- An der rechten Wand folgen Schild, Aufgabenwand, schwarzes Brett, Arbeitsregeln und Tür. Vor den Arbeitsregeln steht nichts.
- Die Tafel mit den Arbeitsregeln ist hell wie die Aufgabenwand und heißt im Raum in jeder Größe „Regeln“, denn „Arbeitsregeln“ passt bei 1280 × 720 nicht. Je geltender Regel hat sie einen grauen Strich, in Spalten zu zehn, höchstens 30, nie Text.
  Ein Vorschlag der Leitung hängt unten rechts als bernsteinfarbener Zettel, höchstens drei. Die Striche enden davor, und was daneben keinen Platz hat, fehlt.
- Über der Kaffeeecke hängt ein dunkler Bildschirm mit der Zahl der offenen Branches groß und ein paar Linien daneben. Er leuchtet bei Tag und Nacht gleich und ist nie bernsteinfarben: Offene Branches sind keine Frage an den Nutzer.
- Auf dem Bücherregal unter den Fenstern stehen die drei neuesten Bilder des Projekts in schlichten dunklen Rahmen mit hellem Passepartout, das neueste in der Mitte, zwischen den Pflanzen. Es sind die einzigen fremden Bilder im Raum. Am Abend dunkeln sie mit. Ein petrolfarbener
  Rand zeigt unter der Maus, dass man Rahmen und Regal anklicken kann. Ohne Bilder ist alles wie ohne Mediathek.
- Gibt es Klänge, steht statt der kleinen Pflanze rechts vom mittleren Rahmen ein Plattenspieler aus Holz auf der Fensterbank, der Deckel offen, eine Platte mit petrolfarbenem Etikett aufgelegt.
- Über jedem Testrechner hängt ein kleines Schild mit dem Namen dessen, der ihn nutzt. Was über der Oberkante der Wand steht („2 Fragen an dich“, „Jemand wartet …“), verdeckt weder Namen noch Tafeln.
- Wer auf den Nutzer wartet, hat ein ganz bernsteinfarbenes Schild. Auch offene Fragen an ihn sind bernsteinfarben, als Karte und als Schild über der Wand, ebenso vorgeschlagene Arbeitsregeln als Zettel an ihrer Tafel; beantwortete sind grau und hängen dahinter. Dieselbe Farbe hat die Zahl im Symbol des Fensters.
- Über einem leeren Tisch steht ein kleiner gestrichelter Kreis mit einem Plus, leiser als jedes Namensschild. Erst unter der Maus wird er petrolfarben, auch wenn sie auf den Tisch zeigt. Auch im Meeting bleibt er stehen.
- Helfer sind vier Fünftel so groß wie das Team und sitzen auf niedrigen grauen Hockern vor dem Tisch, halb zum Betrachter gedreht, den Laptop auf den Knien. Codex hat einen hellen Helm mit dunklem Visier, zwei Augen und einer Antenne; Ohren und Antenne haben die
  Farbe des Tischs. Ein Helfer von Claude ist ein Mensch mit Weste in dieser Farbe. Gäste sind grau, und auch ihr Tisch bleibt grau.
- Das Schild eines Helfers ist eine Zeile, kleiner als jedes andere: nur sein Name, was er tut, steht in Tooltip und Karte. Die anderen Schilder lassen sein Gesicht frei. Sein Zettel ist petrol, das Ergebnis weiß und liegt gut zwanzig Sekunden an der Tischkante.
- Texte (Namen, Sprechblasen, Tafeln) sind HTML über dem Canvas: scharf, markierbar, für Vorleseprogramme lesbar.

## Karte und Leisten

- Der Raum bleibt die Hauptsache: Karte und Leisten sind flach und ruhig. In der Karte trennen feine Linien die Abschnitte, keine Kästen.
- Die Karte steht rechts neben dem Raum, nie darüber. Er rückt zur Seite, wenn sie sich öffnet.
- Voll gefüllt mit Bernstein ist oben nur, wer auf den Nutzer wartet. Alles andere dort ist leise Schrift. Die Ampel ist ein leerer Ring, gefüllt in Petrol, wenn der PC aus kann.
- „Für dich“ steht oben ganz links, mit der Zahl in Grau: Ob es eilt, sagt die Farbe daneben. In der Liste hat jeder Eintrag vorn einen Punkt, gefüllt in Bernstein, was der Nutzer beantworten muss, ein leerer
  Ring für eine Warnung, für neue Ideen, Neues in der Mediathek und alles um ein Meeting. Erst wer und wo, dann der ganze Satz. Knöpfe haben Warnungen, Rückfragen und Fragen vom Board, sonst ist der Eintrag selbst die Fläche zum Klicken.
- Die Antworten auf eine Rückfrage stehen untereinander über die ganze Breite: fett die Antwort, darunter leise die Erklärung, dünner Rand ohne Füllung. Gewählt ist sie in Petrol gefüllt; wo mehrere gehen, hat sie vorn ein
  Kästchen. Darunter das Feld für etwas Eigenes. „Antworten“ ist der eine gefüllte Knopf und blass, solange etwas fehlt. Er bleibt unten stehen, während die Fragen darüber rollen, bei einer einzelnen samt dem Feld. In der Karte stehen die Fragen ganz oben, gleich unter „Wartet auf dich“.
- Die Antworten auf eine Frage vom Board haben denselben dünnen Rand, sind aber kurz: Sie stehen nebeneinander und brechen um, darunter das Feld für eine eigene. Ein Klick genügt, einen Knopf zum Abschicken braucht nur die eigene.
- „Meeting fällig“ ist petrolfarbene Schrift, kein Bernstein: Darauf wartet niemand. Die Leiste zum Meeting steht rechts unten neben dem Raum, schmal genug, dass sie nie über dem Boden liegt.
- Eine Änderung aus einem Meeting hat in „Für dich“ einen leeren Ring und drei gleich leise Knöpfe, „So machen“, „Ändern“ und „Nicht“: Sie eilt nicht. „Ändern“ klappt Satz und Rollen darunter auf. Im Protokoll steht ein Vorschlag im gestrichelten Rahmen, gefüllt in Petrol ist erst, was gilt.
- Eine vorgeschlagene Arbeitsregel sieht dort genauso aus. Der Text beider ist gesetzt wie unter „Arbeitsregeln“.
- Das Gespräch ist Text auf der Fläche der Karte, keine Sprechblasen. Was der Nutzer schrieb, hat links einen Strich in Petrol und ist sonst gesetzt wie eine Antwort. Schritte dazwischen sind eine leise Zeile, „Neues Gespräch“ steht in einer feinen Linie. Code hat den Grund der
  Seite und bricht um, eine breite Tabelle rollt für sich. Groß nimmt die Karte gut die Hälfte des Fensters, die Zeilen bleiben höchstens 760 Punkte lang. Eine Rückfrage steht auch groß über dem
  Gespräch; ist sie lang, rollt sie für sich, damit beides zu sehen bleibt. Nur in einem niedrigen Fenster rollt die ganze Karte.
- Eine neue Antwort ist ein gefüllter Punkt in Petrol, oben rechts am Schild und neben dem Namen in der Leiste. Nie Bernstein: Darauf wartet niemand.
- Die Karte eines Helfers sieht aus wie die einer Person, ohne Fuß: Zu steuern gibt es nichts, das sagt ihr letzter Abschnitt leise. Beide sind nie zugleich offen. In der Karte der Person ist er eine einzige, gekürzte Zeile ohne Überschrift, damit das Ende des Gesprächs zu sehen bleibt. In der Leiste steht sein Name klein auf grauem Grund neben dem der Person.
- Der Fuß der Karte ist mit einer kräftigeren Linie abgesetzt: wartende Nachrichten, Feld, „Senden“ links, „Hold“ rechts, darunter leise „Terminal zeigen“ oder „Fenster nach vorn“, bei einem sichtbaren Terminal daneben „Terminal verstecken“.
  Wartet jemand im Terminal, steht der Knopf stattdessen als Rahmenknopf oben unter dem Satz, worum es geht, ebenso in „Für dich“. Steht jemand still, ist dieser Satz bernsteinfarben, und daneben steht bei einer Markierung „Markierung aufheben“.
  Kann das Büro einer Session nicht schreiben, ist er eine einzige Zeile: links leise der Grund, rechts „Fenster nach vorn“. Ist jemand weg, steht dort „Im Büro fortsetzen“, der eine gefüllte Knopf.
- Anhänge stehen zwischen Feld und „Senden“ als kleine Kacheln, drei nebeneinander: das ganze Bild, darunter der Name, oben rechts ein Kreuz auf eigenem Grund. Was kein Bild ist, zeigt seine Größe.
  Schwebt eine Datei darüber, bekommt das Feld einen Rahmen in Petrol.
- Was sich aufklappen lässt, hat davor ein kleines Dreieck in Petrol, zu zeigt es nach rechts, offen nach unten. Hinter einer Zeit steht es im Zwischenraum, damit alle Texte auf einer Linie beginnen. Aufgeklappt steht der
  Text in derselben Schrift da, ohne Kasten, und beginnt oben im sichtbaren Teil.
- Ändern zwei dieselben Dateien, steht das bei beiden als gewöhnlicher Abschnitt unter der Aufgabe, ohne Farbe und ohne Zeichen: Die Warnung steht in „Für dich“. Die Dateien stehen klein und leise untereinander.
- „Jemanden starten“ steht mitten über dem Raum: oben die Vorlagen als Knöpfe in einer Reihe, die eigenen mit gestricheltem Rand, dann die Rollen in zwei Spalten, Modell und Aufwand, das Feld für den ersten Auftrag, „Neu beginnen“ gefüllt, darunter die früheren Sessions als Zeilen mit Titel, Zeit und dem Modell von zuletzt. Eine Rückfrage erscheint darunter, nie als neues Fenster. Ganz unten steht der Haken „Im Hintergrund“ mit einem leisen Satz, was dann geschieht.
  Zu einer fertigen Vorlage steht nur ihre eine Rolle da. Das Feld wächst mit dem Text bis etwa sieben Zeilen und rollt dann. „Worum geht es?“ und „Als Vorlage speichern …“ kommen erst dazu, wenn ein Auftrag dasteht.
- Wählt der Nutzer in der Karte eine andere Rolle, steht über der Liste in gewöhnlicher Schrift, wenn die bisherige danach niemand mehr hat, darunter als Verweis „Neue Session starten …“.
- Eine Rolle zur Auswahl ist ein Knopf mit ihrem Namen und darunter leiser, was sie macht, links der Strich in der Farbe ihres Tischs. In der Karte stehen sie untereinander und machen dem übrigen Inhalt Platz, solange gewählt wird; sind es viele, rollt nur die Liste. Auf der Karte
  selbst steht der Satz leise unter der Rolle, bei einer offenen Rückfrage nur in einer Zeile.
- „Nach der Karte“ steht unter dem Kontext, nur wenn eine Karte abgegeben ist: höchstens ein gefüllter Knopf für das, wozu das Büro rät, der andere Weg leise darunter. Was fehlt, steht als Liste ohne Warnfarbe da. Auf dem Schild steht „Karte fertig“ statt „frei“.
- „Feierabend“ steht als leiser Knopf in der Leiste oben und zählt mit, solange er läuft. In seiner Ansicht hat jede Zeile links den Strich in der Farbe ihres Tischs. Nur wer den Abend aufhält, bekommt die Warnfarbe und Knöpfe und steht oben; „Fertig“ und „Zu Hause“ stehen in Petrol. Auf dem Schild
  steht die Stufe leise wie „frei“.
- „Übergeben und frisch weitermachen“ steht unter dem Kontext als leise Schrift, über 80 % mit Rand. Beim Warten steht dort „Ablösung“ mit einer Liste, was fehlt, ohne Warnfarbe: Es ist normal, dass es dauert. Der gefüllte Knopf
  „Frische Session starten“ erscheint erst, wenn nichts mehr fehlt. Auf dem Schild steht dann „Hat übergeben“ und nach dem Ablösen „Fenster kann zu“, bei einem Terminal im Hintergrund „Ist abgelöst“, alles leise wie „frei“.
- Modell und Aufwand sind zwei Auswahllisten, im Startfenster und in der Karte dieselben: Aufgeklappt steht zu jedem Eintrag ein kurzer Satz. In der schmalen Karte steht die Beschriftung darüber, damit nichts gekürzt wird.
- Was allen gilt, steht oben rechts hinter einem Strich als leise Schrift. Nur „Weiter für alle“ ist petrolfarben: Es steht nur da, wenn jemand angehalten ist, und soll nicht vergessen werden.
- Balken zeigen eine Menge und sind deshalb alle in Petrol, „Übriges“ grau. Wessen Balken es ist, sagen Name und Tischfarbe an der Taste. Neben jedem Balken steht die Zahl.
- Die Ansicht „Verbrauch“ liegt unten rechts über dem Raum, über der Taste, die sie öffnet. Erst ob das Limit reicht, dann das Team, dann die Personen: Sätze vor Zahlen, Zahlen vor Rohwerten. Gewählt ist, was in Petrol steht. Darunter „Je Karte“: links trägt der Titel, der Balken vergleicht die gezeigten Karten miteinander. Codex folgt mit eigener Überschrift, nie in derselben Tabelle: Es ist ein anderes Abo. Ganz unten „Bis zur ersten Arbeit“: Dateinamen dürfen umbrechen, Zahlen nicht.
  Vor jedem Namen steht seine Tischfarbe; wer nicht mehr da ist, hat keine.
- Namen in den Leisten kürzen sich mit „…“, in der Karte steht immer alles. Lange Wörter trennt der Browser nach Silben. Nur was keine Silben hat, etwa ein Pfad, bricht irgendwo.
- Schrift hat auf jedem Grund mindestens 4,5:1 Kontrast, geprüft mit axe in Hell und Dunkel.

## Große Tafeln

- Aufgabenwand und Brett sehen groß aus wie im Raum: helle Tafel mit sechs Spalten, Zettel auf dunklem Filz. Sie wachsen in einer Viertelsekunde von dort, wo sie hängen, außer „Bewegung“ ist aus.
- Am Brett liegen Suche, Hinweise und Formular als helle Streifen auf dem Filz, die Suche bleibt beim Rollen oben stehen. Vor dem Verfasser stehen fett Nummer und Art, eine eigene Farbe hat die Art nicht. Überholtes ist grau und
  durchgestrichen, „Seit 60 Tagen von niemandem gelesen“ und „Vorschlag“ bernsteinfarben. Knöpfe an den Zetteln sind klein und nie gefüllt.
- „Aufgefallen“ ist ein dunkleres Feld auf dem Filz, mit denselben Zetteln wie das Wissen und eigener Überschrift. Vorn stehen die offenen, der Ausgang steht grau darunter, Erledigtes ist blasser.
- Jede Karte zeigt ihren ganzen Text. Lange Spalten rollen einzeln, damit die Überschriften stehen bleiben. Sind die Spalten schmal, steht der Text unter seiner Beschriftung statt daneben.
- **Arbeitsregeln** groß sind dieselbe helle Tafel, aber eine ruhige Liste statt Karten: links, für wen, daneben die Regeln, höchstens 1.240 Punkte breit. Die Überschrift einer Gruppe bleibt beim Rollen stehen, solange ihre Regeln vorbeiziehen; neben einer offenen Karte steht sie über ihnen.
  Die Regeln sind je Gruppe durchnummeriert und durch feine Linien getrennt. Ihr Text ist gesetzt wie der einer Karte, mit Fettem, Code und Listen. Darunter steht leise, von wem und seit wann. Rechts stehen als leise Knöpfe ↑, ↓, „Ändern“ und „Abschaffen“; eine aus einem Meeting hat kein „Ändern“. Nur ein Vorschlag hat einen Rahmen, er steht ganz oben, seine Überschrift ist bernsteinfarben. Verlauf und Vergangenes sind zugeklappt.
  Über allem bleibt eine Zeile frei für das, was gerade geschah, eine Absage in Rot. Gilt noch eine Datei daneben, steht vor den Gruppen ein ruhiger Kasten in der Farbe der Hinweise mit einem Knopf, keine Warnfarbe.

## Ideen durchgehen

- Eine einzige Karte in der Mitte, höchstens 720 px breit, mit dem Strich in der Tischfarbe dessen, der die Idee hatte. Der Titel ist das Größte auf der Seite. Beschriftungen stehen leise links, der Text rechts davon.
- Gefüllt ist nur „Machen“, doppelt so breit wie „Später“ und „Nein“. Jeder Knopf zeigt seine Taste. Darunter ist immer Platz für das, was gerade geschah, und für „Zurücknehmen“: So rückt nichts unter der Maus weg.
- Sind alle entschieden, steht dort nur ein Satz und wie es weitergeht, keine Zahlen und kein Lob.

## Board

- Dieselbe helle Tafel, oben eine einzige Zeile: links die neue Karte mit dem einen gefüllten Knopf, rechts leise die Filter. Darunter steht immer eine Zeile frei für das, was gerade geschah, eine Absage in Rot. So rückt beim Ziehen nichts.
- Aufträge stehen zwischen dieser Zeile und den Spalten, in einem Streifen mit dünnem Rand: je Auftrag eine Zeile, Nummer fett, dann seine erste Zeile, grau, wie weit er ist. Bernstein steht nur rechts, wo er auf den Nutzer wartet. Nach etwa sieben Zeilen rollt der Streifen.
  Das Feld für einen neuen öffnet sich darüber. „Auftrag …“ ist ein Knopf mit Rand, gefüllt ist nur „In Auftrag geben“ im offenen Feld. Ohne Aufträge nimmt nichts davon Platz.
- Karten sind schmal und kurz: oben Nummer, Priorität und wer, dann der Titel in Fett. „Dringend“ und „Hoch“ sind fette Schrift, keine Farbe; „Normal“ steht nicht da. Oben der Strich in der Tischfarbe, beim Nutzer in Petrol, grau, wenn
  sie niemandem gehört. Bernstein sind nur die Fragen.
- Wo das Suchwort steht, wenn die Karte es nicht zeigt, steht unter dem Titel in normaler Schrift, höchstens sechs Zeilen je Stelle. In der offenen Karte hat diese Stelle einen Grund in blassem Petrol, bis eine andere Karte aufgeht.
- Unter den Antworten steht leise, an wen sie gehen. Eben Beantwortetes liegt grau unter den offenen Fragen, die Frage auf zwei Zeilen, und rollt für sich. Rot ist dort nur, was das Büro nicht zustellen kann.
- Beim Ziehen bleibt die Karte blass an ihrem Platz. Ein Strich in Petrol zeigt, wohin sie käme. Eine Spalte, in die sie darf, ist ein wenig petrolfarben, eine andere ein wenig rot, und der Grund steht darüber.
- Die offene Karte steht rechts neben den Spalten, durch eine Linie getrennt, und nimmt etwa ein Drittel. Sechs Spalten brauchen je 156 Punkte; ist es enger, rollen sie zusammen seitwärts, und ist es sehr eng, nimmt die Karte die ganze
  Tafel ein. Darin trennen kleine graue Überschriften die Abschnitte, keine Kästen; nur was der Nutzer gerade bearbeitet, hat einen Rahmen.
- Unter dem Titel einer Karte steht höchstens eine Zeile dazu, wo sie steht: worauf sie wartet und warum noch („Wartet auf 8: geprüft, aber noch nicht im Hauptbranch“), zu wem sie unterwegs ist („Zugestellt an Spiel“) oder dass sie frei wurde („Frei: 12 ist fertig“). Keine davon hat eine eigene Farbe. In der offenen Karte steht der abgegebene Stand als Satz unter den Personen, ebenso ohne eigene Farbe.
- Der Nachweis beginnt mit dem, was fehlte, und dem Grund, halbfett in Bernstein: Danach fragt zuerst, wer prüft. Dann kommt in normaler Schrift, wie geprüft wurde, mit den Kacheln darunter, und leise, was sich nicht nachsehen ließ.
- „Nächste Aufgabe von selbst“ ist ein Häkchen unter „An alle im Büro“, darunter nebeneinander die beiden Grenzen und ein leiser Satz, was gerade gilt. Dass etwas anhält, ist normal und keine Warnung. In der Karte einer Person ist „Nächste Karte geben“
  ein Knopf mit Rand, kein gefüllter.
- Im Raum hängen am Board sechs schmale Spalten, die Überschriften etwas kleiner.

## Team einrichten

- Liegt über dem Raum wie die Tafeln, mit derselben Überschrift. Links werden die Rollen gewählt, rechts stehen auf einer hellen Fläche die Regeln zum Anfangen, jede mit Haken und in einem Feld, das mit dem Text wächst; für wen sie gilt, steht leise darunter, nur wenn es nicht alle sind.
  Neben einer offenen Karte rücken die Regeln unter die Rollen.
- Jede Rolle hat links einen Strich in der Farbe des Platzes, den sie bekommt; ohne eigenen Platz ist er grau. Eine eigene Rolle hat darunter eine leise Auswahlliste für das, was auf ihrem Tisch steht. Was sie macht, steht leise unter ihrem Namen auf einer gepunkteten Linie: So sieht man, dass sich der Satz ändern lässt. Er bricht um,
  statt sich zu kürzen. Wer nicht angehakt ist, tritt zurück.
- Oben steht als Auswahlliste, was entsteht, und darunter leise, warum das Büro es annimmt. „Zu zweit anfangen“ ist nur ein Verweis, kein zweiter Knopf.
- Der eine Knopf heißt „Team einrichten“. Darunter steht immer, dass alles ans Board kommt und im Projekt keine Datei entsteht. Eine Absage steht in Rot direkt darüber.
- „Team einrichten …“ in der Leiste oben ist petrolfarben, denn es steht nur da, solange es etwas einzurichten gibt.

## Team

- Liegt über dem Raum wie „Team einrichten“ und sieht so aus: links die Rollen mit dem Strich in der Farbe ihres Tischs, rechts auf einer hellen Fläche, wo die Rollen stehen, und solange in der Datei noch eine Tabelle steht, die Nachricht an die Leitung oder was dort anders ist, mit einem gefüllten Knopf. Neben einer offenen Karte steht sie darunter. Ist sie lang,
  rollt der Text, der Knopf bleibt zu sehen.
- Jede Rolle ist eine Zeile: Name und leise darunter, wer sie hat; daneben die Aufgabe; rechts „Ändern“ und „Ausblenden“ als Verweise. „Ausblenden“ ist grau, solange sie jemand hat, der Tooltip sagt es.
- Eine eigene Rolle hat unter der Aufgabe dieselbe leise Auswahlliste für ihren Tisch wie unter „Team einrichten“. Davor steht in derselben Form, womit die Rolle startet, ohne die Sätze dazu; der Aufwand nur, wenn sie eine eigene Wahl hat, und leise „Gilt ab dem nächsten Start“, solange jemand sie hat. Tippt der Nutzer im Formular für eine neue eine Rolle, die das Büro kennt, zeigt sie gestrichelt und
  gesperrt, was diese mitbringt, statt zu verschwinden: So springt beim Tippen nichts.
- Was das Büro übernommen hat, steht leise über der Nachricht. Eine andere Tabelle ist ein Angebot, keine Warnung: ohne eigene Farbe, denn Bernstein hieße, der Nutzer sei dran.
- Zum Ändern geht die Zeile an ihrer Stelle auf. Ausgeblendete Rollen stehen darunter, blasser.
- „Neue Rolle“ ist ein Knopf mit Rand gleich neben der Überschrift und nie weggerollt. Das Formular geht direkt darunter auf und schiebt die Rollen nach unten, der Cursor steht im Namen. Danach steht an seiner Stelle ein Satz mit „Jetzt starten“, gefüllt.
  Im Fenster zum Starten und unter „Team starten“ steht „Neue Rolle …“ als Verweis unter der Auswahl, und das Formular nimmt den Platz des übrigen Inhalts ein, solange es offen ist.
- **Arbeitsregeln** sind hier nur eine leise Zeile mit ihrer Zahl und „Zur Tafel“. Sie steht unter den Rollen und rollt nicht mit.
- **Arbeitsregeln aufs Board holen** hat die zwei Spalten von „Aufs Board holen“. Links steht je Absatz ein Haken, darunter leise, für wen er gilt und warum er nicht angehakt ist; „Ändern“ klappt Text und Rollen auf. Was abgewählt ist, wird leise. Rechts steht, was in der Datei bleibt, zuletzt leise ein Satz über das, was nicht nach einer Regel aussieht, darunter fest der Knopf mit der Zahl.
- „Tagesverlauf“, „Tagesabschluss“ (sobald es einen gibt), „Team“, „Schlanke Sessions“, „Zahlen“, „Sicherung“ und „Diagnose“ stehen als leise Knöpfe nebeneinander unten links im Raum. Dahinter steht das letzte Ereignis; reicht der Platz nicht, wird nur es gekürzt.
- „Branches“ liegt wie „Sicherung“ über dem Raum: links die Branches in drei Gruppen, rechts auf der einen hellen Fläche der Verlauf, darunter der gewählte Commit. Der Hauptbranch ist die linke Linie in Petrol, die anderen haben je Spur eine eigene Farbe. „Zusammenführen“ steht an der Karte und am wartenden Branch in derselben Form: ein Satz, darunter Dateien und Ausgabe, ein Hauptknopf. Was schiefging, steht dort in der Farbe der Fehler. „Aufholen lassen“ ist daneben ein ruhiger Knopf; danach steht an seiner Stelle ein Satz, wer gebeten ist oder warum es stockt, und unter der Überschrift, wie viele noch in der Reihe sind.
  Führt das Büro von selbst zusammen, steht darüber und über den Spalten des Boards derselbe schmale Streifen: ein Satz, rechts ein leiser Knopf, darunter die wartenden Karten als Verweise. Er rollt, statt das Board zu verdrängen, und ist nur bernsteinfarben, wenn der Nutzer dran ist.
  Ein Konflikt ist bernsteinfarben, „glatt“ leise grün. In einer Änderung sind neue Zeilen grün und entfernte rot hinterlegt, Plus und Minus stehen immer dabei.
- Rechts daneben liegt der Reiter „Pull Requests“: je Zeile Nummer und Titel als Link, darunter Branch und Person, dann kleine Schilder in Worten. Gefüllt und bernsteinfarben ist nur „Wartet auf dich“; „Rot“ und „Konflikt“ sind rote, „grün“ grüne Schrift, alles andere bleibt leise.

## Team starten

- Im leeren Büro steht der Knopf groß mitten vor dem Raum, zweizeilig: was er tut, darunter welches Team. Die Schilder an den Tischen weichen ihm aus. Sobald jemand da ist, steht er stattdessen als Wort in der Leiste oben, nie beides.
- Liegt über dem Raum wie „Sicherung“: links die festen Teams, rechts auf der einen hellen Fläche, wer kommt, mit dem Strich in der Farbe des Tischs. Wer schon da ist, braucht nur eine Zeile, sein Häkchen ist grau.
- Unter der Liste stehen zwei leise Sätze zu Arbeitsspeicher und Wochenlimit, dann der eine gefüllte Knopf mit der Zahl: „2 Sessions starten“. Rot ist nur der Satz, dass der Speicher nicht reicht. Die Liste rollt, der Knopf bleibt zu sehen.
- Während das Team kommt, steht je Zeile ein Wort dazu. Wer noch wartet, ist blass. Rot ist nur, warum es bei jemandem nicht ging.
- „Löschen“ fragt an seiner Stelle nach: „Wirklich löschen?“. Ein Klick woandershin heißt nein.

## Schlanke Sessions

- Liegt über dem Raum wie „Sicherung“: links der Schalter und für wen es gilt, rechts auf der einen hellen Fläche die Häkchen. Der Schalter ist petrolfarben, wenn er an ist. Ein Satz darunter sagt, was er gerade bewirkt.
- „Alle“ steht über den Rollen, die haben den Strich in der Farbe ihres Tischs. Gewählt ist, was petrolfarben gefüllt ist.
- Je Zeile Häkchen, Name, leise darunter, wozu es gut ist oder woher es kommt, und rechts leise, wie oft es benutzt wurde. Was schon alle behalten, ist bei einer Rolle grau und fest angehakt.
- „Speichern“ ist der eine gefüllte Knopf und blass, solange es nichts zu speichern gibt. Die Liste rollt, der Knopf bleibt zu sehen.

## Reiter, Gebäude und leere Seite

- Reiter sind leise Schrift ohne Kästen. Nur der aktuelle hat eine Fläche. Davor ein kleines Feld in der Wandfarbe des Büros, dahinter die Zahl der Arbeitenden und in Bernstein, wie viele warten.
- Werden es zu viele Reiter, rollt die Reihe, Namen kürzen sich mit „…“. Unter 1.500 Punkten Breite weichen das Wort „Officorama“ und die Beschriftung von „Büro eröffnen“, nie die Reiter.
- „Verbunden“ steht nicht da, nur wenn die Verbindung fehlt.
- Im Gebäude stehen die Räume ohne Rahmen auf dem Hintergrund, so groß wie möglich, der Name darunter. Wer wartet, hat dort statt des Schilds einen bernsteinfarbenen Punkt über dem Kopf.
- Ist nach dem Feierabend der Letzte gegangen, geht das Licht aus: Der Raum ist dunkel wie am Abend, auch im Hellen, und keine Lampe brennt. Kommt jemand, geht es wieder an.
- Fehlt der Ordner eines Büros, ist der Raum dunkel wie am Abend, auch im Hellen, und keine Lampe brennt. In der Mitte steht, welcher Ordner fehlt.
- Die leere Seite zeigt den leeren Raum, daneben in zwei Sätzen, was ein Büro ist, und den Knopf für den ersten Ordner.
- Beim allerersten Start stehen darüber die Schritte als Zeilen mit feinen Linien, ohne Kästen: links der Name, rechts, wie es steht. Da ist petrolfarben, „Fehlt noch.“ bernsteinfarben, denn es wartet auf den Nutzer; darunter, was zu tun ist. Gefüllt ist nur „Ordner wählen …“. Links unter dem Raum steht klein, was das Büro liest. Leisten, die erst mit einem Büro etwas sagen, fehlen; was nicht lesbar ist, steht weiter oben.
- In der Vorführung neben dem echten Büro steht über dem Raum eine ruhige Zeile: links, dass alles erfunden ist, rechts der Weg zurück.

## Last

- Vier Verläufe nebeneinander, die Spalten der Tabelle genau darunter. Die Antwort steht als Text über jedem Verlauf, bevor man den Zeiger bewegt: Zahl, Name, Programm.
- Eine Session hat überall die Farbe ihres Tischs, „WSL“ und „Übriges“ sind grau. Gestapelt wird nach Büro und Tisch, nie nach Größe: Wer kommt oder geht, bringt die anderen nicht durcheinander.
- Gestreift ist, wer im gezeigten Büro keinen Tisch hat: Personen aus anderen Büros und Sessions ohne Büro. Ihre Farbe kann einem Tisch gleichen, das Muster nicht.
- Zeigt man auf jemanden, im Verlauf oder in der Tabelle, treten die anderen zurück. Die Zeile und die vier Flächen leuchten zusammen.
- Zwischen den Flächen liegt ein Haar in der Farbe des Grundes. Die Skala reicht immer bis zu dem, was der Rechner hat, damit eine kleine Last klein aussieht.

## Tagesverlauf und „Während du weg warst“

- Eine Zeile je Person, von oben nach unten wie in der Leiste unten, davor die Tischfarbe. Das Band ist Petrol, wo sie arbeitete, Bernstein, wo sie auf den Nutzer wartete, grau im Hold. Wer frei ist, hat nur einen dünnen Strich, wer nicht da ist, nichts. War ihr Zustand nicht zu lesen, steht nur ein gestrichelter Rahmen da.
- Über dem Band stehen Zeichen mit eigener Form (Raute Commit, Trichter Zusammenfassung, Pausenzeichen Hold, Ring Meeting), alle in Schriftfarbe. Unter dem Band ist jede Nachricht ein Strich. Ein Meeting geht als gestrichelte Linie durch alle Zeilen, „jetzt“ als petrolfarbene.
- „Nicht aufgezeichnet“ ist eine leise Schraffur durch alle Zeilen, nie eine leere Fläche: Leer hieße, es sei nichts geschehen.
- Was man mit dem Zeiger trifft, ist 26 Punkte breit, auch wenn der Strich dünn ist.
- Festgehaltenes steht untereinander wie die Nachrichten der Karte: vorn leise die Zeit, davor das Dreieck, wo sich etwas aufklappen lässt. Liest der Nutzer eine Nachricht ganz, wird das Kästchen breiter und höher, bleibt aber in der Ansicht und rollt für sich.
- Treffer der Suche haben vorn die Zeit in Petrol, sie führt zum Tag. Der Text daneben klappt auf.
- Der Streifen liegt zwischen Leiste und Raum, nie auf dem Raum: Der rückt so lange nach unten. Drei ruhige Spalten ohne Kästen, Bernstein nur die Überschrift der Fragen. Lange Spalten rollen einzeln.

## Sicherung

- Liegt über dem Raum wie „Team einrichten“: links die Tage, in der Mitte auf der einen hellen Fläche, was sich ändert, rechts leise der Ordner und die Kopie. Neben einer offenen Karte rückt das Rechte unter die Tage.
- Der gewählte Tag ist petrolfarben gefüllt. „Heute“ und „gestern“ stehen als Wort, Älteres mit Wochentag und Datum.
- Je Karte zwei Zeilen: Nummer und Titel, darunter in Worten, was mit ihr geschieht („Aus „Fertig“ zurück nach „Prüfen“.“). Keine Zeichen, keine Farben für mehr und weniger.
- „Diesen Stand wiederherstellen“ ist der eine gefüllte Knopf, direkt unter der Liste, damit man sie vorher sieht. Darunter steht, dass der Stand von jetzt gesichert wird. Ändert sich nichts, fehlt der Knopf.
- Bernstein ist hier nur der Satz, warum gerade keine Sicherung gelingt: Da ist der Nutzer dran.

## Einstellungen

- Liegt über dem Raum wie „Sicherung“, geöffnet vom Zahnrad in der Leiste oben: ein leises Zeichen in Grau, ohne Wort, denn das kennt jeder. Bis der erste Stand da ist, ist es blass und gesperrt, ebenso „Diagnose“ und „Verbrauch“. Links Suche und Bereiche, der gewählte petrolfarben gefüllt; rechts auf der einen hellen Fläche die Zeilen.
- Je Zeile links Name und darunter leise der Satz, was sie bewirkt, rechts das Bedienteil. Feine Linien trennen, keine Kästen. Die Zeilen werden höchstens 1040 Punkte breit, sonst findet das Auge vom Namen nicht zum Schalter.
- „Geändert“ steht klein in Petrol neben dem Namen, „Zurücksetzen“ leise unter dem Bedienteil. Nie Bernstein: Darauf wartet niemand. Was falsch ist, steht in Rot unter dem Satz, und das Feld behält, was der Nutzer schrieb.
- Es gibt keinen Knopf zum Speichern. Unten steht leise, was gerade gespeichert wurde.
- „Über“ endet mit der Version, darunter, falls es sie gibt, die neue mit ihren Neuerungen und die vorige mit dem Weg zurück. Was dabei verloren ginge, steht unter einer Überschrift in Bernstein und erst darunter der Knopf, der es wirklich tut.

## Neue Version

- Eine ruhige Zeile zwischen Leiste und Raum, über „Während du weg warst“: links die Version in der Schrift der Überschriften, daneben die erste Neuerung, rechts „Was ist neu?“ und „Später“ leise und „Jetzt aktualisieren“ als der eine gefüllte Knopf. Kein Bernstein: Es wartet nicht auf den Nutzer.
- „Was ist neu?“ klappt darunter „Neu“ und „Behoben“ als kurze Listen auf, höchstens 180 Punkte hoch, dann rollen sie.
- Während es arbeitet, steht in derselben Zeile, was gerade geschieht, ohne Balken und ohne Prozent. Danach steht dort, wie es ausging, mit „Verstanden“. Rot ist nur die Überschrift, wenn es nicht ging.

## Zahlen

- Liegt über dem Raum wie „Sicherung“: links die Änderungen am Ablauf, darüber „Alle fertigen Karten“, rechts auf der einen hellen Fläche, was gewählt ist.
- Vorher und Nachher stehen als große Zahlen nebeneinander, darunter leise, aus wie vielen Fällen. Das Urteil steht als Wort daneben in einem Rahmen: „geholfen“ petrolfarben, „nicht geholfen“ bernsteinfarben, „nicht messbar“ leise. Kein Pfeil, keine Prozentzahl.
- Ein Fall, der nicht zählt, bleibt durchgestrichen stehen, mit dem Grund darunter.
- In der Tabelle der Karten heißt ein Strich „nicht messbar“. Sie rollt für sich zur Seite. Personen stehen dort nicht.

## Wiederkehrende Karten

- Liegen über dem Raum wie „Team einrichten“. Hin führt ein leiser Knopf neben der Überschrift der Aufgabenwand.
- Eine Spalte, durch feine Linien getrennt. Je Zeile der Titel, darunter leise der Zeitplan in Worten und für wen, dann, wann die nächste kommt oder warum keine kommt. Rechts leise „Ändern“, „Anhalten“ und „Entfernen“. Eine angehaltene hat einen blassen Titel.
- Oben steht in einem Satz, dass dafür nie eine Session startet. „Neue wiederkehrende Karte“ klappt das Formular darunter auf, „Ändern“ dasselbe in der Zeile. Bei „Jeden Tag“ ist das Feld für den Tag weg.

## Aufs Board holen

- Liegt über dem Raum wie „Sicherung“: links auf der einen hellen Fläche die Karten nach Spalten und darunter, was ins Wissen kommt, rechts leise, was in der Datei bleibt. Darunter, immer im Bild, „Aufs Board holen“, der eine gefüllte Knopf.
- Es öffnet sich je Büro einmal von selbst, aber nie über etwas, das der Nutzer gerade offen hat. Danach steht es als leiser Knopf neben der Überschrift der Aufgabenwand.
- Ist die Wand leer, sagt ein Satz über den Spalten, warum und wo die Aufgaben noch stehen. Die Spalten bleiben zu sehen, und eine Karte lässt sich gleich anlegen.
- Eine Karte ist eine Zeile: Nummer mit der alten in Klammern, Titel, leise Rolle und was sie braucht. Woran das Büro zweifelt, steht als Satz darunter. Zum Ändern geht die Zeile an ihrer Stelle auf.
- Vor einem Zweifel steht ein gestrichelter Strich, keine Warnfarbe: Es ist eine Vermutung, kein Fehler. Wer gerade noch arbeitet, steht auf einer ruhigen Fläche über dem Knopf.
- Danach steht links die Nachricht an die Leitung mit ihrem Knopf, rechts leise ihr Anhang. Ist im Projekt nichts mehr nachzuziehen, steht nur noch das da.

## Diagnose

- Liegt über dem Raum wie „Sicherung“: links, was nicht stimmt, dann die Fehler und die Quellen, rechts auf der einen hellen Fläche der Bericht, so wie er kopiert wird. „Bericht kopieren“ ist der eine gefüllte Knopf.
- Zuerst steht ein Absturz, dann ein Satz, ob Claude Code noch passt. Rot ist nur, was gerade nicht stimmt, nie Bernstein: Der Nutzer muss nichts tun.
- Ein Fehler ist ein Satz für Menschen. Art und Stellen klappen darunter auf, in Schreibmaschinenschrift.
- **Unbekannt** sieht aus wie „frei“, nicht wie ein Fehler: Die Person sitzt ruhig da, auf dem Schild steht leise, was unbekannt ist, Zahlen sind „–“.

## Bilder, Filme und Klänge am Board

- Eine Kachel ist eine Zeile unter dem Text: links das kleine Bild wie in der Mediathek, daneben Name und leise, was ein Klick tut. Offen wächst sie nach unten, und das Bild steht in der Mitte. In der schmalen Spalte der Fragen steht das Bild über dem Namen.
- Gibt es die Datei nicht mehr, ist der Rahmen gestrichelt, und statt des Bildes steht ihr Zeichen. „Seitdem geändert“ steht halbfett und ohne Farbe da: Es ist ein Hinweis, keine Warnung.
- Der Knopf zur Mediathek steht unter der Kachel, nie darin. In „Für dich“ und in der Karte einer Person ist sie nur ein kleines Bild mit Namen.

## Mediathek

- Liegt über dem Raum wie „Sicherung“: links die Gruppen, rechts die Kacheln direkt auf dem Hintergrund, ohne Karten darum. Gewählt ist, was petrolfarben gefüllt ist. Gruppen ohne Treffer werden leise, verschwinden aber nicht.
- Eine Kachel ist ein ruhiges graues Feld, das Bild darin ganz zu sehen und nie beschnitten, darunter Name und leise Größe oder Zahl der Dateien. Bis es da ist, und bei Klängen, Filmen und beschädigten Bildern, steht dort ein Zeichen in leiser Farbe. Ein bewegtes Bild zeigt sein erstes.
- Passt nichts zum Filter, steht unter dem Satz je Ausweg eine Zeile: was dann zu sehen wäre, daneben ein leiser Knopf. Keiner davon ist gefüllt, denn nichts ist verkehrt.
- Klänge für sich sind Zeilen statt Kacheln, denn zu sehen gibt es an ihnen nichts: vorn das Zeichen zum Abspielen, rechts die Varianten als kleine Knöpfe. Die gewählte Zeile ist grau hinterlegt, petrolfarben ist nur ihr Zeichen und die Variante, die dran ist.
- Der Abspieler steht unter der Liste und bleibt gleich hoch, ob er Wellenform oder Hinweis zeigt. Was schon gespielt ist, ist petrolfarben. Die Platte neben dem Namen dreht sich, solange etwas läuft, außer bei „Bewegung aus“.
- „Ordnen“ ist zugeklappt: Man braucht es selten. Darunter steht immer, dass sich am Projekt nichts ändert.
- Ein Eintrag für sich füllt die Fläche, so groß es geht, kleine Bilder höchstens sechsfach. Ab doppelter Größe sieht man die einzelnen Pixel scharf. Schachbrett, Hell und Dunkel sind in beiden Themen gleich, denn sie gehören zum Bild und nicht zum Büro.
- Ein Sprite hat unter dem Bild seine Bewegungen und die Abspielleiste, rechts über den Angaben, was sich einstellen lässt: Regler, Teamfarbe, Tag und Nacht, Teile. Was es bei diesem Sprite nicht gibt, fehlt, statt grau dazustehen.
- Bei einem Gebäude stehen Ruhe, Bau und Arbeit als Reiter in der Zeile des Namens. Der Fortschritt steht rechts bei den Reglern, ganz oben, denn er bestimmt alles andere. Die Szenen sind eine zweite Reihe Knöpfe unter den Bewegungen, höchstens zwei Zeilen hoch: Das Bild soll groß bleiben.
- Die fünf Teamfarben (Rot, Blau, Grün, Violett, Weiß) gehören zum Bild wie der Hintergrund, nicht zum Büro: Rot heißt dort nicht Fehler, und Bernstein ist keine davon. Die gewählte hat einen petrolfarbenen Ring.
- Das Zeichen für Bewegung ist ein kleines Dreieck in Petrol unten rechts in der Kachel, wie auf einem Abspielknopf, bei Sprites und bei bewegten Bildern.
- Rechts auf der einen hellen Fläche stehen die Angaben, leise das Wort, darunter der Wert. Was das Büro nicht weiß, fehlt, statt „unbekannt“ zu heißen. Darüber steht „Dein Urteil“ mit zwei gleich leisen Knöpfen: Gewählt ist, was petrolfarben gefüllt ist. Das Feld für den Wunsch klappt erst auf, wenn man es braucht; nur darin ist „Merken“ gefüllt.
- Ein Film liegt auf ruhigem Grau statt auf dem Schachbrett, denn durchsichtig ist er nie; ein bewegtes Bild behält seinen Hintergrund. Seine Abspielleiste sieht aus wie die eines Sprites, dazu „Schleife“ und „Ton“, petrolfarben, solange sie an sind.
- Beim Vergleichen sind beide Fassungen gleich groß und gleich wichtig, links das Ältere. Ein kleines helles Schild oben in der Ecke sagt, welche es ist: „Vorher“, „Jetzt“ oder „Im Branch“. Der Schieber ist eine petrolfarbene Linie mit hellem Rand, damit sie auf jedem Bild zu sehen ist, und einem runden Griff.
  Dass ein Branch etwas Neueres hat, steht leise unter dem Bild, nie in Bernstein.
- „Neu“ und „Geändert“ sind kleine Schilder in Petrol oben links in der Kachel, nie Bernstein: Bilder haben Zeit. Das Urteil steht leise in Petrol unter dem Namen, dort, wo sonst die Größe steht.
- Die Leiste zum Abschicken liegt als heller Streifen über allem und ist nur da, wenn ein Urteil noch bei niemandem ist. Links steht, wie viele, rechts der eine gefüllte Knopf. Beim Aufräumen fehlt sie, denn dort ist schon einer.
- Der Ring um eine Stelle ist rot mit weißem Rand, innen und außen, damit er auf jedem Bild zu sehen ist, und bleibt beim Zoomen gleich groß. Er gehört wie die Teamfarben zum Bild: Rot heißt dort nicht Fehler.
- „Aufräumen“ liegt an der Stelle der Übersicht: Funde nach Art untereinander, durch feine Linien getrennt, unten fest, wie viele gewählt sind, und als einziger gefüllter Knopf „Aufräumen lassen“. Nichts daran ist rot oder bernsteinfarben: Ein Fund ist ein Hinweis, kein Fehler.

## Farben

| | Hell | Dunkel |
| --- | --- | --- |
| Hintergrund | `#F4F6F6` | `#12191B` |
| Fläche | `#FFFFFF` | `#1B2427` |
| Text | `#16211F` | `#E6ECEB` |
| Text leise | `#5A6866` | `#9FB0AD` |
| Petrol (Haupt) | `#0F5C5E` | `#5FB3B0` |
| Bernstein (nur „wartet auf dich“) | `#A55D00` | `#F2B04B` |
| Rot (nur Fehler) | `#B3372B` | `#F08A7C` |

Bernstein bedeutet immer: Der Nutzer ist dran, im Tagesverlauf: Er war es. Es kommt sonst nirgends vor, auch nicht als Schmuck. Hell und dunkel folgen dem System, dazu ein Schalter.
Im Dunkeln ist im Büro Abend: Lampen an den besetzten Tischen brennen, leere Plätze sind dunkel. Lampenlicht ist cremeweiß, nie gelb, sonst sähe es nach Bernstein aus.

Die neun Tischfarben müssen auch bei Rot-Grün-Schwäche je zwei zu unterscheiden sein, ebenso von den beiden Grautönen im Verlauf. `tests/browser/colours.test.mjs` rechnet das nach, wer eine Farbe ändert,
lässt es laufen. Farbe steht trotzdem nie allein: Name und Zahl stehen immer dabei.

Wände, blass, damit Menschen und Tische vorn stehen: Salbei, Himmel, Heide, Ton, Sand, Schiefer.

## Schrift und Zahlen

Bricolage Grotesque für Überschriften, Onest für Text (beide SIL Open Font License, Dateien samt Lizenz ins Repo). Zahlen mit `tabular-nums`, rechtsbündig,
Einheit immer dabei. Prozent ohne Nachkommastelle, RAM in GB mit einer.
Tokens in „Tsd.“ ohne und „Mio.“ und „Mrd.“ mit einer. Was unbekannt ist, ist „–“ und nie 0.

Englisch in britischer Schreibweise: `12%`, `2.1 GB`, `335k`, `17.9m`, `1.0bn`, `27 Dec, 23:59`, Anführungszeichen “so”. Der Umschalter ist `DE` und `EN`, ohne Flaggen, in der Form der anderen Schalter. Beide
Sprachen passen bei 1280 Punkten Breite in jede Leiste; ist ein Text auf Englisch länger, wird er kürzer gesagt, nicht kleiner gesetzt. Das gilt auch für die Schilder an der Wand:
Dort heißen die Spalten „Questions“ und „In progress“ kurz „Asked“ und „Doing“, wie „Als Nächstes“ dort „Nächstes“ heißt.

Im Deutschen heißt es „die Session“, „die Sessions“, „pro Session“ und nie „Sitzung“: Im Büro klingt das nach Besprechung. In Kommentaren, Spec und ADRs steht noch das alte Wort, es meint dasselbe.

Englische Texte sind für Menschen geschrieben, nicht Wort für Wort übersetzt. Diese Wörter heißen überall gleich, außer an der Wand:

| Deutsch | Englisch | | Deutsch | Englisch |
| --- | --- | --- | --- | --- |
| Büro, Gebäude | office, building | | Als Nächstes, In Arbeit | Up next, In progress |
| Leitung, Prüfer | lead, examiner | | Prüfen, Fertig | Review, Done |
| Tisch | desk | | Tagesverlauf | timeline |
| Hold, Weiter | Hold, Resume | | Verbrauch, Last | usage, load |
| Übergabe | handover | | Sicherung | backup |
| Aufgefallen, Kasten | noticed, box | | Vorschlag, vorgemerkt | proposal, kept for the meeting |
| Schwarzes Brett, Wissen | notice board, knowledge | | Schlanke Sessions | lean sessions |
| Diagnose, Bericht | diagnosis, report | | Quelle | source |
| Meeting, Rückblick | meeting, review | | Zusammenfassung des Kontexts | context summary |
| Zahlen, Fall | numbers, case | | Änderung am Ablauf | change to the workflow |
| Rückfrage, Freigabe | question, approval | | PC noch nicht aus | Keep the PC on |
| Helfer, Gast | helper, guest | | Auftrag, Ergebnis (eines Helfers) | task, result |
| Mediathek, Klang | media library, sound | | Regal | shelf |
| Fassung (einer Datei), Vergleichen | version, compare | | Schieber | slider |
| Dein Urteil, früheres Urteil | your verdict, earlier verdict | | Stelle, Merken | spot, keep |
| Schleife, Wiederholen | loop, repeat | | Oberfläche (eines Spiels) | interface |
| Zusammenführen, Hauptordner | merge, main folder | | Kann weg | Can go |
| Aufholen (eines Branches) | catch up | | Sprache im Projekt | language in the project |
| Ausgabe des Boards | export | | Auftrag (des Nutzers) | request |
| Nachweis, abgeben | evidence, hand in | | Stand (abgegebener) | state handed in |

## Bewegung

- Gehen mit gleichmäßigem Schritt entlang von Wegen um Möbel herum, nie durch Tische. Von einem Platz zum weitesten in höchstens 4 Sekunden. Nur wer mit Mopp und Eimer weiterzieht, darf sich 6,5 Sekunden Zeit lassen.
- Füße rutschen nie: Ein Schritt ist so lang wie der Weg, den die Person dabei zurücklegt. Zwei im selben Gang gehen aneinander vorbei, nicht durcheinander hindurch.
- Tippen, Zurücklehnen, Kaffee holen: klein und ungleichmäßig, damit nicht alle im Takt wackeln.
- Jede Tätigkeit hat ihre eigene Haltung, erkennbar ohne Schild: Lesen mit der Mappe in der Hand, Testen im Stehen mit Gamepad, Denken zurückgelehnt.
- Ein Helfer tippt, schiebt eine Seite weiter, lehnt sich zurück, während etwas läuft, oder stützt das Kinn auf. Wer auf ihn wartet, stützt sich auf den Tisch und sieht zu ihm hin.
- Wer spricht, erzählt mit den Händen und sieht den anderen an. Der schaut von der Arbeit auf, nickt ab und zu und macht danach dort weiter, wo er war.
- Wer putzt, wischt vor sich hin und her und geht dabei eine Bahn entlang. Der nasse Streifen glänzt ein paar Sekunden und trocknet weg; er ist ein Schimmer in der Farbe des Lichts, keine Pfütze. Mopp und Eimer sind schlicht, der Eimer trägt die Farbe der Rolle.
  Sie steht nie vor einer Tafel, einer Marke oder einem Schild und nie im Weg von jemandem, der sitzt. Beim Wischen genügen 20 Haltungen in der Sekunde: Sie wischt den ganzen Tag und darf den Rechner nicht mehr kosten als jemand am Tisch.
- Im Meeting schauen alle zu dem, der dran ist. Wer nichts Neues hat, schüttelt kurz den Kopf und öffnet dabei die Hände.
- Kurze Zustände bleiben mindestens 0,3 Sekunden sichtbar, Haltungen gehen weich ineinander über. Alle blinzeln unregelmäßig.
- Was wichtig ist, bewegt sich am meisten: Hand heben, zum anderen Tisch gehen, zum Meeting aufstehen. Untätige sitzen still.
- 60 Bilder pro Sekunde auf dem PC des Nutzers. Das Ziel sind 8 ms je Bild, einzelne dürfen länger brauchen (Messung in ADR 0010). Ist das Fenster verdeckt, steht das Zeichnen. Danach sind alle gleich dort, wo sie hingehören, ohne Zeitraffer.
- Der Schalter „Bewegung“ steht auf An, auch wenn Windows weniger Bewegung wünscht. Aus heißt: Alle sind sofort am Ziel und halten still.

## Nicht

Inter, Roboto, lila Verläufe, Glas-Effekte, Karten in Karten, Neon, Text über dem Rand, Umbruch mitten im Wort.
