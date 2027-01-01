import assert from "node:assert/strict";
import { test } from "node:test";

import { moveIn, moveLetter, previewMove } from "../../src/officorama/buero/adapters/static/actions.mjs";
import { calledOf } from "../../src/officorama/buero/adapters/static/kanban.mjs";
import {
  blankness, busy, counted, doubtful, enclosed, groups, IDEA, invitation, isBlank, isSame, known, learned, NO_WISHES, Offers, pressOf, stageOf, STAYS, targets, under, whole, withCard, withPassage,
} from "../../src/officorama/buero/adapters/static/moving.mjs";
import { Drafts } from "../../src/officorama/buero/adapters/static/steering.mjs";

const passage = (id, unter = ["Aufgaben"]) => ({ id, text: `Absatz ${id}`, unter, sicher: true });
const card = (kennung, values = {}) => ({
  kennung, nummer: 23, bisher: null, neu: true, titel: "Laterne", beschreibung: "", fertig_wenn: "", spalte: "als_naechstes", fuer: null, hat: null, braucht: "", zweifel: [], absaetze: [], ...values,
});
const question = (kennung, values = {}) => ({
  kennung, nummer: 24, bisher: "F3", neu: true, titel: "Mit Musik?", beschreibung: "", antworten: ["Ja", "Nein"], empfehlung: "Ja", zweifel: [], absaetze: [], ...values,
});
const preview = (karten = [], fragen = [], bleibt = [], wissen = []) => ({ pruefsumme: "3f", aenderung: 0, karten, fragen, wissen, bleibt, gezaehlt: null, faellt_weg: [] });
const doubt = [{ an: "rolle", text: "Diese Rolle gibt es nicht." }];

test("eine Karte heißt mit ihrer alten Nummer in Klammern", () => {
  assert.equal(calledOf({ nummer: 23, bisher: "5a" }), "23 (5a)");
  assert.equal(calledOf({ nummer: 23, bisher: null }), "23");
});

test("die Vorschau zeigt Fragen und Spalten, wie sie am Board liegen werden, leere fehlen", () => {
  const running = card("k1", { spalte: "in_arbeit", bisher: "5a", hat: "Grafik (Hafen)", fuer: "Grafik", braucht: "7" });
  const all = groups(preview([card("k0", { spalte: "ideen" }), running], [question("f0"), question("f1", { antworten: [] })]));
  assert.deepEqual(all.map(({ id, rows }) => [id, rows.map((each) => each.id)]), [["fragen", ["f0", "f1"]], ["ideen", ["k0"]], ["in_arbeit", ["k1"]]]);
  const [asked, , [work]] = all.map(({ rows }) => rows);
  assert.deepEqual(asked.map(({ facts }) => facts), ["Zur Wahl: Ja / Nein", ""]);
  assert.deepEqual([work.number, work.facts], ["23 (5a)", "Grafik (Hafen) · braucht 7"]);
  assert.deepEqual(work.card, { column: "in_arbeit", role: "Grafik", needs: "7", doneWhen: "" });
});

test("auf Wunsch steht nur da, woran das Büro zweifelt", () => {
  const all = preview([card("k0"), card("k1", { zweifel: doubt })], [question("f0", { zweifel: doubt })]);
  assert.equal(doubtful(all), 2);
  assert.deepEqual(groups(all, true).flatMap(({ rows }) => rows.map(({ id, doubts }) => [id, doubts])), [["f0", ["Diese Rolle gibt es nicht."]], ["k1", ["Diese Rolle gibt es nicht."]]]);
  assert.deepEqual(groups(preview([card("k0")]), true), []);
});

test("Wünsche ändern nichts am Vorschlag und fallen weg, wenn es die Karte nicht mehr gibt", () => {
  const wishes = withPassage(withPassage(withCard(withCard(NO_WISHES, "k0", { spalte: "ideen" }), "k0", { fuer: "Ton" }), "a", "k1"), "b", STAYS);
  assert.deepEqual(NO_WISHES, { karten: {}, absaetze: {} });
  assert.deepEqual(wishes, { karten: { k0: { spalte: "ideen", fuer: "Ton" } }, absaetze: { a: "k1", b: "datei" } });
  assert.deepEqual(known(wishes, preview([card("k0", { absaetze: [passage("a")] }), card("k1")], [], [passage("b")])), wishes);
  assert.deepEqual(known(wishes, preview([card("k2", { absaetze: [passage("a")] })], [question("f0")], [passage("b")])), { karten: {}, absaetze: { b: "datei" } });
  assert.deepEqual([isSame(known(wishes, preview([])), wishes), isSame(known(NO_WISHES, preview([])), NO_WISHES)], [false, true]);
});

test("wohin ein Absatz kann, steht mit Nummer und kurzem Titel da", () => {
  const all = targets(preview([card("k0", { titel: "Laterne ".repeat(12) })], [question("f0")]));
  assert.deepEqual(all.map(({ id }) => id), [STAYS, IDEA, "f0", "k0"]);
  assert.match(all[2].words, /24 \(F3\) Mit Musik\?/);
  assert.match(all[3].words, /…/);
  assert.equal(under(passage("a", ["Aufgaben", "Fragen", "Entscheidungen"])), "Fragen › Entscheidungen");
  assert.equal(under(passage("a", ["Notizen"])), "Notizen");
});

test("was aufs Board kommt, steht in einem Satz, und was es nicht gibt, fehlt darin", () => {
  const insight = { art: "technik", titel: "Netze zusammenlegen" };
  assert.equal(counted(preview([card("k0"), card("k1")], [question("f0")], [], [insight])), "Aufs Board kommen: 2 Karten, 1 Frage an dich und 1 Eintrag fürs Wissen.");
  assert.equal(counted(preview([], [], [], [insight, insight])), "Aufs Board kommen: 2 Einträge fürs Wissen.");
  assert.equal(counted(preview()), "In den Dateien steht keine Aufgabe und keine Frage.");
  assert.deepEqual(learned(preview([], [], [], [insight])), [{ id: "0", kind: "Technik", title: "Netze zusammenlegen" }]);
});

test("arbeitet noch jemand, sagt das Büro, wer", () => {
  const person = (name, zustand) => ({ name, zustand });
  assert.equal(busy({ personen: [person("Kran", "frei"), person("Möwe", "wartet")] }), "");
  assert.match(busy({ personen: [person("Kran", "arbeitet"), person("Möwe", "frei")] }), /„Kran“/);
  assert.match(busy({ personen: [person("Kran", "arbeitet"), person("Möwe", "arbeitet")] }), /„Kran“ und „Möwe“/);
});

test("ist unbekannt, ob jemand arbeitet, gilt das nicht als Ruhe", () => {
  const person = (name, zustand) => ({ name, zustand });
  assert.equal(busy({ personen: [person("Kran", "frei"), person("Möwe", "unbekannt")] }), "Ob „Möwe“ gerade arbeitet, ist unbekannt. Sieh vorher im Fenster nach.");
  assert.match(busy({ personen: [person("Kran", "unbekannt"), person("Möwe", "unbekannt")] }), /^Ob „Kran“ und „Möwe“ gerade arbeiten, /);
  assert.match(busy({ personen: [person("Kran", "arbeitet"), person("Möwe", "unbekannt")] }), /^„Kran“ arbeitet gerade .* Ob „Möwe“ /);
});

const LANES = { fragen: 0, ideen: 0, als_naechstes: 0, in_arbeit: 0, pruefen: 0, fertig: 0 };
const place = (values = {}, id = "hafen") => ({ id, board: { ...LANES, umgestellt: false, nur_in_datei: 0, noch_in_dateien: 0, datei_noch_alt: false, ...values } });

test("der Knopf über der Wand sagt, was zu holen ist, und fehlt, wo es nichts zu tun gibt", () => {
  assert.deepEqual([invitation(null), invitation({ board: null }), invitation(place()), invitation(place({ umgestellt: true }))], ["", "", "", ""]);
  assert.equal(invitation(place({ nur_in_datei: 12, noch_in_dateien: 3 })), "12 aus AUFGABEN.md aufs Board holen …");
  assert.equal(invitation(place({ noch_in_dateien: 3 })), "3 Einträge ins Wissen holen …");
  assert.equal(invitation(place({ umgestellt: true, datei_noch_alt: true })), "Nachricht an die Leitung …");
});

test("hängen schon Karten am Board, bietet Zettel für sich nur das schwarze Brett an", () => {
  assert.equal(invitation(place({ fertig: 2, noch_in_dateien: 3 })), "");
  assert.equal(invitation(place({ fertig: 2, nur_in_datei: 1 })), "1 aus AUFGABEN.md aufs Board holen …");
  assert.equal(invitation(place({ umgestellt: true, noch_in_dateien: 3 })), "");
});

test("die Ansicht zeigt erst die Vorschau, danach die Nachricht, und einen Weg zurück gibt es nicht", () => {
  assert.deepEqual([stageOf(null), stageOf({ board: null }), stageOf(place())].map(({ stage, why }) => [stage, Boolean(why)]), Array(3).fill(["none", true]));
  assert.deepEqual(stageOf(place({ nur_in_datei: 1 })), { stage: "there", why: "" });
  assert.deepEqual(stageOf(place({ noch_in_dateien: 1 })), { stage: "there", why: "" });
  assert.deepEqual(stageOf(place({ umgestellt: true, noch_in_dateien: 1 })), { stage: "after", why: "" });
});

test("ein leeres Board sagt, warum es leer ist und wo die Aufgaben noch stehen", () => {
  assert.deepEqual([isBlank(place()), isBlank(place({ ideen: 1 })), isBlank(place({ fragen: 1 })), isBlank({ board: null })], [true, false, false, false]);
  assert.equal(blankness(place({ ideen: 1, nur_in_datei: 4 })), "");
  assert.match(blankness(place()), /^Am Board hängt noch nichts\. Leg eine Karte an/);
  assert.match(blankness(place({ nur_in_datei: 12 })), /In AUFGABEN\.md stehen noch 12 Aufgaben und Fragen/);
});

test("das Angebot öffnet sich je Büro einmal von selbst, auch über einen Neustart hinweg", () => {
  const kept = { value: null, set(value) { this.value = value; } };
  const offers = new Offers(kept);
  const [harbour, tower] = [place({ nur_in_datei: 2 }), place({ noch_in_dateien: 1 }, "turm")];
  assert.deepEqual([null, { id: "x", board: null }, place(), place({ umgestellt: true, datei_noch_alt: true })].map((each) => offers.isDue(each)), Array(4).fill(false));
  assert.deepEqual([offers.isDue(harbour), offers.isDue(tower)], [true, true]);
  // Wo es nichts zu holen gab, war es kein Angebot: Kommt später eine Datei dazu, öffnet es sich noch.
  offers.made(place());
  assert.equal(kept.value, null);
  offers.made(harbour);
  offers.made(harbour);
  assert.deepEqual([offers.isDue(harbour), offers.isDue(tower)], [false, true]);
  offers.made(tower);
  assert.deepEqual([harbour, tower].map((each) => new Offers(kept).isDue(each)), [false, false]);
});

test("die Nachricht geht an die Leitung, oder mit der Datei in die Zwischenablage", async () => {
  const lead = (steuerbar) => ({ rollen: [], personen: [{ id: "a", rolle: "Leitung", zustand: "frei", steuerbar }] });
  assert.deepEqual([pressOf(lead(true)), pressOf(lead(false)), pressOf({ rollen: [], personen: [] })], ["lead", "copy", "copy"]);
  const prepared = { nachricht: "Mach das.", datei: "# Aufgaben\n" };
  assert.equal(whole(prepared), "Mach das.\n\n===== AUFGABEN.md =====\n\n# Aufgaben\n");
  const file = enclosed(prepared);
  assert.deepEqual([file.name, await file.text()], ["AUFGABEN.md", "# Aufgaben\n"]);
});

test("Vorschau, Übernehmen und Nachricht gehen an die Wege aus der Spec", async () => {
  const calls = [];
  const server = {
    token: "t",
    fetch: async (path, options = {}) => {
      calls.push([path, options.method ?? "GET", options.body ? JSON.parse(options.body) : undefined]);
      return new Response("{}", { status: 200, headers: { "Content-Type": "application/json" } });
    },
  };
  const wishes = withCard(NO_WISHES, "k0", { spalte: "ideen" });
  await previewMove(server, "ha/fen", wishes);
  await moveIn(server, "hafen", { ...wishes, pruefsumme: "3f", aenderung: 4 });
  await moveLetter(server, "hafen");
  assert.deepEqual(calls, [
    ["/api/bueros/ha%2Ffen/umzug/vorschau", "POST", wishes],
    ["/api/bueros/hafen/umzug", "POST", { ...wishes, pruefsumme: "3f", aenderung: 4 }],
    ["/api/bueros/hafen/umzug/nachricht", "GET", undefined],
  ]);
});
