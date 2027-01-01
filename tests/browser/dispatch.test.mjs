import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { canEnlist, cardLine, checkLine, dispatchFacts, filesLine, filesUnknown, needsLine, nextCardFacts, orphanOf, standLine, unsureLine } from "../../src/officorama/buero/adapters/static/dispatch.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

const NOW = "2026-12-28T15:02:00+01:00";
const plain = (words) => words.replaceAll("\u00a0", " ");
const office = (more = {}) => ({ zustellen: { an: true, zugleich: 4, woche: 90, halt: null, pruefungen: [], verwaist: [], dateien: [], ...more } });
const next = { nummer: 18, titel: "Kran", pruefen: false, von_selbst: true, haelt_auf: null, belegt: [] };
const person = (more = {}) => ({ naechste_karte: null, zugestellt: null, ...more });

afterEach(() => speak("de"));

test("ohne Board gibt es nichts einzustellen", () => {
  assert.equal(dispatchFacts({ zustellen: null }), null);
});

test("was „Nach der Karte“ schon anbietet, steht nicht noch einmal da", () => {
  const facts = (frisch, more = { naechste_karte: next }) => nextCardFacts(person({ ...more, frisch }), office({ halt: "aus" }), NOW);
  assert.equal(facts({ schritt: "bereit", naechste: 18, fehlt: [] }), null);
  assert.equal(facts({ schritt: "gescheitert", naechste: 18, fehlt: [] }), null);
  assert.ok(facts({ schritt: "gescheitert", naechste: 18, fehlt: ["Etwas."] }).offered);
  assert.ok(facts({ schritt: "wartet", naechste: 18, fehlt: ["Etwas."] }).offered);
  assert.ok(facts({ schritt: "bereit", naechste: 19, fehlt: [] }).offered);
  const out = { zugestellt: { nummer: 18, seit: NOW } };
  assert.equal(facts({ schritt: "laeuft", naechste: 18 }, out), null);
  assert.match(plain(facts({ schritt: "weiter", naechste: 18 }, out).line), /Karte 18 ist zugestellt/);
});

test("der Schalter sagt, was gerade gilt und was dagegen spricht", () => {
  const line = (more, limits = { woche: { prozent: 42 } }) => plain(dispatchFacts(office(more), limits).line);
  assert.match(line({ an: false, halt: "aus" }), /^Aus: .*„Nächste Karte geben“/);
  assert.match(line(), /Eine neue Session startet dafür nie/);
  assert.doesNotMatch(line(), /Wochenlimit/);
  for (const unknown of [null, { woche: null }]) {
    assert.match(line({}, unknown), /Wochenlimit ist auf diesem PC nicht bekannt/);
    assert.doesNotMatch(line({ an: false, halt: "aus" }, unknown), /Wochenlimit/);
  }
  assert.match(line({ halt: "wochenlimit", woche: 85 }), /85 % des Wochenlimits/);
  assert.match(line({ halt: "voll", zugleich: 1 }), /schon 1 Person\./);
  assert.match(line({ halt: "voll" }), /schon 4 Personen/);
  assert.match(line({ halt: "feierabend" }), /Feierabend/);
  assert.equal(dispatchFacts(office({ halt: "feierabend" })).resting, true);
  assert.equal(dispatchFacts(office({ halt: "voll" })).resting, false);
});

test("der Knopf steht da, solange die Karte nicht von selbst kommt", () => {
  const facts = (more) => nextCardFacts(person({ naechste_karte: next }), office(more), NOW);
  assert.deepEqual(facts({ an: false, halt: "aus" }), { title: "18 „Kran“", line: "", offered: true });
  assert.equal(facts({ halt: "wochenlimit" }).offered, true);
  assert.deepEqual(facts(), { title: "18 „Kran“", line: "Kommt gleich von selbst.", offered: false });
  assert.equal(nextCardFacts(person(), office(), NOW), null);
});

test("kommt eine Karte nicht mehr von selbst, steht der Knopf da, obwohl das Zustellen läuft", () => {
  const facts = nextCardFacts(person({ naechste_karte: { ...next, von_selbst: false } }), office(), NOW);
  assert.deepEqual(facts, { title: "18 „Kran“", line: "", offered: true });
});

test("hält eine verwaiste Karte der Rolle auf, steht das am Knopf", () => {
  const stuck = person({ naechste_karte: { ...next, von_selbst: false, haelt_auf: 12 } });
  const line = (place) => nextCardFacts(stuck, place, NOW).line;
  assert.equal(line(office()), "Kommt nicht von selbst: Karte 12 hängt noch bei einer Session, die nicht mehr da ist.");
  assert.equal(nextCardFacts(stuck, office(), NOW).offered, true);
  // Ruht das Zustellen ohnehin, steht der Grund dafür beim Schalter.
  assert.equal(line(office({ halt: "woche" })), "");
  speak("en");
  assert.equal(line(office()), "Does not come by itself: card 12 is still with a session that is gone.");
});

test("eine verwaiste Karte sagt, bei wem sie hängt, sobald jemand sie übernehmen kann", () => {
  const card = { nummer: 12, spalte: "arbeit", braucht: [], wartet_auf: [], entschieden: null };
  const heir = { id: "p-2", name: "Spiel 2" };
  const place = (an) => here([], [], [{ nummer: 12, hatte: "Spiel", an }]);
  assert.deepEqual(orphanOf(card, place([heir])), { line: "Hängt noch bei Spiel, und die Session ist nicht mehr da", heirs: [heir] });
  assert.equal(cardLine(card, place([heir])), "Hängt noch bei Spiel, und die Session ist nicht mehr da");
  assert.equal(orphanOf(card, place([])), null);
  assert.equal(orphanOf({ ...card, nummer: 13 }, place([heir])), null);
  assert.equal(orphanOf(card, { personen: [], zustellen: null }), null);
  speak("en");
  assert.equal(cardLine(card, place([heir])), "Still with Spiel, and that session is gone");
});

test("ist sie zum Prüfen, steht es dabei", () => {
  const facts = nextCardFacts(person({ naechste_karte: { ...next, pruefen: true } }), office({ halt: "aus" }), NOW);
  assert.equal(facts.line, "Zum Prüfen.");
});

test("ist sie zugestellt, steht da, seit wann, und kein Knopf", () => {
  const facts = nextCardFacts(person({ zugestellt: { nummer: 18, seit: "2026-12-28T14:59:00+01:00" } }), office({ halt: "aus" }), NOW);
  assert.match(plain(facts.line), /^Karte 18 ist zugestellt, seit 3 min\.$/);
  assert.equal(facts.offered, false);
});

test("am Board steht, worauf eine Karte wartet, zu wem sie geht oder dass sie frei ist", () => {
  const card = (more = {}) => ({ nummer: 18, spalte: "als_naechstes", braucht: [], wartet_auf: [], ...more });
  const people = [{ name: "Grafik", zugestellt: null }, { name: "Spiel", zugestellt: { nummer: 18 } }];
  assert.equal(cardLine(card({ braucht: [12, 13], wartet_auf: [13] }), here([])), "Wartet auf 13");
  assert.equal(cardLine(card({ braucht: [12] }), here(people)), "Zugestellt an Spiel");
  assert.equal(cardLine(card({ braucht: [12] }), here([])), "Frei: 12 ist fertig");
  assert.equal(cardLine(card({ braucht: [12, 13] }), here([])), "Frei: 12 und 13 sind fertig");
  assert.equal(cardLine(card(), here([])), "");
  // Wer sie schon hat oder hatte, dem sagt es nichts mehr.
  assert.equal(cardLine(card({ braucht: [12], spalte: "in_arbeit" }), here([])), "");
  speak("en");
  assert.equal(cardLine(card({ braucht: [12] }), here([])), "Free: 12 is done");
});

test("gibt nur eine bestimmte Antwort frei, steht da, woran es hängt", () => {
  const line = (stand, antwort = null, antworten = ["Ja"]) =>
    cardLine({ nummer: 18, spalte: "als_naechstes", braucht: [12], wartet_auf: [12], nur_bei: [{ nummer: 12, antworten, stand, antwort }] }, here([]));
  assert.equal(line("offen"), "Wartet auf 12, frei nur bei „Ja“");
  assert.equal(line("offen", null, ["Ja", "Ja, morgen"]), "Wartet auf 12, frei nur bei „Ja / Ja, morgen“");
  assert.equal(line("andere_antwort", "Nein"), "Wartet auf 12: beantwortet mit „Nein“, frei nur bei „Ja“");
  assert.equal(line("andere_antwort", "Nein ".repeat(20)), `Wartet auf 12: beantwortet mit „${"Nein ".repeat(12).slice(0, 59).trimEnd()}…“, frei nur bei „Ja“`);
  assert.equal(line("eigene_worte", "Ja, aber"), "Wartet auf 12: beantwortet in eigenen Worten, frei nur bei „Ja“");
  // Verschwunden oder gar keine Frage mehr: Auch dann steht der Grund da.
  for (const stand of ["ausgeblendet", "keine_frage"]) assert.match(line(stand), /^Wartet auf 12: .+„Ja“/);
  speak("en");
  assert.equal(line("andere_antwort", "No", ["Yes"]), "Waiting for 12: answered “No”, cleared only by “Yes”");
});

test("mehrere Gründe stehen getrennt, und eine freie Frage gilt nicht als ungeklärt", () => {
  const gates = [{ nummer: 12, antworten: ["Ja"], stand: "andere_antwort", antwort: "Nein" }];
  assert.equal(needsLine([12, 13], here([]), gates), "12: beantwortet mit „Nein“, frei nur bei „Ja“; 13");
  const free = [{ nummer: 12, antworten: ["Ja"], stand: "frei", antwort: "Ja" }];
  assert.equal(unsureLine([12], here([]), free), "");
  assert.equal(cardLine({ nummer: 18, spalte: "als_naechstes", braucht: [12], wartet_auf: [], nur_bei: free }, here([])), "Frei: 12 ist fertig");
});

/** Ein Büro mit fertigen Karten, je Nummer ihr abgegebener Stand. */
const approved = (stands) => ({
  ...here([]),
  kanban: { karten: Object.entries(stands).map(([nummer, [stand, ...dateien]]) => ({ nummer: Number(nummer), spalte: "fertig", abgegeben: { commit: "9f3c1e07aa", branch: "kran", stand, dateien } })) },
});

test("wartet sie auf den Hauptbranch, steht der Grund da", () => {
  const line = (stands) => {
    const braucht = Object.keys(stands).map(Number);
    return cardLine({ nummer: 18, spalte: "als_naechstes", braucht, wartet_auf: braucht.filter((each) => ["offen", "konflikt"].includes(stands[each][0])) }, approved(stands));
  };
  assert.equal(line({ 8: ["offen"] }), "Wartet auf 8: geprüft, aber noch nicht im Hauptbranch");
  assert.equal(line({ 8: ["konflikt", "kai.gd", "kran.gd"] }), "Wartet auf 8: geprüft, aber nicht im Hauptbranch, Konflikt in kai.gd und kran.gd");
  assert.match(line({ 8: ["konflikt", "a.gd", "b.gd", "c.gd", "d.gd"] }), /Konflikt in a\.gd, b\.gd und c\.gd …$/);
  assert.equal(line({ 8: ["offen"], 9: ["konflikt", "kai.gd"] }), "Wartet auf 8: geprüft, aber noch nicht im Hauptbranch; 9: geprüft, aber nicht im Hauptbranch, Konflikt in kai.gd");
  assert.equal(line({ 8: ["im_hauptbranch"], 9: ["kommt_nicht"] }), "Frei: 8 und 9 sind fertig");
  // Es hält sie nicht auf, aber „Frei“ steht erst da, wenn es feststeht.
  assert.equal(line({ 8: ["unbekannt"], 9: ["im_hauptbranch"] }), "8: fertig. Ob im Hauptbranch, sagt Git gerade nicht.");
  assert.equal(unsureLine([8], approved({ 8: ["im_hauptbranch"] })), "");
  // Auf Ausgeblendetes wartet niemand, also steht auch kein Grund da.
  const unsure = approved({ 8: ["unbekannt"] });
  assert.notEqual(unsureLine([8], unsure), "");
  unsure.kanban.karten[0].ausgeblendet = true;
  assert.equal(unsureLine([8], unsure), "");
  speak("en");
  assert.equal(line({ 8: ["offen"] }), "Waiting for 8: approved, but not in the main branch yet");
});

test("oben an der Karte steht der abgegebene Stand, bis er im Hauptbranch ist", () => {
  const line = (spalte, more = {}) => standLine({ spalte, abgegeben: { commit: "9f3c1e07aa", branch: "kran", stand: "offen", dateien: [], ...more } });
  assert.equal(line("pruefen"), "Abgegebener Stand: Commit 9f3c1e0 auf Branch kran, noch nicht im Hauptbranch.");
  assert.equal(line("pruefen", { branch: null, stand: "im_hauptbranch" }), "Abgegebener Stand: Commit 9f3c1e0, schon im Hauptbranch.");
  assert.match(line("fertig", { stand: "konflikt", dateien: ["kai.gd"] }), /, noch nicht im Hauptbranch, Konflikt in kai\.gd\.$/);
  assert.equal(line("fertig", { stand: "im_hauptbranch" }), "");
  assert.equal(line("in_arbeit"), "");
  assert.equal(standLine({ spalte: "pruefen", abgegeben: null }), "");
  assert.match(line("pruefen", { commit: null, branch: null, stand: "unbekannt" }), /^Beim Abgeben antwortete Git nicht\./);
  speak("en");
  assert.equal(line("pruefen"), "Submitted state: commit 9f3c1e0 on branch kran, not in the main branch yet.");
});

const here = (personen, pruefungen = [], verwaist = [], dateien = []) => ({ personen, zustellen: { an: true, pruefungen, verwaist, dateien } });
const check = (more = {}) => ({ nummer: 18, stand: "wartet", wer: ["Industrie"], tester: false, tester_baute: false, beschaeftigt: false, ...more });

test("unter „Prüfen“ steht, wer eine Karte prüft oder auf wen sie wartet", () => {
  const card = { nummer: 18, spalte: "pruefen", braucht: [], braucht: [], entschieden: null };
  const line = (more) => cardLine(card, here([{ name: "Tester", zugestellt: { nummer: 18 } }], [check(more)]));
  assert.equal(line({ stand: "prueft", wer: ["Tester"], tester: true }), "Prüft: Tester");
  assert.equal(line({ wer: ["Tester"], tester: true, beschaeftigt: true }), "Wartet auf den Tester, er arbeitet noch");
  assert.equal(line({ wer: ["Tester"], tester: true }), "Wartet auf den Tester");
  assert.equal(line({ stand: "prueft", tester_baute: true }), "Der Tester hat selbst daran gebaut, es prüft: Industrie");
  assert.equal(line({ tester_baute: true, beschaeftigt: true }), "Der Tester hat selbst daran gebaut, sie wartet auf Industrie");
  assert.equal(line(), "Wartet auf Industrie");
  assert.equal(line({ beschaeftigt: true }), "Wartet auf Industrie, dort läuft noch etwas");
  assert.equal(line({ wer: ["Grafik", "Industrie"], beschaeftigt: true }), "Wartet auf Grafik oder Industrie, alle arbeiten noch");
  assert.equal(line({ wer: ["A", "B", "C", "D"] }), "Wartet auf jemanden, der nicht daran gebaut hat");
  assert.equal(line({ stand: "niemand", wer: [] }), "Niemand da, der sie prüfen kann");
  assert.match(line({ stand: "niemand", wer: [], tester_baute: true }), /^Der Tester hat selbst daran gebaut, sonst ist niemand da/);
  speak("en");
  assert.equal(line({ wer: ["Art", "Industry"] }), "Waiting for Art or Industry");
});

test("woanders als unter „Prüfen“ und ohne Board steht davon nichts", () => {
  assert.equal(checkLine({ nummer: 18, spalte: "fertig" }, here([], [check()])), "");
  assert.equal(checkLine({ nummer: 19, spalte: "pruefen" }, here([], [check()])), "");
  assert.equal(checkLine({ nummer: 18, spalte: "pruefen" }, { zustellen: null }), "");
});

test("was die Leitung zurückstellte, sagt es, mit dem Grund, und auch, worauf es wartet", () => {
  const card = { nummer: 7, spalte: "ideen", braucht: [], wartet_auf: [], entschieden: "zurueckgestellt", zurueckgestellt_weil: "" };
  assert.equal(cardLine(card, here([])), "Von der Leitung zurückgestellt");
  assert.equal(cardLine({ ...card, zurueckgestellt_weil: "Erst der Kran." }, here([])), "Von der Leitung zurückgestellt: Erst der Kran.");
  assert.equal(cardLine({ ...card, braucht: [5], wartet_auf: [5] }, here([])), "Von der Leitung zurückgestellt · Wartet auf 5");
  assert.equal(cardLine({ ...card, braucht: [5] }, here([])), "Von der Leitung zurückgestellt");
  assert.equal(cardLine({ ...card, entschieden: "spaeter" }, here([])), "");
});

const taken = (more = {}) => ({ karte: 12, branch: null, worktree: null, dateien: ["game/hafen/kran.gd"], weitere: 0, ...more });

test("wartet eine Karte nur, weil jemand dieselben Dateien ändert, steht da, wer und welche", () => {
  const card = { nummer: 18, spalte: "als_naechstes", braucht: [], wartet_auf: [], entschieden: null };
  const line = (...belegt) => cardLine(card, here([], [], [], [{ nummer: 18, belegt }]));
  assert.equal(line(taken()), "Wartet: Karte 12 ändert game/hafen/kran.gd");
  assert.equal(line(taken({ karte: null, branch: "prototyp" })), "Wartet: Branch prototyp ändert game/hafen/kran.gd");
  assert.equal(line(taken({ karte: null, worktree: "lose" })), "Wartet: im Worktree lose ändert jemand game/hafen/kran.gd");
  assert.equal(line(taken({ karte: null })), "Wartet: im Hauptordner ändert jemand game/hafen/kran.gd");
  assert.equal(line(taken(), taken({ karte: 14, dateien: ["a.gd", "b.gd"] })), "Wartet: Karte 12 ändert game/hafen/kran.gd; Karte 14 ändert a.gd und b.gd");
  assert.match(line(taken({ dateien: ["a", "b", "c", "d", "e", "f"] })), / …$/);
  assert.match(line(taken({ weitere: 3 })), /kran\.gd …$/);
  assert.equal(filesLine({ nummer: 19 }, here([], [], [], [{ nummer: 18, belegt: [taken()] }])), "");
  assert.equal(filesLine(card, { zustellen: null }), "");
  speak("en");
  assert.equal(line(taken()), "Waiting: card 12 is changing game/hafen/kran.gd");
});

test("am Knopf steht, wem sie mit der nächsten Karte in die Quere käme", () => {
  const stuck = person({ naechste_karte: { ...next, von_selbst: false, belegt: [taken()] } });
  assert.deepEqual(nextCardFacts(stuck, office(), NOW), { title: "18 „Kran“", line: "Achtung: Karte 12 ändert game/hafen/kran.gd.", offered: true });
});

test("ohne Angabe sind die Dateien unbekannt, bis die Karte fertig ist", () => {
  assert.equal(filesUnknown({ ohne_dateien: true, spalte: "ideen" }), true);
  assert.equal(filesUnknown({ ohne_dateien: true, spalte: "fertig" }), false);
  assert.equal(filesUnknown({ ohne_dateien: false, spalte: "ideen" }), false);
});

test("jemanden starten geht nur für eine freie Karte mit Rolle, in Büros mit Git", () => {
  const card = { nummer: 18, spalte: "als_naechstes", fuer: { name: "Spiel", person: null }, wartet_auf: [], ausgeblendet: false };
  const place = { git: {}, zustellen: { unterwegs: [17] } };
  assert.equal(canEnlist(card, place), true);
  for (const more of [{ spalte: "in_arbeit" }, { fuer: null }, { fuer: { name: "Prüfer", person: null } }, { fuer: { name: "examiner", person: null } }, { fuer: { name: "Kim", person: "p-1" } }, { wartet_auf: [5] }, { ausgeblendet: true }]) {
    assert.equal(canEnlist({ ...card, ...more }, place), false);
  }
  assert.equal(canEnlist(card, { ...place, zustellen: null }), true);
  assert.equal(canEnlist(card, { ...place, git: null }), false);
  assert.equal(canEnlist(card, { ...place, zustellen: { unterwegs: [17, 18] } }), false);
});
