import assert from "node:assert/strict";
import { test } from "node:test";

import {
  answeredOf, arrivalOf, arrow, beside, choicesOf, columnsOf, COLUMNS, Draft, emptyOf, gateChoices, gated, gatesOf, handoverOf, isFiltered, KnownBoards, needsReason, NO_FILTER, ownerOf, receiversOf, refusal, returnedOf, shifted, spotAt, STAGES, stepsFrom, titleOf, towards, unsortable,
  wallOf, wayOf,
} from "../../src/officorama/buero/adapters/static/kanban.mjs";

const actor = (id, name = id, rolle = null) => ({ id, name, rolle });
const card = (nummer, spalte = "als_naechstes", more = {}) => ({
  nummer, titel: `Karte ${nummer}`, spalte, prioritaet: "normal", fuer: null, hat: null, gebaut_von: [], braucht: [], wartet_auf: [], wieder_offen: 0, fertig_wenn: "", fassung: 1, ...more,
});
const asked = (nummer, more = {}) => ({
  nummer, frage: `Frage ${nummer}?`, hintergrund: "", antworten: ["Ja", "Nein"], empfehlung: "Ja", karte: null, von: actor("g", "Grafik", "Grafik"), antwort: null, fassung: 1, ...more,
});
const office = (id, karten = [], fragen = [], personen = []) => ({ id, name: `Büro ${id}`, personen, board: { fragen: fragen.length, aenderung: 1 }, kanban: { aenderung: 1, karten, fragen } });
const shown = (columns) => Object.fromEntries(columns.map(({ id, entries }) => [id, entries.map((entry) => entry.id)]).filter(([, ids]) => ids.length));

test("jede Karte steht in ihrer Spalte und in der Reihenfolge des Servers, die Fragen davor", () => {
  const columns = columnsOf([office("a", [card(3), card(1), card(2, "fertig")], [asked(4)])], NO_FILTER);
  assert.deepEqual(columns.map(({ id }) => id), COLUMNS);
  assert.deepEqual(shown(columns), { fragen: ["a:4"], als_naechstes: ["a:3", "a:1"], fertig: ["a:2"] });
  for (const id of COLUMNS) assert.match(titleOf(id) && emptyOf(id), /\S/);
  assert.deepEqual(shown(columnsOf([{ ...office("a"), kanban: null }], NO_FILTER)), {}, "bis die Karten da sind, ist es leer");
});

test("eine beantwortete Frage geht weg, außer der Nutzer schreibt noch daran", () => {
  const place = office("a", [], [asked(1, { antwort: "Ja" }), asked(2, { antwort: "Ja" }), asked(3)]);
  assert.deepEqual(shown(columnsOf([place], NO_FILTER, (id) => id === "a:2")), { fragen: ["a:2", "a:3"] });
});

test("an der Frage steht, wohin die Antwort geht und wo sie ist", () => {
  const way = (stand, zeit = null) => wayOf(asked(1, { antwort: "Ja", geht_an: "Grafik", zustellung: { stand, an: "Grafik", zeit } }), "2026-12-27T20:00:00+01:00");
  assert.equal(wayOf(asked(1, { geht_an: "Grafik" })), "Antwort geht an Grafik");
  assert.equal(way("zugestellt", "2026-12-27T19:43:10+01:00"), "Zugestellt an Grafik, 19:43");
  assert.match(way("zugestellt", "2026-12-26T19:43:10+01:00"), /26\.12\..*19:43/, "an einem anderen Tag mit Datum");
  assert.equal(way("wartet"), "Wartet auf Grafik");
  assert.equal(way("unterwegs"), "Unterwegs an Grafik");
  assert.equal(way("nicht_zustellbar"), "Kommt bei Grafik nicht an: Das Büro kann dort nicht schreiben. Am Board steht sie.");
  assert.equal(way("nur_am_board"), "Steht nur am Board");
  assert.equal(wayOf(asked(1, { antwort: "Ja", zustellung: null })), "", "von früher weiß es niemand");
});

test("eben Beantwortetes bleibt zu sehen, und was noch niemand hat, auch länger", () => {
  const now = "2026-12-27T20:00:00+01:00";
  const done = (nummer, stand, zeit) => asked(nummer, { antwort: "Ja", beantwortet: `2026-12-27T${zeit}:00+01:00`, zustellung: stand && { stand, an: "Grafik", zeit: null } });
  const place = office("a", [], [
    asked(1), done(2, "zugestellt", "19:40"), done(3, "zugestellt", "18:59"), done(4, "wartet", "08:00"), done(5, "nicht_zustellbar", "09:00"), done(6, null, "19:59"), done(7, "zugestellt", "19:50"),
  ]);
  const shownNow = (filter = NO_FILTER, offices = [place]) => answeredOf(offices, filter, now).map(({ question }) => question.nummer);
  assert.deepEqual(shownNow(), [7, 2, 5, 4]);
  assert.deepEqual(shownNow({ ...NO_FILTER, words: "4" }), [4]);
  assert.deepEqual(shownNow({ ...NO_FILTER, words: "ja" }), [7, 2, 5, 4], "auch nach der Antwort");
  assert.deepEqual(shownNow(NO_FILTER, [{ ...place, kanban: null }]), []);
  const many = office("a", [], Array.from({ length: 9 }, (_, at) => done(at + 1, "zugestellt", `19:5${at}`)));
  assert.deepEqual(shownNow(NO_FILTER, [many]), [9, 8, 7, 6, 5], "nie mehr als fünf");
});

test("der Filter findet Person, Rolle und Text, und alle drei zusammen", () => {
  const cards = [
    card(1, "in_arbeit", { hat: actor("s", "Kräne", "Spiel"), titel: "Kran über dem Wasser" }),
    card(2, "als_naechstes", { fuer: { name: "spiel", person: null }, titel: "Nebel" }),
    card(3, "fertig", { gebaut_von: [actor("s", "Kräne", "Spiel")], titel: "Wasser" }),
    card(12, "ideen", { titel: "Möwen", fertig_wenn: "50 Vögel sitzen" }),
    card(5, "als_naechstes", { fuer: { name: "Mia", person: "m" } }),
  ];
  const by = (filter) => Object.values(shown(columnsOf([office("a", cards, [asked(9)])], { ...NO_FILTER, ...filter }))).flat().map((id) => Number(id.slice(2))).toSorted((a, b) => a - b);
  assert.deepEqual(by({ person: "s" }), [1, 3]);
  assert.deepEqual(by({ person: "g" }), [9], "wer gefragt hat");
  assert.deepEqual(by({ person: "m" }), [5]);
  assert.deepEqual(by({ role: "Spiel" }), [1, 2, 3], "groß oder klein geschrieben ist dieselbe Rolle");
  assert.deepEqual(by({ words: "wasser KRAN" }), [1], "jedes Wort muss vorkommen");
  assert.deepEqual(by({ words: "12" }), [12]);
  assert.deepEqual(by({ words: "möwen vögel" }), [12], "auch, was unter „Fertig, wenn …“ steht");
  assert.deepEqual(by({ role: "Spiel", words: "nebel" }), [2]);
  assert.deepEqual([isFiltered(NO_FILTER), isFiltered({ ...NO_FILTER, words: "  " }), isFiltered({ ...NO_FILTER, role: "x" })], [false, false, true]);
});

test("eine Zahl bringt genau diese Karte oder Frage nach oben, auch mit #, und danach alles andere", () => {
  const place = office("a", [card(10), card(3, "als_naechstes", { titel: "Probe 10" }), card(100), card(1)], [asked(110), asked(4, { hintergrund: "seit 10 Uhr" })]);
  const other = office("b", [card(2, "als_naechstes", { titel: "10 Kisten" }), card(10)]);
  const found = (words, offices = [place]) => shown(columnsOf(offices, { ...NO_FILTER, words }));
  assert.deepEqual(found("100"), { als_naechstes: ["a:100"] });
  for (const words of ["10", "#10", " #10 "]) assert.deepEqual(found(words), { fragen: ["a:110", "a:4"], als_naechstes: ["a:10", "a:3", "a:100"] });
  assert.deepEqual(found("4"), { fragen: ["a:4"] });
  assert.deepEqual(found("10", [other, place]).als_naechstes, ["b:10", "a:10", "b:2", "a:3", "a:100"], "in jedem Büro");
  assert.deepEqual(found("10 karte").als_naechstes, ["a:10", "a:100"], "mit einem zweiten Wort bleibt die Reihenfolge");
  assert.deepEqual(found("#kran"), {}, "nur vor einer Zahl hat # nichts zu sagen");
});

test("steht eine Nummer oben, die woanders liegt, lässt sich ihre Spalte nicht ordnen", () => {
  const place = office("a", [card(3, "als_naechstes", { titel: "Probe 10" }), card(100), card(10), card(11, "ideen", { titel: "Nach 10" })]);
  const column = (words, id = "als_naechstes") => columnsOf([place], { ...NO_FILTER, words }).find((each) => each.id === id);
  const found = column("10");
  assert.deepEqual([found.entries.map(({ id }) => id), found.reordered], [["a:10", "a:3", "a:100"], true]);
  assert.match(unsortable(card(3), found), /Solange du eine Nummer suchst/);
  assert.equal(unsortable(card(11, "ideen"), found), null, "aus einer anderen Spalte darf sie hinein");
  for (const [words, id] of [["", undefined], ["3", undefined], ["karte", undefined], ["10", "ideen"]]) {
    assert.equal(column(words, id).reordered, false, `„${words}“ lässt jede an ihrem Platz`);
    assert.equal(unsortable(card(3), column(words, id)), null);
  }
});

test("was der Server anderswo fand, steht mit seiner Stelle da, und die anderen Filter gelten weiter", () => {
  const cards = [card(1, "in_arbeit", { hat: actor("s", "Kräne", "Spiel") }), card(2), card(3, "fertig", { titel: "Bremse" })];
  const places = [{ feld: "beschreibung", text: "bremse()", wer: null, kommentar: null }];
  const hits = new Map([["a:1", places], ["a:3", []], ["b:2", places], ["a:9", places]]);
  const found = (more = {}) => columnsOf([office("a", cards)], { ...NO_FILTER, words: "bremse", ...more }, undefined, hits).flatMap(({ entries }) => entries.map(({ id, places: where }) => [id, where.length]));
  assert.deepEqual(found(), [["a:1", 1], ["a:3", 0]], "was die Seite nicht kennt, etwa Ausgeblendetes, bleibt weg");
  assert.deepEqual(found({ role: "Spiel" }), [["a:1", 1]]);
  assert.deepEqual(found({ person: "x" }), []);
});

test("Fragen findet es auch nach den Antworten zur Wahl", () => {
  const place = office("a", [], [asked(1, { antworten: ["Nur bei Ebbe", "Nie"] }), asked(2)]);
  const found = (words) => shown(columnsOf([place], { ...NO_FILTER, words }));
  assert.deepEqual([found("ebbe"), found("frage ebbe"), found("ebbe 2")], [{ fragen: ["a:1"] }, { fragen: ["a:1"] }, {}]);
});

test("zur Wahl steht, wer da ist oder am Board vorkommt, jeder einmal", () => {
  const place = office("a", [card(1, "in_arbeit", { hat: actor("s", "alter Name", "Spiel"), fuer: { name: "Ton", person: null } }), card(2, "pruefen", { gebaut_von: [actor("du", "du")] })], [asked(3)], [{ id: "s", name: "Kräne", rolle: "Spiel" }]);
  const { people, roles } = choicesOf([place, { ...office("b"), kanban: null }]);
  assert.deepEqual(people, [{ id: "du", name: "Du" }, { id: "g", name: "Grafik" }, { id: "s", name: "Kräne" }]);
  assert.deepEqual(roles, ["Grafik", "Spiel", "Ton"]);
});

test("für wen eine Karte sein kann: nie für den Prüfer, wie er auch heißt", () => {
  const known = [card(1, "fertig", { gebaut_von: [actor("w", "Weg", "Ton"), actor("p", "Kai", "Prüfer")] })];
  const place = { ...office("a", known, [], [{ id: "p", name: "Kai", rolle: "Prüfer" }, { id: "e", name: "Eve", rolle: "examiner" }, { id: "s", name: "Kräne", rolle: "Spiel" }]), rollen: ["Leitung", "Spiel", "Prüfer", "Examiner"].map((name) => ({ name })) };
  assert.deepEqual(receiversOf(place), { roles: ["Leitung", "Spiel", "Ton"], people: [{ id: "s", name: "Kräne" }] });
  const gone = card(2, "als_naechstes", { fuer: { name: "Weg", person: "w" } });
  assert.deepEqual(receiversOf(place, gone).people.map(({ id }) => id), ["s", "w"], "wer sie schon hat, bleibt zur Wahl, auch wenn er weg ist");
});

test("eine Karte hat die Farbe dessen, der sie hat oder gebaut hat, sonst die der Rolle, für die sie ist", () => {
  const [spiel, test] = [actor("s", "Kräne", "Spiel"), { name: "Tester", person: null }];
  assert.deepEqual(ownerOf(card(1, "in_arbeit", { hat: spiel, fuer: test })), { id: "s", name: "Kräne", role: "Spiel" });
  assert.deepEqual(ownerOf(card(1, "pruefen", { gebaut_von: [actor("x"), spiel], fuer: test })).id, "s", "der Letzte zählt");
  assert.deepEqual(ownerOf(card(1, "als_naechstes", { gebaut_von: [spiel], fuer: test })), { id: null, name: "Tester", role: "Tester" }, "wieder offen gehört sie dem, für den sie ist");
  assert.equal(ownerOf(card(1)), null);
});

test("jeder erlaubte Schritt geht, jeder andere sagt gleich, warum nicht", () => {
  const allowed = { ideen: ["als_naechstes"], als_naechstes: ["ideen", "in_arbeit"], in_arbeit: ["als_naechstes", "pruefen"], pruefen: ["als_naechstes", "fertig"], fertig: ["als_naechstes"] };
  for (const from of STAGES) {
    assert.deepEqual(stepsFrom(from), allowed[from]);
    for (const to of COLUMNS.filter((each) => each !== from)) {
      const why = refusal(card(7, from), to);
      if (allowed[from].includes(to)) assert.equal(why, null, `${from} → ${to}`);
      else assert.match(why, /^[A-ZÄÖÜ].+\.$/, `${from} → ${to}`);
    }
  }
  assert.match(refusal(card(7, "ideen"), "fertig"), /Karte 7 .*„Ideen“ aus: „Als Nächstes“\./);
  assert.equal(refusal(card(7), "als_naechstes"), null, "innerhalb der Spalte wird geordnet");
  assert.match(refusal(card(7, "fertig"), "fertig"), /Reihenfolge/);
});

test("was noch wartet, nimmt niemand, und das Board nennt, worauf", () => {
  const waiting = card(1819, "als_naechstes", { wartet_auf: [12, 13] });
  assert.equal(refusal(waiting, "in_arbeit", office("hafen")), "Karte 1819 wartet noch auf 12 und 13. Bis dahin nimmt sie niemand.");
  const approved = card(12, "fertig", { abgegeben: { commit: "abc", branch: "kran", stand: "offen", dateien: [] } });
  const other = refusal({ ...waiting, wartet_auf: [12] }, "in_arbeit", office("hafen", [approved]));
  assert.equal(other, "Karte 1819 wartet noch auf 12: geprüft, aber noch nicht im Hauptbranch. Bis dahin nimmt sie niemand.");
  assert.equal(refusal(waiting, "ideen"), null);
});

test("nur „wieder offen“ braucht einen Grund", () => {
  const needing = STAGES.flatMap((from) => stepsFrom(from).filter((to) => needsReason(from, to)).map((to) => `${from} ${to}`));
  assert.deepEqual(needing, ["pruefen als_naechstes", "fertig als_naechstes"]);
});

test("mit der Tastatur geht es nach links und rechts in die nächste mögliche Spalte", () => {
  assert.deepEqual(STAGES.map((from) => [towards(from, -1), towards(from, 1)]), [
    [null, "als_naechstes"], ["ideen", "in_arbeit"], ["als_naechstes", "pruefen"], ["als_naechstes", "fertig"], ["als_naechstes", null],
  ]);
});

test("losgelassen nennt die Karte ihre beiden Nachbarn aus demselben Büro", () => {
  const [a, b] = [office("a"), office("b")];
  const entries = [{ office: a, card: card(1) }, { office: b, card: card(1) }, { office: a, card: card(2) }, { office: b, card: card(9) }];
  assert.deepEqual(spotAt(entries, "a", 0), { nach: null, vor: 1 });
  assert.deepEqual(spotAt(entries, "a", 1), { nach: 1, vor: 2 });
  assert.deepEqual(spotAt(entries, "a", 2), { nach: 1, vor: 2 });
  assert.deepEqual(spotAt(entries, "a", 4), { nach: 2, vor: null });
  assert.deepEqual(spotAt([], "a", 0), { nach: null, vor: null });
});

test("hoch und runter rückt eine Karte um genau eine des eigenen Büros, am Rand gar nicht", () => {
  const [a, b] = [office("a"), office("b")];
  const entries = [[a, 1], [b, 1], [a, 2], [b, 2], [a, 3]].map(([place, number]) => ({ id: `${place.id}:${number}`, office: place, card: card(number) }));
  assert.deepEqual(shifted(entries, "a:2", -1), { nach: null, vor: 1 });
  assert.deepEqual(shifted(entries, "a:2", 1), { nach: 3, vor: null });
  assert.deepEqual(shifted(entries, "a:3", -1), { nach: 1, vor: 2 });
  assert.deepEqual([shifted(entries, "a:1", -1), shifted(entries, "a:3", 1), shifted(entries, "b:1", -1)], [null, null, null]);
});

test("die Pfeiltasten gehen von Karte zu Karte und über leere Spalten hinweg", () => {
  const columns = columnsOf([office("a", [card(1, "ideen"), card(2, "ideen"), card(3, "ideen"), card(4, "in_arbeit"), card(5, "in_arbeit")])], NO_FILTER);
  const go = (id, key) => beside(columns, id, arrow(key));
  assert.deepEqual([go("a:1", "ArrowDown"), go("a:2", "ArrowUp"), go("a:3", "ArrowDown")], ["a:2", "a:1", null]);
  assert.deepEqual([go("a:3", "ArrowRight"), go("a:5", "ArrowLeft"), go("a:4", "ArrowRight")], ["a:5", "a:2", null]);
  assert.equal(go("weg", "ArrowDown"), null);
  assert.equal(arrow("Enter"), null);
});

test("an der Wand im Raum hängt dasselbe wie am Board, ohne beantwortete Fragen", () => {
  assert.equal(wallOf({ board: null }), null);
  const wall = wallOf(office("a", [card(1, "in_arbeit", { hat: actor("s", "Kräne", "Spiel") }), card(2)], [asked(3), asked(4, { antwort: "Ja" })]));
  assert.deepEqual([...wall.keys()], COLUMNS);
  assert.deepEqual(wall.get("in_arbeit"), [{ key: "karte:1", column: "in_arbeit", who: "Spiel", person: "s" }]);
  assert.deepEqual(wall.get("als_naechstes"), [{ key: "karte:2", column: "als_naechstes", who: "", person: null }]);
  assert.deepEqual(wall.get("fragen").map(({ key }) => key), ["frage:3"]);
  assert.equal([...wallOf({ board: {}, kanban: null }).values()].flat().length, 0);
});

const whole = (more = {}) => ({ ...card(12), beschreibung: "alt", fertig_wenn: "", dateien: ["a.gd", "b.gd"], braucht: [3], nutzen: "", aufwand: null, erster_schritt: "", ...more });

test("abgeschickt wird nur, was der Nutzer geändert hat, mit der Fassung, auf der es beruht", () => {
  const draft = new Draft(whole());
  assert.equal(draft.changes(), null);
  draft.values.beschreibung = "neu";
  assert.deepEqual(draft.changes(), { fassung: 1, beschreibung: "neu" });
  draft.values.dateien = " a.gd \n\nc.gd\n";
  draft.values.braucht = "3, 14 und 14";
  assert.deepEqual(draft.changes(), { fassung: 1, beschreibung: "neu", dateien: ["a.gd", "c.gd"], braucht: [3, 14] });
});

test("Nutzen, Aufwand und erster Schritt einer Idee lassen sich ändern, und kein Aufwand ist auch eine Angabe", () => {
  const draft = new Draft(whole({ nutzen: "mehr Leben", aufwand: "klein" }));
  assert.deepEqual([draft.values.aufwand, new Draft(whole()).values.aufwand], ["klein", ""]);
  Object.assign(draft.values, { aufwand: "", erster_schritt: "Eine Möwe zeichnen" });
  assert.deepEqual(draft.changes(), { fassung: 1, aufwand: "", erster_schritt: "Eine Möwe zeichnen" });
  assert.equal(new Draft(whole()).changes(), null);
});

test("mehrere Nummern stehen in einer Zeile, und keine geht verloren", () => {
  const draft = new Draft(whole({ braucht: [1, 2] }));
  assert.equal(draft.values.braucht, "1, 2", "ein einzeiliges Feld machte aus einem Umbruch die Nummer 12");
  assert.equal(draft.values.dateien, "a.gd\nb.gd");
  draft.values.braucht += ", 5";
  assert.deepEqual(draft.changes(), { fassung: 1, braucht: [1, 2, 5] });
  assert.deepEqual(draft.rebase(whole({ fassung: 2, braucht: [1, 7] })), [{ name: "braucht", text: "1, 7" }]);
});

test("je Frage lässt sich sagen, welche Antworten freigeben", () => {
  const only = (nummer, ...antworten) => ({ nummer, antworten });
  const draft = new Draft(whole({ braucht: [11, 12], nur_bei: [{ ...only(11, "Ja", "Ja: morgen"), stand: "offen", antwort: null }] }));
  assert.equal(draft.values.nur_bei, "11: Ja\n11: Ja: morgen");
  assert.equal(draft.changes(), null);
  draft.values.nur_bei = gated(draft.values.nur_bei, 11, "Ja", false);
  draft.values.nur_bei = gated(draft.values.nur_bei, 12, "Nein", true);
  assert.deepEqual(draft.changes(), { fassung: 1, nur_bei: [only(11, "Ja: morgen"), only(12, "Nein")] });
  // Zweimal angekreuzt ist einmal.
  assert.equal(gated("12: Nein", 12, "Nein", true), "12: Nein");
  assert.deepEqual(gatesOf(""), []);
  assert.deepEqual(draft.rebase(whole({ fassung: 2, braucht: [11, 12], nur_bei: [only(12, "Ja")] })), [{ name: "nur_bei", text: "12: Ja" }]);
});

test("zur Wahl stehen nur Fragen, die sie braucht und die Antworten haben", () => {
  const office = { kanban: { fragen: [{ nummer: 11, frage: "Sturm?", antworten: ["Ja", "Nein"] }, { nummer: 12, frage: "Farbe?", antworten: [] }, { nummer: 13, frage: "Nacht?", antworten: ["Ja"] }] } };
  assert.deepEqual(gateChoices({ braucht: "11, 12, 40" }, office), [{ nummer: 11, frage: "Sturm?", antworten: ["Ja", "Nein"] }]);
  assert.deepEqual(gateChoices({ braucht: "11" }, {}), []);
});

test("was der Nutzer weiterschreibt, während gespeichert wird, bleibt als Entwurf", () => {
  const draft = new Draft(whole());
  draft.values.beschreibung = " neu ";
  const sent = { ...draft.values };
  assert.equal(draft.saved(whole({ fassung: 2, beschreibung: "neu" }), sent), false);
  assert.equal(draft.values.beschreibung, "neu");
  draft.values.beschreibung = "neuer";
  const again = { ...draft.values };
  draft.values.beschreibung = "neuer und länger";
  assert.equal(draft.saved(whole({ fassung: 3, beschreibung: "neuer" }), again), true);
  assert.deepEqual(draft.changes(), { fassung: 3, beschreibung: "neuer und länger" });
});

test("ändert inzwischen jemand etwas anderes, gilt beides", () => {
  const draft = new Draft(whole());
  draft.values.beschreibung = "meins";
  assert.deepEqual(draft.rebase(whole({ fassung: 2, titel: "Neuer Titel" })), []);
  assert.equal(draft.values.titel, "Neuer Titel");
  assert.deepEqual(draft.changes(), { fassung: 2, beschreibung: "meins" });
});

test("ändern beide dieselbe Stelle, bleibt der eigene Text stehen, und der andere wird gezeigt", () => {
  const draft = new Draft(whole());
  draft.values.beschreibung = "meins";
  assert.deepEqual(draft.rebase(whole({ fassung: 2, beschreibung: "ihres" })), [{ name: "beschreibung", text: "ihres" }]);
  assert.deepEqual(draft.changes(), { fassung: 2, beschreibung: "meins" });
  assert.deepEqual(draft.rebase(whole({ fassung: 3, beschreibung: "meins" })), [], "schrieb jemand dasselbe, gibt es nichts zu klären");
  assert.equal(draft.changes(), null);
});

const settle = () => new Promise((resolve) => setImmediate(resolve));
const stand = (aenderung) => ({ bueros: [{ id: "a", board: { aenderung } }, { id: "b", board: null }] });

test("geholt wird ein Board nur, wenn sich daran etwas geändert hat", async () => {
  const asks = [];
  let change = 1;
  let told = 0;
  const boards = new KnownBoards(async (id) => {
    asks.push(id);
    return { answer: { aenderung: change, karten: [], fragen: [] }, trouble: null };
  }, () => { told += 1; });
  const [first, without] = boards.enrich(stand(1)).bueros;
  assert.deepEqual([first.kanban, Object.hasOwn(without, "kanban")], [null, false]);
  boards.enrich(stand(1));
  await settle();
  assert.deepEqual([asks, told], [["a"], 1], "eine Frage zur Zeit genügt");
  assert.equal(boards.enrich(stand(1)).bueros[0].kanban.aenderung, 1);
  await settle();
  assert.equal(asks.length, 1);
  change = 2;
  boards.enrich(stand(2));
  await settle();
  assert.equal(boards.enrich(stand(2)).bueros[0].kanban.aenderung, 2);
});

test("ist die Antwort neuer als der Stand, wartet die Seite auf ihn, statt weiter zu fragen", async () => {
  let shows = 1;
  let change = 2;
  let asks = 0;
  const boards = new KnownBoards(async () => {
    asks += 1;
    return { answer: { aenderung: change, karten: [], fragen: [] }, trouble: null };
  }, () => { if (asks < 20) boards.enrich(stand(shows)); });
  const sees = async (now) => {
    shows = now;
    const [{ kanban }] = boards.enrich(stand(shows)).bueros;
    await settle();
    return [kanban?.aenderung ?? null, asks];
  };
  assert.deepEqual(await sees(1), [null, 1]);
  assert.deepEqual(await sees(1), [2, 1], "der Stand hinkt noch hinterher");
  assert.deepEqual(await sees(2), [2, 1], "jetzt sagt er dasselbe");
  change = 3;
  await boards.refresh("a");
  assert.deepEqual(await sees(2), [3, 2], "der Nutzer hat selbst etwas geändert");
  // Eine Sicherung kam zurück: Die Zahl ist kleiner, und trotzdem gilt sie.
  change = 1;
  await sees(1);
  assert.deepEqual(await sees(1), [1, 3]);
});

test("ändert sich noch etwas, während die Seite fragt, fragt sie gleich noch einmal", async () => {
  const waiting = [];
  const boards = new KnownBoards(() => new Promise((resolve) => waiting.push(resolve)), () => {});
  let there = false;
  const both = [boards.refresh("a"), boards.refresh("a").then(() => { there = true; })];
  waiting.shift()({ answer: { aenderung: 1, karten: [], fragen: [] }, trouble: null });
  await settle();
  assert.deepEqual([waiting.length, there], [1, false], "wer wartet, bekommt das Neue, nicht das von eben");
  waiting.shift()({ answer: { aenderung: 2, karten: [], fragen: [] }, trouble: null });
  await Promise.all(both);
  assert.equal(boards.enrich(stand(2)).bueros[0].kanban.aenderung, 2);
});

test("nennt der Stand etwas Neues, während die Seite fragt, wartet sie danach nicht auf den nächsten", async () => {
  const waiting = [];
  const boards = new KnownBoards(() => new Promise((resolve) => waiting.push(resolve)), () => { boards.enrich(stand(2)); });
  const answers = async (aenderung) => {
    waiting.shift()({ answer: { aenderung, karten: [], fragen: [] }, trouble: null });
    await settle();
    return waiting.length;
  };
  boards.enrich(stand(1));
  boards.enrich(stand(2));
  assert.equal(await answers(1), 1, "die Antwort ist von vorher");
  assert.equal(await answers(2), 0);
  assert.equal(boards.enrich(stand(2)).bueros[0].kanban.aenderung, 2);
});

test("antwortet der Server nicht, bleibt das letzte Board stehen, und der nächste Stand fragt wieder", async () => {
  let works = true;
  let asks = 0;
  const boards = new KnownBoards(async () => {
    asks += 1;
    return works ? { answer: { aenderung: 1, karten: [], fragen: [] }, trouble: null } : { answer: null, trouble: "Das Büro antwortet nicht." };
  }, () => {});
  await boards.refresh("a");
  works = false;
  for (const _ of [1, 2]) {
    assert.equal(boards.enrich(stand(2)).bueros[0].kanban.aenderung, 1);
    await settle();
  }
  assert.equal(asks, 3);
});

test("die neueste Übergabe gilt, ältere stehen nur noch im Verlauf", () => {
  const entry = (was, text) => ({ was, text });
  assert.equal(handoverOf({ verlauf: [entry("uebergabe", "alt"), entry("genommen", ""), entry("uebergabe", "neu"), entry("weitergegeben", "Kran")] }).text, "neu");
  assert.equal(handoverOf({ verlauf: [entry("angelegt", "")] }), undefined);
});

test("wer etwas zurückbekommt, liest den letzten Grund, wer prüft, was abgegeben wurde", () => {
  const verlauf = ["zum_pruefen", "wieder_offen", "genommen", "zurueckgegeben", "zum_pruefen", "genommen"].map((was, zeit) => ({ was, zeit }));
  const [back, reopened] = [{ was: "zurueckgegeben", zeit: 3 }, { was: "wieder_offen", zeit: 1 }];
  for (const spalte of ["pruefen", "fertig"]) assert.deepEqual(arrivalOf({ spalte, verlauf }), { was: "zum_pruefen", zeit: 4 });
  for (const spalte of ["ideen", "als_naechstes", "in_arbeit"]) assert.deepEqual(arrivalOf({ spalte, verlauf }), back);
  assert.deepEqual(arrivalOf({ spalte: "in_arbeit", verlauf: verlauf.slice(0, 3) }), reopened);
  assert.equal(arrivalOf({ spalte: "in_arbeit", verlauf: verlauf.slice(0, 1) }), undefined);
  // Dann steht der neuere Grund da, warum sie nicht zusammenkam.
  assert.equal(arrivalOf({ spalte: "als_naechstes", verlauf: [...verlauf, { was: "nicht_zusammengefuehrt", zeit: 9 }] }), undefined);
});

test("warum sie nicht zusammenkam, steht da, bis jemand neu darüber entscheidet", () => {
  const entry = (was, text = "") => ({ was, text });
  const back = [entry("gut"), entry("nicht_zusammengefuehrt", "Konflikt in kai.gd"), entry("genommen"), entry("zum_pruefen")];
  assert.equal(returnedOf({ verlauf: back }).text, "Konflikt in kai.gd");
  assert.equal(returnedOf({ verlauf: [...back, entry("gut"), entry("erneut_pruefen", "Mehr kam dazu")] }).text, "Mehr kam dazu");
  for (const over of ["gut", "wieder_offen", "zusammengefuehrt"]) assert.equal(returnedOf({ verlauf: [...back, entry(over)] }), undefined);
  assert.equal(returnedOf({ verlauf: [] }), undefined);
});
