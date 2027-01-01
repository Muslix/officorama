import assert from "node:assert/strict";
import { test } from "node:test";

import { COLUMNS } from "../../src/officorama/buero/adapters/static/kanban.mjs";
import { BOARD, TASK_WALL } from "../../src/officorama/buero/adapters/static/room/floorplan.mjs";
import { columnArea, Pinned, SHIFT, WANDER } from "../../src/officorama/buero/adapters/static/room/pinned.mjs";

const many = (count, make) => Array.from({ length: count }, (_, index) => make(index));
const note = (nummer) => ({ key: `wissen:${nummer}`, column: "brett", who: "Grafik", person: "b" });
/** Die Aufgabenwand mit diesen Karten je Spalte; jede Spalte ist da, auch eine leere. */
const wallWith = (cards = {}) => new Map(COLUMNS.map((column) => [column, (cards[column] ?? []).map((nummer) => ({ key: `karte:${nummer}`, column, who: "Spiel", person: "a" }))]));
const nobody = new Set();

/** Was hängt: Karten je Spalte, Zettel am Brett und ein Rückblick. */
const hang = (pinned, now, { cards, notes = [], review = null }, first = false) => pinned.show({ rueckblick: review }, now, first, wallWith(cards), notes);

function opened(state) {
  const pinned = new Pinned();
  assert.deepEqual(hang(pinned, 0, state, true), [], "was beim Öffnen der Seite schon da ist, hängt niemand auf");
  pinned.step(0, nobody);
  return pinned;
}
const at = (pinned, now, key) => pinned.visible(now).find((pin) => pin.key === key);
const onBoard = (pinned, now = 0) => pinned.visible(now).filter(({ column }) => column === "brett");
const middle = ([s0, , s1]) => (s0 + s1) / 2;

test("jede Karte hängt in ihrer Spalte, auch bei zwanzig, und keine über einer anderen", () => {
  assert.equal(COLUMNS.length, 6);
  for (const count of [1, 8, 9, 18, 20, 60]) {
    const cards = Object.fromEntries(COLUMNS.map((column, part) => [column, many(count, (i) => 100 * part + i)]));
    const pinned = opened({ cards, notes: many(count, note) });
    for (const column of [...COLUMNS, "brett"]) {
      const pins = pinned.visible(0).filter((pin) => pin.column === column);
      const area = column === "brett" ? BOARD : columnArea(column);
      assert.equal(pins.length, Math.min(count, column === "brett" ? 40 : 32), `${column} ${count}`);
      pins.forEach(({ at: [s0, z0, s1, z1] }, index) => {
        assert.ok(s0 >= area.from && s1 <= area.to && z0 >= area.bottom && z1 <= area.top, `${column} ${count}: ragt hinaus`);
        assert.ok(s1 > s0 && z1 > z0);
        for (const { at: other } of pins.slice(index + 1)) assert.ok(s1 <= other[0] || other[2] <= s0 || z1 <= other[1] || other[3] <= z0, `${column} ${count}: übereinander`);
      });
    }
  }
});

test("passt nicht alles hin, hängt am Brett und bei „Fertig“ das Letzte, sonst das Erste", () => {
  const pinned = opened({ cards: { als_naechstes: many(40, (i) => i), fertig: many(40, (i) => 100 + i) }, notes: many(50, note) });
  assert.ok(at(pinned, 0, "karte:0") && !at(pinned, 0, "karte:39"));
  assert.ok(!at(pinned, 0, "karte:100") && at(pinned, 0, "karte:139"));
  assert.deepEqual([onBoard(pinned)[0].key, onBoard(pinned).at(-1).key], ["wissen:10", "wissen:49"]);
});

test("wird eine Aufgabe fertig, wandert ihre Karte ohne Sprung in die andere Spalte", () => {
  const pinned = opened({ cards: { in_arbeit: [1, 2] } });
  const before = at(pinned, 0, "karte:1").at;
  hang(pinned, 10, { cards: { in_arbeit: [2], fertig: [1] } });
  pinned.step(10, nobody);
  assert.deepEqual(at(pinned, 10, "karte:1").at, before);
  const half = at(pinned, 10 + WANDER / 2, "karte:1");
  assert.ok(half.lift > 0.9, "unterwegs ist sie von der Wand abgehoben");
  assert.ok(middle(half.at) > middle(before) && middle(half.at) < columnArea("fertig").to);
  const after = at(pinned, 10.01 + WANDER, "karte:1");
  assert.ok(after.at[0] >= columnArea("fertig").from && after.lift === 0);
  // Die zweite rückt nach, ohne abzuheben.
  assert.equal(at(pinned, 10 + SHIFT / 2, "karte:2").lift, 0);
  assert.deepEqual(at(pinned, 10.01 + SHIFT, "karte:2").at, before);
});

test("ändert sich unterwegs noch etwas, geht es von dort weiter, wo die Karte gerade ist", () => {
  const pinned = opened({ cards: { als_naechstes: [1] } });
  hang(pinned, 0, { cards: { in_arbeit: [1] } });
  const there = at(pinned, 0.8, "karte:1").at;
  hang(pinned, 0.8, { cards: { in_arbeit: [1] } });
  assert.deepEqual(at(pinned, 0.8, "karte:1").at, there, "derselbe Stand noch einmal stört sie nicht");
  hang(pinned, 0.8, { cards: { fertig: [1] } });
  assert.deepEqual(at(pinned, 0.8, "karte:1").at, there);
});

test("ein neuer Zettel nennt den, der ihn schrieb, und hängt erst, wenn der ihn loslässt", () => {
  const pinned = opened({ notes: [note(1)] });
  assert.deepEqual(hang(pinned, 5, { notes: [note(1), note(2)] }), [{ key: "wissen:2", person: "b" }]);
  pinned.step(5, new Set(["wissen:2"]));
  assert.equal(at(pinned, 6, "wissen:2"), undefined);
  pinned.step(8, nobody);
  const [start, end] = [8, 8.01 + SHIFT].map((now) => at(pinned, now, "wissen:2").at);
  assert.notDeepEqual(start, end, "er gleitet aus der Hand an seinen Platz");
  assert.ok(end[0] >= BOARD.from && end[2] <= BOARD.to);
});

test("geht ein Zettel und kommt ein anderer, ist nur der andere neu; ein entfernter schickt niemanden los", () => {
  const pinned = opened({ notes: [note(1), note(2), note(3)] });
  // Es sind gleich viele, und doch ist einer neu.
  assert.deepEqual(hang(pinned, 1, { notes: [note(2), note(3), note(4)] }).map(({ key }) => key), ["wissen:4"]);
  assert.deepEqual(hang(pinned, 2, { notes: [note(4)] }), []);
  assert.equal(pinned.visible(2).length, 1);
});

test("kommt das Board erst nach dem Öffnen oder war es kurz weg, hängt alles schon da, und niemand geht los", () => {
  const review = decided(1);
  const pinned = new Pinned();
  assert.deepEqual(pinned.show({ rueckblick: review }, 0, true, null, null), []);
  assert.deepEqual(onBoard(pinned).map(({ key }) => key), ["aenderung:1"], "bis das Board da ist, nur die Änderung");
  assert.deepEqual(hang(pinned, 1, { cards: { in_arbeit: [7] }, notes: [note(1), note(2)], review }), []);
  assert.equal(pinned.visible(1).length, 4);
  assert.deepEqual(pinned.show(null, 2, false, null, null), []);
  assert.deepEqual(pinned.visible(2), []);
  assert.deepEqual(hang(pinned, 3, { cards: { in_arbeit: [7] }, notes: [note(1), note(2), note(3)], review }), []);
  assert.deepEqual(hang(pinned, 4, { notes: [note(1), note(2), note(3), note(4)], review }), [{ key: "wissen:4", person: "b" }], "ein neuer danach schon");
});

test("auch ohne Team-Ordner hängt am Board alles, und ein neuer Zettel wird aufgehängt", () => {
  const pinned = new Pinned();
  pinned.show(null, 0, true, wallWith({ pruefen: [1] }), [note(1)]);
  assert.deepEqual(pinned.show(null, 1, false, wallWith({ pruefen: [1] }), [note(1), note(2)]).map(({ key }) => key), ["wissen:2"]);
  assert.equal(pinned.visible(1).length, 3);
});

test("ohne Bewegung hängt alles sofort", () => {
  const pinned = opened({ cards: { in_arbeit: [1] } });
  const [fresh] = hang(pinned, 1, { cards: { fertig: [1] }, notes: [note(1)] });
  pinned.step(1, new Set([fresh.key]));
  pinned.settle();
  assert.deepEqual(pinned.visible(1), pinned.visible(9));
  assert.equal(pinned.visible(1).length, 2);
  assert.ok(at(pinned, 1, "karte:1").at[0] >= columnArea("fertig").from && columnArea("fertig").to <= TASK_WALL.to);
});

const decided = (nummer, values = {}) => ({ nummer, datum: "28.12.2026", aenderung: "Erst laden, dann melden.", beitraege: [{ rolle: "Leitung", person: "l", art: "aenderung", text: "Erst laden, dann melden." }], ...values });

test("die beschlossene Änderung hängt vorn am Brett, auch neben mehr Zetteln, als hinpassen", () => {
  const notes = onBoard(opened({ notes: many(50, note), review: decided(2) }));
  assert.equal(notes.length, 40);
  assert.deepEqual([notes[0].key, notes[0].decision, notes[0].person], ["aenderung:2", true, "l"]);
  assert.ok(notes.slice(1).every(({ decision }) => !decision) && notes.at(-1).key === "wissen:49");
});

test("beschließt der nächste Rückblick etwas anderes, hängt die Leitung die neue Karte auf, und die alte geht", () => {
  const pinned = opened({ review: decided(1) });
  assert.deepEqual(hang(pinned, 5, { review: decided(2) }), [{ key: "aenderung:2", person: "l" }]);
  assert.ok(!at(pinned, 5, "aenderung:1"));
  assert.deepEqual(hang(pinned, 6, { review: decided(2, { aenderung: "Erst laden." }) }), [], "ein verbessertes Wort ist keine neue");
  assert.deepEqual(hang(pinned, 7, { review: decided(3, { aenderung: "" }) }), [], "ohne Änderung gibt es keine Karte");
  assert.deepEqual(pinned.visible(7), []);
  assert.deepEqual(hang(pinned, 8, { review: decided(4, { beitraege: [] }) }), [{ key: "aenderung:4", person: null }], "auch wenn niemand sie sagt");
});
