import assert from "node:assert/strict";
import { test } from "node:test";

import { former, groups, moved, proposals, rules, story, tooMany } from "../../src/officorama/buero/adapters/static/guidelines.mjs";

const DAY = "2026-12-20T15:00:00+01:00";
const NOW = "2026-12-28T15:00:00+01:00";
const YOU = { id: "du", name: "du", rolle: null };
const LEAD = { id: "l", name: "Leitung (Hafen)", rolle: "Leitung" };
const own = (nummer, more = {}) => ({ id: `r${nummer}`, nummer, text: `Regel ${nummer}`, fuer: [], von: YOU, seit: DAY, stand: "gilt", meeting: null, fassung: 2, entschieden: null, ...more });
const met = (nummer, more = {}) => own(nummer, { id: `m${nummer}`, von: LEAD, meeting: 3, fassung: null, ...more });
const facts = (more) => ({ regeln: [], vorschlaege: [], frueher: [], zu_viel_fuer: [], ...more });
const plain = (words) => words.replaceAll("\u00a0", " ");

test("eine Liste für beide Arten, jede sagt, woher", () => {
  const found = rules(facts({ regeln: [own(1), met(1, { fuer: ["Grafik"] }), met(2, { stand: "fest" })] }));
  assert.deepEqual(found.map(({ about }) => plain(about)), [
    "Von dir, seit 20.12.",
    "Aus Meeting 3, seit 20.12.",
    "Aus Meeting 3, zweimal bewährt",
  ]);
  assert.deepEqual(found.map(({ id, meeting }) => [id, meeting]), [["r1", false], ["m1", true], ["m2", true]]);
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

const CREW = ["Leitung", "Spiel", "Prüfer"];
const shown = (regeln, crew = CREW) => groups(facts({ regeln }), crew).map(({ title, rows }) => [plain(title), rows.map(({ id }) => id)]);

test("zuerst für alle, dann je Rolle wie im Team, dann für mehrere, jede genau einmal", () => {
  const regeln = [own(1, { fuer: ["Prüfer", "Leitung"] }), own(2, { fuer: ["Prüfer"] }), own(3), met(1, { fuer: ["Leitung"] }), own(4, { fuer: ["Leitung", "Prüfer"] }), met(2), own(5, { fuer: ["Spiel", "Prüfer"] })];
  assert.deepEqual(shown(regeln), [
    ["Für alle", ["r3", "m2"]],
    ["Leitung", ["m1"]],
    ["Prüfer", ["r2"]],
    ["Leitung und Prüfer", ["r1", "r4"]],
    ["Spiel und Prüfer", ["r5"]],
  ]);
});

test("eine umbenannte Rolle behält ihren Platz, was es nicht mehr gibt, steht hinter den anderen", () => {
  assert.deepEqual(shown([own(1, { fuer: ["Prüfer"] }), own(2, { fuer: ["Chefin"] })], ["Chefin", "Spiel", "Prüfer"]), [["Chefin", ["r2"]], ["Prüfer", ["r1"]]]);
  assert.deepEqual(shown([own(1, { fuer: ["Zeichner"] }), own(2, { fuer: ["Alt"] }), own(3, { fuer: ["Prüfer"] })]), [["Prüfer", ["r3"]], ["Alt", ["r2"]], ["Zeichner", ["r1"]]]);
});

test("ohne Regel gibt es keine Gruppe, und 60 stehen alle da, jede Gruppe mit einem Anfang und einem Ende", () => {
  assert.deepEqual(shown([]), []);
  const whom = [[], ["Spiel"], ["Leitung", "Spiel"]];
  const found = groups(facts({ regeln: Array.from({ length: 60 }, (_, at) => own(at + 1, { fuer: whom[at % 3] })) }), CREW);
  assert.deepEqual(found.map(({ rows }) => rows.length), [20, 20, 20]);
  assert.equal(new Set(found.flatMap(({ rows }) => rows.map(({ id }) => id))).size, 60);
  for (const { rows } of found) {
    assert.deepEqual(rows.filter(({ first }) => first), [rows[0]]);
    assert.deepEqual(rows.filter(({ last }) => last), [rows.at(-1)]);
  }
});

test("sie wandern in ihrer Gruppe, und was für andere gilt, behält seinen Platz", () => {
  const ids = ["r1", "g1", "r2", "g2", "m1"];
  const all = ["r1", "r2", "m1"];
  assert.deepEqual(moved(ids, all, "r2", -1), ["r2", "g1", "r1", "g2", "m1"]);
  assert.deepEqual(moved(ids, all, "r2", 1), ["r1", "g1", "m1", "g2", "r2"]);
  assert.deepEqual(moved(moved(ids, all, "r2", 1), ["r1", "m1", "r2"], "r2", -1), ids, "hin und zurück");
  assert.deepEqual(moved(ids, all, "r1", -1), ids);
  assert.deepEqual(moved(ids, all, "m1", 1), ids);
  assert.deepEqual(moved(ids, all, "weg", 1), ids);
  assert.deepEqual(ids, ["r1", "g1", "r2", "g2", "m1"], "die alte Liste bleibt");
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
