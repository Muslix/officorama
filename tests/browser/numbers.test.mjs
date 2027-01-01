// „Zahlen“ in Worten: was fehlt, ist nicht messbar und nie 0, und beide Zahlen bleiben sichtbar (Spec 7.1).

import assert from "node:assert/strict";
import { test } from "node:test";

import { amount, detail, entries, MEASURES, readCases, readNumber, table, wish } from "../../src/officorama/buero/adapters/static/numbers.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

const plain = (words) => words.replaceAll("\u00a0", " ");
const NONE = Object.fromEntries(MEASURES.map((measure) => [measure, null]));
const YOU = { id: "du", name: "du", rolle: null };
const LEAD = { id: "p-1", name: "Kai", rolle: "Leitung" };
const half = (faelle, schnitt, alle = { faelle, schnitt }) => ({ faelle, schnitt, alle });
const fall = (id, seite, more = {}) => ({ id, seite, text: `Fall ${id}`, wert: id, zeit: "2026-12-22T10:00:00+01:00", karte: null, zaehlt_nicht: null, ...more });
const REFORM = {
  nummer: 1, was: "Immer derselbe Spielstand", von: LEAD, seit: "2026-12-21T17:00:00+01:00", mass: null, gezaehlt: "Versuche", je: "Probe", genug: 5, besser: "weniger",
  vorher: half(2, 4), nachher: half(1, 2.25, { faelle: 2, schnitt: 5 }), urteil: "nicht_messbar", hinweise: ["Zu wenige."],
  notizen: [{ text: "Anderes Modell.", wer: LEAD, zeit: "2026-12-23T10:00:00+01:00" }],
  faelle: [fall(1, "vorher"), fall(2, "vorher"), fall(3, "nachher"), fall(4, "nachher", { zaehlt_nicht: { grund: "Absturz.", wer: YOU, zeit: "2026-12-23T10:00:00+01:00" } })],
  datei: null,
};

test("jede Zahl hat ihre Einheit, und was fehlt, ist keine 0", () => {
  assert.equal(plain(amount("dauer", 9000)), "2 h 30 min");
  assert.equal(plain(amount("auf_dich", 0)), "0 min");
  assert.equal(plain(amount("verbrauch", 2_150_000)), "2,2 Mio.");
  assert.equal(amount("wieder_offen", 1.25), "1,3");
  assert.equal(amount("nachrichten", 0), "0");
  for (const measure of [...MEASURES, null]) assert.equal(amount(measure, null), "nicht messbar");
});

test("der Durchschnitt zählt nur, was gemessen ist", () => {
  const card = (nummer, werte) => ({ nummer, titel: "Kran", genommen: null, fertig: "2026-12-23T16:00:00+01:00", werte: { ...NONE, ...werte } });
  const { averages, rows } = table([card(8, { wieder_offen: 2 }), card(9, { wieder_offen: 0 }), card(10, {})]);
  const reopened = averages.find(({ id }) => id === "wieder_offen");
  assert.deepEqual([reopened.value, reopened.count], ["1", "2 Karten"]);
  assert.deepEqual([averages[0].value, averages[0].count], ["nicht messbar", "0 Karten"]);
  assert.deepEqual([rows[0].title, rows[0].day], ["8 · Kran", "23.12."]);
  assert.deepEqual(rows[2].values.map(({ text }) => text), MEASURES.map(() => "–"));
  assert.deepEqual(table([]).rows, []);
});

test("eine Änderung zeigt beide Zahlen, sobald ein Fall nicht zählt", () => {
  const found = detail(REFORM);
  assert.equal(found.how, "Gemessen an: Versuche, je Probe, seit 21.12. von Kai. Weniger ist besser.");
  assert.deepEqual(found.before, { value: "4", count: "2 Fälle", all: "" });
  assert.deepEqual(found.after, { value: "2,3", count: "1 Fall", all: "mit allen: 5 (2 Fälle)" });
  assert.deepEqual(found.groups.map(({ title, cases }) => [title, cases.length]), [["Vorher", 2], ["Nachher", 2]]);
  assert.equal(found.groups[1].cases[1].out, "zählt nicht: Absturz.");
  assert.deepEqual([found.counts, found.verdict.name], [true, "nicht messbar"]);
  assert.deepEqual(entries([REFORM]), [{ id: "1", title: REFORM.was, verdict: "nicht_messbar", note: "nicht messbar" }]);
});

test("zählt das Board selbst, steht die Karte dabei, und mittendrin lässt sich nichts herausnehmen", () => {
  const found = detail({ ...REFORM, mass: "dauer", gezaehlt: "", je: "", von: YOU, besser: "mehr", faelle: [fall(12, "mittendrin", { karte: 12, wert: 60 })] });
  assert.equal(found.how, "Gemessen an: Dauer, je Karte, seit 21.12. von dir. Mehr ist besser.");
  assert.equal(found.counts, false);
  const [{ cases: [only] }] = found.groups;
  assert.deepEqual([only.title, plain(only.value), only.optional], ["12 · Fall 12", "1 min", false]);
});

test("eine Zeile aus der Datei steht Wort für Wort da", () => {
  const datei = { rueckblick: null, gemessen_an: "Suchen", vorher: "3", nachher: "", urteil: "wirkt" };
  const found = detail({ ...REFORM, seit: null, faelle: [], hinweise: [], notizen: [], urteil: "geholfen", datei });
  assert.deepEqual([found.before, found.after, found.counts, found.groups], [null, null, false, []]);
  assert.deepEqual(found.file.map(({ words }) => words), ["steht nicht da", "Suchen", "3", "steht nicht da", "wirkt"]);
});

test("die Fälle davor, je Zeile einer", () => {
  assert.deepEqual(readCases("Montag: 4\n\n  Lauf 2: spät: 2,5 \n"), { cases: [{ text: "Montag", wert: 4 }, { text: "Lauf 2: spät", wert: 2.5 }], wrong: null });
  assert.deepEqual(readCases(""), { cases: [], wrong: null });
  for (const wrong of ["Montag", "Montag: viel", ": 4", "Montag: -1"]) assert.equal(readCases(`Gut: 1\n${wrong}`).wrong, wrong);
  assert.deepEqual([readNumber("2,5"), readNumber(" 3 "), readNumber(""), readNumber("drei")], [2.5, 3, null, null]);
});

test("was das Formular schickt", () => {
  const form = { change: "Neu", measure: "", own: "Versuche", per: "Probe", enough: 5, better: "weniger", before: [{ text: "Montag", wert: 4 }], day: "2026-12-20", hint: "" };
  const now = "2026-12-28T14:00:00+01:00";
  assert.deepEqual(wish(form, now), {
    was: "Neu", mass: null, gezaehlt: "Versuche", je: "Probe", vorher: form.before, genug: 5, besser: "weniger", seit: "2026-12-20T00:00:00+01:00", hinweis: "",
  });
  const counted = wish({ ...form, measure: "dauer", day: "" }, now);
  assert.deepEqual([counted.mass, counted.seit, "vorher" in counted], ["dauer", null, false]);
});

test("auf Englisch", (t) => {
  speak("en");
  t.after(() => speak("de"));
  assert.equal(detail(REFORM).how, "Measured by: Versuche, per Probe, since 21 Dec by Kai. Less is better.");
  assert.equal(detail({ ...REFORM, mass: "dauer", gezaehlt: "", je: "" }).how, "Measured by: Duration, per card, since 21 Dec by Kai. Less is better.");
  assert.equal(amount("dauer", null), "not measurable");
});
