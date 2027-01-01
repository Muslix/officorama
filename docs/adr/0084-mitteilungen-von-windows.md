# ADR 0084: Mitteilungen von Windows kommen über den Browser

- Status: angenommen
- Datum: 2026-12-31

## Kontext

Liegt das Büro hinter anderen Fenstern, sieht der Nutzer nicht, dass jemand auf ihn wartet. Bisher gab es dafür nur den Ton und die Zahl im Fenstertitel.

## Entscheidung

- **Die Seite meldet, nicht der Server.** Edge und Brave reichen Mitteilungen einer Seite an Windows weiter. Der Server bräuchte dafür eine eigene Anmeldung bei Windows und wüsste nicht, ob der Nutzer das Fenster vor sich hat.
- **Es bleibt auf diesem Rechner** ([ADR 0002](0002-nur-dieser-rechner.md)): Die Seite erzeugt sie selbst, ohne Push-Dienst.
- **Ab Werk aus.** Ohne die Erlaubnis des Browsers kommt nichts, und danach darf die Seite erst bei einem Klick fragen. Stünde der Schalter von Anfang an auf „an“, stimmte er nicht.
- **Das Fenster hält eine Sperre des Browsers,** solange es melden soll. [Edge legt Seiten im Hintergrund schlafen](https://techcommunity.microsoft.com/t5/articles/sleeping-tabs-faq/td-p/1705434), aber keine, die eine Sperre (`navigator.locks`) hält. Schliefe sie, erführe sie nichts Neues.
- **Eines der Fenster meldet,** auf demselben Weg wie beim Ton ([ADR 0046](0046-einstellungen-an-einem-ort.md)), aber mit einer Sperre je Eintrag. Mit einer für alle ging verloren, was innerhalb von 1,5 Sekunden nach dem ersten kam. Beim Ton ist das gleich: Zwei kurz nacheinander klingen wie einer.
- **Jeder Eintrag hat seine eigene Mitteilung.** Ersetzte die nächste die vorige, sähe der Nutzer nur die letzte.

## Folgen

- Ist das Fenster zu, kommt nichts, auch wenn das Programm läuft.
- „Nicht stören“ und die Einstellungen von Windows für den Browser gelten auch hier. Die Seite erfährt nicht, ob Windows die Mitteilung wirklich zeigte, darum steht der Hinweis darauf immer an der Einstellung, solange sie an ist.
- Die Erlaubnis gilt je Browser und Adresse. Wechselt der Nutzer von Edge zu Brave, fragt der neue wieder.
