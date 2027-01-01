import assert from "node:assert/strict";
import { test } from "node:test";

import { former, moved, proposals, rules, story, tooMany } from "../../src/officorama/buero/adapters/static/guidelines.mjs";

const DAY = "2026-12-20T15:00:00+01:00";
const NOW = "2026-12-28T15:00:00+01:00";
const YOU = { id: "du", name: "du", rolle: null };
const LEAD = { id: "l", name: "Leitung (Hafen)", rolle: "Leitung" };
const own = (nummer, more = {}) => ({ id: `r${nummer}`, nummer, text: `Regel ${nummer}`, fuer: [], von: YOU, seit: DAY, stand: "gilt", meeting: null, fassung: 2, entschieden: null, ...more });
const met = (nummer, more = {}) => own(nummer, { id: `m${nummer}`, von: LEAD, meeting: 3, fassung: null, ...more });
const facts = (more) => ({ regeln: [], vorschlaege: [], frueher: [], zu_viel_fuer: [], ...more });
const plain = (words) => words.replaceAll("\u00a0", " ");

test("eine Liste für beide Arten, jede sagt, für wen und woher", () => {
  const found = rules(facts({ regeln: [own(1), met(1, { fuer: ["Grafik"] }), met(2, { stand: "fest" })] }));
  assert.deepEqual(found.map(({ about }) => plain(about)), [
    "Für alle. Von dir, seit 20.12.",
    "Für Grafik. Aus Meeting 3, seit 20.12.",
    "Für alle. Aus Meeting 3, zweimal bewährt",
  ]);
  assert.deepEqual(found.map(({ id, meeting, first, last }) => [id, meeting, first, last]), [
    ["r1", false, true, false],
    ["m1", true, false, false],
    ["m2", true, false, true],
  ]);
});

test("im Feld steht der Text mit seinen Zeichen, vorgelesen wird er ohne", () => {
  const text = "**Melden:** Erst `npm test`, dann\n- schreiben\n- <b>warten</b>";
  const [one] = rules(facts({ regeln: [own(1, { text })] }));
  assert.equal(one.words, text);
  assert.equal(one.spoken, "Melden: Erst npm test, dann\n- schreiben\n- <b>warten</b>");
});

test("ein Vorschlag bringt alles für ein Ja oder Nein mit", () => {
  const office = { id: "x", rollen: [{ name: "Leitung" }, { name: "Spiel" }] };
  const [one] = proposals(facts({ vorschlaege: [own(4, { von: LEAD, fuer: ["Spiel"], stand: "vorgeschlagen" })] }), office);
  assert.equal(plain(one.about), "Für Spiel. Vorschlag von Leitung, 20.12.");
  assert.deepEqual(one.ruling, { office: "x", number: 4, change: "Regel 4", roles: ["Spiel"], crew: ["Leitung", "Spiel"], open: true, valid: false });
});

test("was nicht mehr gilt, sagt, seit wann und warum", () => {
  const ended = former(facts({ frueher: [own(1, { stand: "verworfen", entschieden: { zeit: NOW, grund: "Überholt." } }), own(2, { stand: "abgelehnt", entschieden: { zeit: NOW, grund: "" } })] }));
  assert.deepEqual(ended.map(({ about, reason }) => [plain(about), reason]), [["Abgeschafft am 28.12.", "Grund: Überholt."], ["Abgelehnt am 28.12.", ""]]);
});

test("sie wandern um einen Platz und nie über den Rand", () => {
  const ids = ["r1", "m1", "r2"];
  assert.deepEqual(moved(ids, "m1", -1), ["m1", "r1", "r2"]);
  assert.deepEqual(moved(ids, "m1", 1), ["r1", "r2", "m1"]);
  assert.deepEqual(moved(ids, "r1", -1), ids);
  assert.deepEqual(moved(ids, "r2", 1), ids);
  assert.deepEqual(moved(ids, "weg", 1), ids);
  assert.deepEqual(ids, ["r1", "m1", "r2"], "die alte Liste bleibt");
});

test("für wen es zu viele sind, steht da, sonst nichts", () => {
  assert.equal(tooMany(facts()), "");
  assert.match(tooMany(facts({ zu_viel_fuer: ["Grafik", "Spiel"] })), /in den Einstieg von Grafik und Spiel/);
});

test("der Verlauf nennt, was sie vorher war, nur bei einer Änderung", () => {
  const vorher = { text: "**Früher** so.", fuer: ["Spiel"] };
  const steps = [
    { zeit: DAY, wer: LEAD, schritt: "vorgeschlagen", vorher: null, grund: "" },
    { zeit: DAY, wer: YOU, schritt: "geaendert", vorher, grund: "" },
    { zeit: NOW, wer: YOU, schritt: "abgeschafft", vorher, grund: "Überholt." },
  ];
  const lines = story(steps, NOW);
  assert.deepEqual(lines.map(({ line }) => plain(line).split(": ")[1]), ["vorgeschlagen von Leitung", "geändert von dir", "abgeschafft von dir"]);
  assert.deepEqual(lines.map(({ before }) => before), ["", "Vorher: Früher so. (Für Spiel)", ""]);
  assert.deepEqual(lines.map(({ reason }) => reason), ["", "", "Grund: Überholt."]);
});
