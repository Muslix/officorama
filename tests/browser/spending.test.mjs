import assert from "node:assert/strict";
import { test } from "node:test";

import { ALL, baselines, beginnings, cards, codex, context, limits, papers, scope, SHEAVES, spending, sumToday, today } from "../../src/officorama/buero/adapters/static/spending.mjs";

const NOW = "2026-12-28T15:02:00+01:00"; // ein Montag
const plain = (value) => JSON.parse(JSON.stringify(value).replaceAll("\u00a0", " "));

const spent = (gewichtet, more = {}) => ({
  gewichtet, antworten: 10, eingabe: 400, cache_schreiben: 12_000, cache_lesen: 2_500_000, ausgabe: 999_499, neu_eingelesen: 0, ...more,
});
const share = (person, gewichtet, more = {}) => ({ person, name: person && `Name ${person}`, rolle: person && "Spiel", verbrauch: spent(gewichtet, more) });
const span = (seit, ...personen) => ({ seit, personen });
const office = (id, verbrauch) => ({ id, name: `Büro ${id}`, personen: [], verbrauch });
const known = (heute, more = {}) => ({ heute: span("2026-12-28T00:00:00+01:00", ...heute), seit_rueckblick: null, sieben_tage: span("2026-12-22T00:00:00+01:00", ...heute), unbekannte_modelle: [], ...more });
const stand = (bueros, more = {}) => ({ zeit: NOW, bueros, limits: null, ...more });
const cells = ({ offices }) => plain(offices.map(({ name, cells: row }) => [name, ...row.map(({ text }) => text)]));

test("je Büro und über alle steht, was heute, seit dem Rückblick und in 7 Tagen verbraucht wurde", () => {
  const x = office("x", known([share("a", 3_000_000), share("b", 1_000_000)], {
    seit_rueckblick: span("2026-12-27T18:30:00+01:00", share("a", 20_000_000)), sieben_tage: span("2026-12-22T00:00:00+01:00", share("a", 70_000_000)),
  }));
  const y = office("y", known([share("c", 500_000)]));
  const both = spending(stand([x, y]), { office: "x", span: "heute" });
  assert.deepEqual(cells(both), [
    ["Büro x", "4,0 Mio.", "20,0 Mio.", "70,0 Mio."], ["Büro y", "500 Tsd.", "–", "500 Tsd."], ["Alle Büros", "4,5 Mio.", "20,0 Mio.", "70,5 Mio."],
  ]);
  const chosen = both.offices.flatMap(({ id, cells: row }) => row.filter((cell) => cell.chosen).map((cell) => [id, cell.span]));
  assert.deepEqual(chosen, [["x", "heute"]]);
  assert.deepEqual(both.offices[1].cells.map((cell) => cell.known), [true, false, true]);
  assert.equal(cells(spending(stand([x]), { office: "x", span: "heute" })).length, 1, "bei einem Büro ist „Alle Büros“ dasselbe");
});

test("je Person stehen Anteil, Antworten und Rohwerte, die Größten oben, wer nicht mehr zuzuordnen ist, unten", () => {
  const heute = [share("a", 1_000_000, { neu_eingelesen: 250_000 }), share(null, 6_000_000), share("b", 3_000_000, { antworten: 1234 })];
  const { rows, title, empty } = plain(spending(stand([office("x", known(heute))]), { office: "x", span: "heute" }));
  assert.equal(title, "Büro x heute");
  assert.deepEqual(rows.map(({ id, name, role, part, weighted }) => [id, name, role, part, weighted]), [
    ["b", "Name b", "Spiel", "30 %", "3,0 Mio."], ["a", "Name a", "Spiel", "10 %", "1,0 Mio."], ["", "Frühere Sitzungen", null, "60 %", "6,0 Mio."],
  ]);
  assert.deepEqual([rows[0].answers, rows[0].raw, rows[0].reread], ["1.234", ["400", "12 Tsd.", "2,5 Mio.", "999 Tsd."], "0 %"]);
  assert.equal(rows[1].reread, "25 %");
  assert.equal(empty, "Noch keine Antworten.");
});

test("über alle Büros zählt, wer in zweien gearbeitet hat, einmal mit seiner Summe", () => {
  const state = stand([office("x", known([share("a", 1_000_000), share(null, 100_000)])), office("y", known([share("a", 2_000_000), share(null, 200_000)]))]);
  const { rows, title } = plain(spending(state, { office: ALL, span: "sieben_tage" }));
  assert.equal(title, "Alle Büros in den letzten 7 Tagen");
  assert.deepEqual(rows.map(({ id, weighted, answers }) => [id, weighted, answers]), [["a", "3,0 Mio.", "20"], ["", "300 Tsd.", "20"]]);
});

test("solange ein Büro nicht gelesen ist, bleibt es und die Summe unbekannt", () => {
  const state = stand([office("x", known([share("a", 1_000_000)])), office("y", null)]);
  assert.deepEqual(cells(spending(state, { office: "x", span: "heute" })).map((row) => row[1]), ["1,0 Mio.", "–", "–"]);
  const missing = spending(state, { office: "y", span: "heute" });
  assert.deepEqual([missing.rows, missing.empty], [[], "Noch nicht gelesen, oder es gab noch keinen Rückblick."]);
});

test("fehlen Tokens, ist die Summe unbekannt und nicht zu klein, auch über alle Büros", () => {
  const unknown = (seit) => ({ seit, personen: null });
  const x = office("x", known([], { heute: unknown("2026-12-28T00:00:00+01:00"), seit_rueckblick: unknown("2026-12-27T18:30:00+01:00") }));
  const y = office("y", known([share("a", 1_000_000)], { seit_rueckblick: span("2026-12-27T18:30:00+01:00", share("a", 2_000_000)) }));
  const seen = spending(stand([x, y]), { office: "x", span: "heute" });
  assert.deepEqual(cells(seen).map((row) => row.slice(1, 3)), [["–", "–"], ["1,0 Mio.", "2,0 Mio."], ["–", "–"]]);
  assert.match(seen.empty, /^Hier fehlen Tokens: /);
  assert.match(spending(stand([x, y]), { office: ALL, span: "heute" }).empty, /^Hier fehlen Tokens: /);
  assert.equal(spending(stand([x, y]), { office: "y", span: "heute" }).rows.length, 1);
});

test("womit neue Sitzungen begannen, steht je Büro da, die neueste zuerst", () => {
  const begun = (sitzung, beginn, tokens, name = null) => ({ sitzung, person: name && "p", name, beginn, tokens });
  const x = office("x", known([], { grundlast: [begun("1", "2026-12-28T13:00:00+01:00", 20_000, "Kran"), begun("2", "2026-12-27T09:00:00+01:00", 50_000)] }));
  const y = office("y", known([], { grundlast: Array.from({ length: 9 }, (_, index) => begun(`y${index}`, `2026-12-28T0${index}:00:00+01:00`, 10_000)) }));
  const state = stand([x, y, office("z", null)]);
  assert.deepEqual(plain(baselines(state, "x")), [
    { id: "1", person: "p", name: "Kran", begun: "13:00", text: "20 Tsd.", share: 0.4 }, { id: "2", person: null, name: "Frühere Sitzungen", begun: "27.12. 09:00", text: "50 Tsd.", share: 1 },
  ]);
  assert.deepEqual(baselines(state, ALL).map(({ id }) => id), ["1", "y8", "y7", "y6", "y5", "y4"]);
  assert.deepEqual([baselines(state, "z"), baselines(state, null)], [[], []]);
});

test("je Karte steht, was sie kostete: erst, woran noch jemand sitzt, dann die zuletzt abgegebenen", () => {
  const card = (nummer, gewichtet, abgegeben = null, name = "Kran") => ({ nummer, titel: `Karte ${nummer}`, person: name && "p", name, abgegeben, verbrauch: spent(gewichtet) });
  const x = office("x", known([], { karten: [card(3, 2_000_000), card(4, 1_000_000), card(1, 4_000_000, "2026-12-27T09:00:00+01:00", null)] }));
  const y = office("y", known([], { karten: Array.from({ length: 12 }, (_, index) => card(index, 0, `2026-12-28T${10 + Math.floor(index / 6)}:${10 + index}:00+01:00`)) }));
  const state = stand([x, y, office("z", null)]);
  assert.deepEqual(plain(cards(state, "x")), [
    { id: "x-3", title: "3 Karte 3", person: "p", name: "Kran", ended: "in Arbeit", text: "2,0 Mio.", share: 0.5, answers: "10" },
    { id: "x-4", title: "4 Karte 4", person: "p", name: "Kran", ended: "in Arbeit", text: "1,0 Mio.", share: 0.25, answers: "10" },
    { id: "x-1", title: "1 Karte 1", person: null, name: "Frühere Sitzungen", ended: "27.12. 09:00", text: "4,0 Mio.", share: 1, answers: "10" },
  ]);
  assert.deepEqual(cards(state, ALL).map(({ id }) => id), ["x-3", "x-4", "y-11", "y-10", "y-9", "y-8", "y-7", "y-6", "y-5", "y-4"]);
  const [unknown] = cards(stand([office("x", known([], { karten: [{ ...card(5, 1), verbrauch: null }] }))]), "x");
  assert.deepEqual([unknown.text, unknown.share, unknown.answers], ["–", 0, "–"]);
  assert.deepEqual([cards(state, "z"), cards(state, null)], [[], []]);
});

test("ohne Büro steht da, warum nichts zu sehen ist", () => {
  const { offices, title, rows, empty } = spending(stand([]), { office: null, span: "heute" });
  assert.deepEqual([offices, title, rows, empty], [[], "", [], "Sobald es ein Büro gibt, steht hier sein Verbrauch."]);
});

test("die Rede ist vom Büro, in dem man ist, vor dem Gebäude von allen, und nach einem Klick vom angeklickten", () => {
  const [x, y] = [office("x", null), office("y", null)];
  const inside = { office: x, outside: false };
  const outside = { office: x, outside: true };
  const both = stand([x, y]);
  assert.equal(scope(both, inside), "x");
  assert.equal(scope(both, outside), ALL);
  for (const seen of [inside, outside]) for (const clicked of ["y", ALL]) assert.equal(scope(both, seen, clicked), clicked);
  // Ist das angeklickte inzwischen geschlossen, gilt wieder, was zu sehen ist.
  assert.equal(scope(both, outside, "weg"), ALL);
  const one = stand([x]);
  for (const clicked of [null, "y", ALL]) assert.equal(scope(one, outside, clicked), "x", "bei einem Büro ist „Alle Büros“ dasselbe");
  assert.equal(scope(stand([]), { office: null, outside: false }), null);
});

test("seit welchem Rückblick gezählt wird, steht dabei", () => {
  const x = office("x", known([], { seit_rueckblick: span("2026-12-27T18:30:00+01:00", share("a", 1)) }));
  const title = (chosen) => spending(stand([x, office("y", known([]))]), { office: chosen, span: "seit_rueckblick" }).title;
  assert.equal(title("x"), "Büro x seit dem Rückblick (27.12. 18:30 Uhr)");
  assert.equal(title("y"), "Büro y seit dem letzten Rückblick");
  assert.equal(title(ALL), "Alle Büros seit dem letzten Rückblick jedes Büros");
});

test("ein Büro ohne Antwort hat 0 und keinen Anteil; Modelle ohne Preis werden genannt", () => {
  const x = office("x", known([share("a", 0)], { unbekannte_modelle: ["neu-2", "neu-1"] }));
  const { rows, models } = plain(spending(stand([x, office("y", known([], { unbekannte_modelle: ["neu-1"] }))]), { office: "x", span: "heute" }));
  assert.deepEqual([rows[0].part, rows[0].reread, rows[0].weighted], ["0 %", "0 %", "0"]);
  assert.equal(models, "Nicht in der Preisliste und deshalb wie Opus 5.6 gezählt: neu-1, neu-2.");
  assert.equal(spending(stand([office("x", known([]))]), { office: "x", span: "heute" }).models, "");
});

test("auf der Karte steht der Anteil am Team", () => {
  const team = { verbrauch_heute: spent(4_000_000) };
  assert.deepEqual(plain(today({ verbrauch_heute: spent(1_000_000, { neu_eingelesen: 100_000 }) }, team)), {
    weighted: "1,0 Mio.", answers: "10 Antworten", part: "25 %", share: 0.25, reread: "10 %",
  });
  assert.equal(today({ verbrauch_heute: spent(1) }, team).reread, "", "wer nichts neu eingelesen hat, braucht dafür keinen Satz");
  assert.equal(today({ verbrauch_heute: spent(1) }, { verbrauch_heute: null }).share, 0);
  assert.equal(today({ verbrauch_heute: null }, team), null);
});

test("in der Leiste steht die Summe des Teams, vor dem Gebäude die aller Büros, und keine, solange eines fehlt", () => {
  const state = (...amounts) => ({ bueros: amounts.map((amount, index) => ({ id: "xyz"[index], verbrauch_heute: amount && spent(amount) })) });
  const shown = (...given) => plain(Object.values(sumToday(...given)));
  assert.deepEqual(shown(state(4_000_000, 500_000), "x"), ["Team heute", "4,0 Mio."]);
  assert.deepEqual(shown(state(4_000_000, 500_000), ALL), ["Alle Büros heute", "4,5 Mio."]);
  assert.deepEqual(shown(state(4_000_000, null), "x"), ["Team heute", "4,0 Mio."]);
  for (const [bueros, which] of [[[4_000_000, null], ALL], [[4_000_000, null], "y"], [[], null]]) assert.equal(shown(state(...bueros), which)[1], "–");
});

test("das Limit sagt, ob es bei diesem Tempo reicht, und wann es neu beginnt", () => {
  const limit = (prozent, je_stunde, aufgebraucht_um, neu_um = "2026-12-31T09:00:00+01:00") => ({ prozent, je_stunde, aufgebraucht_um, neu_um });
  const outlook = (...facts) => plain(limits(stand([], { limits: { stand: NOW, woche: limit(...facts), fuenf_stunden: null } }))).windows[0].outlook;
  assert.equal(outlook(42, 0.5, null), "Reicht bei diesem Tempo.");
  assert.equal(outlook(42, null, null), "Für eine Vorhersage reichen die Messungen noch nicht.");
  assert.equal(outlook(100, 2, null), "Aufgebraucht.");
  assert.equal(outlook(42, 2, "2026-12-31T14:20:00+01:00"), "Bei diesem Tempo Donnerstag gegen 14 Uhr aufgebraucht.");
  assert.equal(outlook(42, 2, "2026-12-29T23:40:00+01:00"), "Bei diesem Tempo Mittwoch gegen 0 Uhr aufgebraucht.");
  assert.equal(outlook(99, 9, "2026-12-28T15:10:00+01:00"), "Bei diesem Tempo heute gegen 15 Uhr aufgebraucht.");

  const { windows, measured } = plain(limits(stand([], {
    limits: { stand: "2026-12-28T14:58:00+01:00", woche: limit(130, 1, null), fuenf_stunden: limit(23, 1, null, "2026-12-29T01:00:00+01:00") },
  })));
  assert.equal(measured, "Stand 14:58 Uhr. ");
  assert.deepEqual(windows.map(({ name, text, share: filled, resets }) => [name, text, filled, resets]), [
    ["Woche", "130 %", 1, "neu Donnerstag, 09:00 Uhr"], ["5 Stunden", "23 %", 0.23, "neu morgen, 01:00 Uhr"],
  ]);
});

test("ohne gültigen Stand ist das Limit unbekannt und nicht 0", () => {
  const nothing = { text: "–", share: 0, resets: "", outlook: "Unbekannt, bis wieder eine Sitzung antwortet." };
  for (const missing of [null, { stand: NOW, woche: null, fuenf_stunden: null }]) {
    const { windows } = limits(stand([], { limits: missing }));
    assert.deepEqual(windows, [{ id: "woche", name: "Woche", ...nothing }, { id: "fuenf_stunden", name: "5 Stunden", ...nothing }]);
  }
  assert.equal(limits(stand([])).measured, "");
});

test("schreibt niemand das Limit auf, steht da, warum es fehlt", () => {
  const source = (ok) => [{ name: "Limit", ok }];
  const none = limits(stand([], { quellen: source(true) }));
  assert.deepEqual(none.windows.map(({ text, outlook }) => [text, outlook]), Array(2).fill(["–", "Auf diesem PC nicht bekannt."]));
  assert.match(none.about, /Statuszeile.*API-Schlüssel gibt es keins/);
  // Fällt die Quelle nur aus, steht das oben in der Leiste.
  assert.match(limits(stand([], { quellen: source(false) })).about, /^Gilt für das ganze Konto/);
});

const jobs = (auftraege, gesamt) => ({ auftraege, eingabe: 0, cache_lesen: gesamt / 2, ausgabe: gesamt / 10, gesamt });

test("Codex steht für sich, je Büro und über alle, mit eigenem Limit", () => {
  const state = stand([{ id: "x", codex_heute: jobs(1, 2_000_000) }, { id: "y", codex_heute: null }, { id: "z", codex_heute: jobs(2, 4_000_000) }], {
    codex_limits: { stand: "2026-12-28T14:58:00+01:00", woche: { prozent: 23, neu_um: "2026-12-31T09:00:00+01:00", je_stunde: null, aufgebraucht_um: null }, fuenf_stunden: null },
  });
  const seen = (office) => plain(codex(state, office));
  assert.equal(seen("x").today, "Heute 1 Auftrag mit 2,0 Mio. Tokens, davon 1,0 Mio. aus dem Cache und 200 Tsd. Ausgabe.");
  assert.equal(seen("y").today, "Heute kein Auftrag.");
  assert.equal(seen(ALL).today, "Heute 3 Aufträge mit 6,0 Mio. Tokens, davon 3,0 Mio. aus dem Cache und 600 Tsd. Ausgabe.");
  assert.equal(seen("x").measured, "Stand 14:58 Uhr.");
  assert.deepEqual(seen("x").windows.map(({ name, text, outlook }) => [name, text, outlook]), [
    ["Woche", "23 %", ""], ["5 Stunden", "–", "Unbekannt bis zum nächsten Auftrag."],
  ]);
});

test("ohne Codex auf dem PC steht nichts davon da, ohne Stand nur die Aufträge", () => {
  assert.equal(codex(stand([{ id: "x", codex_heute: null }], { codex_limits: null }), "x"), null);
  const { windows, measured } = codex(stand([{ id: "x", codex_heute: jobs(1, 10) }], { codex_limits: null }), "x");
  assert.deepEqual([windows, measured], [[], ""]);
});

const filled = (tokens, voll_bei, cache_warm_bis = null) => ({ tokens, voll_bei, cache_warm_bis });

test("über 80 % Kontext ist eine gute Stelle für eine Übergabe", () => {
  const shown = (tokens) => plain(context({ kontext: filled(tokens, 350_000), zustand: "arbeitet" }, NOW));
  assert.deepEqual(shown(280_000), { text: "280 Tsd. von 350 Tsd. (80 %)", share: 0.8, hints: [] });
  assert.deepEqual(shown(290_000).hints, ["Gute Stelle für eine Übergabe und eine frische Sitzung."]);
  assert.equal(shown(400_000).share, 1);
});

test("solange niemand weiß, wann der Kontext voll ist, steht die Zahl ohne Balken da", () => {
  const unknown = plain(context({ kontext: filled(120_000, null), zustand: "arbeitet" }, NOW));
  assert.deepEqual(unknown, { text: "120 Tsd.", share: null, hints: ["Wann er voll ist, zeigt erst die erste Zusammenfassung."] });
  assert.deepEqual(context({ kontext: null, zustand: "neu" }, NOW), { text: "Unbekannt bis zur nächsten Antwort.", share: null, hints: [] });
});

test("wer frei oder angehalten ist, erfährt, bis wann Weiterlaufen billig ist", () => {
  const hints = (zustand, warm) => context({ kontext: filled(100_000, 350_000, warm), zustand }, NOW).hints;
  const [soon, over] = ["2026-12-28T15:20:00+01:00", "2026-12-28T14:20:00+01:00"];
  for (const rests of ["frei", "hold"]) {
    assert.deepEqual(hints(rests, soon), ["Weiterlaufen kostet nach 15:20 einmal den vollen Kontext."]);
    assert.deepEqual(hints(rests, over), ["Weiterlaufen kostet jetzt einmal den vollen Kontext."]);
    assert.deepEqual(hints(rests, null), []);
  }
  assert.deepEqual(hints("arbeitet", soon), [], "wer arbeitet, hält ihn selbst warm");
});

test("das Papier auf dem Tisch wächst mit dem Kontext und ist weg, wenn niemand da ist oder jemand es sortiert", () => {
  const high = (tokens, voll_bei = 350_000, more = {}) => papers({ kontext: filled(tokens, voll_bei), zustand: "arbeitet", taetigkeit: "schreibt", ...more });
  assert.deepEqual([1000, 175_000, 350_000, 900_000].map((tokens) => high(tokens)), [1, 3, SHEAVES, SHEAVES]);
  assert.equal(high(175_000, null), 3, "ohne bekannte Grenze gilt die übliche");
  assert.deepEqual([high(350_000, 350_000, { zustand: "weg" }), high(350_000, 350_000, { taetigkeit: "fasst_zusammen" }), papers({ kontext: null })], [0, 0, 0]);
});

test("bis zur ersten Arbeit steht je Person, was sie las, wer am meisten las, oben, und drei Dateien mit Namen", () => {
  const files = ["a.md", "b.md", "c.md", "d.md"].map((name, index) => ({ name, tokens: 9000 - index * 1000 }));
  const start = (person, gelesen, dateien, fertig = true) => ({ person, name: `Name ${person}`, rolle: "Spiel", grundlast: 22_400, gelesen, fertig, dateien });
  const x = office("x", known([], { anfang: [start("a", 6000, []), start("b", 700, files.slice(0, 1), false)] }));
  const y = office("y", known([], { anfang: [start("c", 31_800, files)] }));
  const state = stand([x, y, office("z", null)]);
  const rows = (office) => plain(beginnings(state, office)).map(({ id, base, read, files: named }) => [id, base, read, named]);
  assert.deepEqual(rows("x"), [["a", "22 Tsd.", "6 Tsd.", "–"], ["b", "22 Tsd.", "bisher 700", "a.md (9 Tsd.)"]]);
  assert.deepEqual(rows(ALL).map(([id]) => id), ["c", "a", "b"]);
  assert.equal(rows("y")[0][3], "a.md (9 Tsd.), b.md (8 Tsd.) und c.md (7 Tsd.)");
  assert.deepEqual(rows("z"), []);
});
