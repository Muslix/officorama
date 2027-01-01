import assert from "node:assert/strict";
import { test } from "node:test";

import { call, emptiness, grid, mark, summary } from "../../src/officorama/buero/adapters/static/offices.mjs";
import { ROOM } from "../../src/officorama/buero/adapters/static/room/floorplan.mjs";
import { shape } from "../../src/officorama/buero/adapters/static/room/projection.mjs";
import { Place } from "../../src/officorama/buero/adapters/static/place.mjs";

const people = (...conditions) => conditions.map((zustand, index) => ({ id: `p${index}`, name: `Person ${index}`, zustand }));
const office = (id, ...conditions) => ({ id, name: `Büro ${id}`, ordner: `D:\\${id}`, gefunden: true, wandfarbe: "ton", personen: people(...conditions) });

test("von außen sieht man, wie viele arbeiten und wer wartet", () => {
  const facts = summary(office("a", "arbeitet", "wartet_auf_dich", "weg", "arbeitet", "hold"));
  assert.deepEqual([facts.working, facts.waits, facts.text], [2, ["Person 1"], "2 von 4 arbeiten"]);
  assert.deepEqual([mark(facts), call(facts)], ["wartet", "Person 1 wartet auf dich"]);
});

test("der Satz stimmt auch für einen, keinen und viele", () => {
  assert.equal(summary(office("a", "arbeitet", "frei")).text, "1 von 2 arbeitet");
  assert.equal(summary(office("a", "frei")).text, "1 da, niemand arbeitet");
  assert.equal(summary(office("a", "weg")).text, "Niemand da");
  assert.equal(summary({ ...office("a"), gefunden: false }).text, "Ordner nicht da");
  const both = summary(office("a", "wartet_auf_dich", "wartet_auf_dich"));
  assert.deepEqual([mark(both), call(both)], ["2 warten", "2 warten auf dich"]);
  const nobody = summary(office("a", "frei"));
  assert.deepEqual([mark(nobody), call(nobody)], ["", ""]);
});

const SIZES = { gap: 20, caption: 58, least: 260 };

test("jede Zahl von Büros passt ins Gebäude, solange die Räume groß genug sind", () => {
  for (const [width, height] of [[1872, 880], [1232, 530]]) {
    for (let count = 1; count <= 30; count += 1) {
      const { columns, width: wide, height: high } = grid(count, width, height, SIZES);
      const rows = Math.ceil(count / columns);
      assert.ok(columns * wide + (columns - 1) * SIZES.gap <= width, `${count} sind zu breit`);
      assert.ok(wide >= SIZES.least, `${count} sind zu klein`);
      const fits = rows * high + (rows - 1) * SIZES.gap <= height;
      if (count <= 6) assert.ok(fits, `${count} sind zu hoch`);
    }
  }
  assert.equal(grid(2, 1872, 880, SIZES).columns, 2);
  assert.equal(grid(4, 1872, 880, SIZES).columns, 2);
});

test("ein schmales Fenster zeigt eine Spalte", () => {
  assert.deepEqual(grid(3, 200, 300, SIZES), { columns: 1, width: 200, height: Math.floor(200 / shape(ROOM)) + SIZES.caption });
});

test("die leere Seite weiß, ob es noch kein Büro gibt oder die Liste nicht lesbar ist", () => {
  const source = { name: "Büros", ok: true, hinweis: null };
  assert.deepEqual(emptiness({ bueros: [], quellen: [source] }), { trouble: null });
  assert.deepEqual(emptiness({ bueros: [], quellen: [{ ...source, ok: false, hinweis: "kaputt" }] }), { trouble: "kaputt" });
  assert.equal(emptiness({ bueros: [office("a")], quellen: [{ ...source, ok: false }] }), null);
});

const memory = (value = null) => ({ value, set(next) { this.value = next; } });
const seen = (place, ...ids) => {
  const { office: found, outside } = place.look(ids.map((id) => ({ id })));
  return outside ? "Gebäude" : (found?.id ?? null);
};

test("ohne Wahl gilt das erste Büro, sonst das gemerkte", () => {
  assert.equal(seen(new Place(memory()), "a", "b"), "a");
  assert.equal(seen(new Place(memory("b")), "a", "b"), "b");
  assert.equal(seen(new Place(memory("b"))), null);
});

test("ein eben eröffnetes Büro erscheint, sobald es im Stand ist", () => {
  const place = new Place(memory("b"));
  assert.equal(seen(place, "a", "b"), "b");
  place.enter("c");
  assert.equal(seen(place, "a", "b"), "b");
  assert.equal(seen(place, "a", "b", "c"), "c");
});

test("wird das Büro geschlossen, in dem man ist, gilt das erste", () => {
  const place = new Place(memory("b"));
  assert.equal(seen(place, "a", "b"), "b");
  assert.equal(seen(place, "a"), "a");
  assert.equal(seen(place), null);
});

test("vor das Gebäude und zurück, aber nur, wenn es eines gibt", () => {
  const place = new Place(memory("b"));
  place.step();
  assert.equal(seen(place, "a", "b"), "Gebäude");
  place.step();
  assert.equal(seen(place, "a", "b"), "b");
  place.step(true);
  assert.equal(seen(place), null);
  place.enter("a");
  assert.equal(seen(place, "a", "b"), "a");
});

test("ist ein Zustand unbekannt, behauptet das Gebäude nicht, dass niemand arbeitet", () => {
  assert.equal(summary(office("a", "unbekannt", "frei")).text, "2 da, Zustand teils unbekannt");
  assert.equal(summary(office("a", "unbekannt", "arbeitet")).text, "1 von 2 arbeitet");
});
