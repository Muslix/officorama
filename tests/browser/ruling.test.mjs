import assert from "node:assert/strict";
import { test } from "node:test";

import { entries } from "../../src/officorama/buero/adapters/static/numbers.mjs";
import { amended, audience, choices, ruleOf, waiting } from "../../src/officorama/buero/adapters/static/ruling.mjs";

const ZEIT = "2026-12-28T15:00:00+01:00";
const got = (id, rolle) => ({ wer: { id, name: `Name ${id}`, rolle }, zeit: ZEIT });
const reform = (stand, more = {}) => ({ nummer: 4, was: "Hol zuerst main.", urteil: "nicht_messbar", regel: { meeting: 3, stand, fuer: ["Grafik", "Industrie"], beitraege: [1], bewaehrt: 0, bekommen: [], entschieden: null, ...more } });

test("für wen sie gilt", () => {
  assert.equal(audience(["Grafik", "Industrie"]), "Für Grafik und Industrie");
  assert.equal(audience([]), "Für alle");
});

test("eine Änderung ohne Meeting ist keine Regel", () => {
  assert.equal(ruleOf({ nummer: 1, was: "x", regel: null }), null);
  assert.equal(waiting({ regel: null }), null);
});

test("vorgeschlagen entscheidet der Nutzer, was gilt, kann er beenden, und sonst nichts", () => {
  const at = (stand) => ruleOf(reform(stand));
  const stands = ["vorgeschlagen", "gilt", "fest", "abgelehnt", "verworfen"];
  assert.deepEqual(stands.map((stand) => [at(stand).open, at(stand).valid]), [[true, false], [false, true], [false, true], [false, false], [false, false]]);
  assert.equal(new Set(stands.map((stand) => at(stand).lines[0])).size, 5);
  for (const stand of stands) assert.match(at(stand).lines[0], /Meeting 3/);
});

test("wer sie kennt, steht dabei, jede Rolle eines Tages einmal", () => {
  assert.match(ruleOf(reform("gilt")).lines.at(-1), /^Noch kennt es niemand/);
  const known = ruleOf(reform("gilt", { bekommen: [got("a", "Grafik"), got("b", "Grafik"), got("c", null)] })).lines.at(-1);
  assert.equal(known.replaceAll("\u00a0", " "), "Das kennen: Grafik (28.12.), Name c (28.12.). Seit dem Ersten wird gemessen.");
  assert.equal(ruleOf(reform("vorgeschlagen")).lines.length, 2, "vorher kennt sie niemand, das versteht sich");
});

test("warum sie nicht gilt", () => {
  const entschieden = { wer: { id: "du", name: "du", rolle: null }, zeit: ZEIT, grund: "Zu streng." };
  const { lines } = ruleOf(reform("abgelehnt", { entschieden }));
  assert.equal(lines.at(-1), "Grund: Zu streng.");
  assert.equal(lines.at(-2).replaceAll("\u00a0", " "), "Zuletzt entschieden am 28.12.: du.");
});

test("an der Änderung steht, dass die Leitung entscheidet und entschieden hat", () => {
  const open = ruleOf(reform("vorgeschlagen", { entscheidet: "leitung" }));
  assert.match(open.lines[0], /Meeting 3\. Darüber entscheidet die Leitung, du kannst ihr zuvorkommen/);
  assert.equal(open.open, true, "zuvorkommen heißt: Die Knöpfe bleiben");
  const by = (wer) => ruleOf(reform("gilt", { entschieden: { wer, zeit: ZEIT, grund: "" } })).lines.find((line) => line.startsWith("Zuletzt")).replaceAll("\u00a0", " ");
  assert.equal(by({ id: "l", name: "Lotse", rolle: "Leitung" }), "Zuletzt entschieden am 28.12.: Leitung.");
  assert.equal(by({ id: "l", name: "Lotse", rolle: null }), "Zuletzt entschieden am 28.12.: Lotse.");
});

test("zum Ändern stehen alle Rollen da, auch eine von früher", () => {
  assert.deepEqual(choices(["Leitung", "Grafik"], ["Grafik", "Ton"]), [{ id: "Leitung", on: false }, { id: "Grafik", on: true }, { id: "Ton", on: true }]);
  assert.deepEqual(amended("  Hol main. ", []), { art: "bestaetigen", was: "Hol main.", fuer: [] });
});

test("in der Liste steht, auf wen sie wartet", () => {
  assert.deepEqual(entries([reform("vorgeschlagen"), reform("vorgeschlagen", { entscheidet: "leitung" }), reform("gilt")]).map(({ note }) => note), ["wartet auf dich", "wartet auf die Leitung", "nicht messbar"]);
});
