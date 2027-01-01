import assert from "node:assert/strict";
import { test } from "node:test";

import { RULES } from "../../src/officorama/buero/adapters/static/room/floorplan.mjs";
import { slips, strokes } from "../../src/officorama/buero/adapters/static/room/rules.mjs";

/** Die erlaubten 60 und alles, was vorher eine neue Spalte braucht. */
const COUNTS = [0, 1, 10, 11, 20, 21, 26, 30, 60];

test("je Regel ein Strich, auch bei 26; von 60 so viele, wie hineinpassen", () => {
  assert.deepEqual(COUNTS.map((count) => strokes(count, 0).length), [0, 1, 10, 11, 20, 21, 26, 30, 30]);
});

test("kein Strich ragt über die Tafel, und keiner berührt einen anderen", () => {
  for (const count of COUNTS) {
    const lines = strokes(count, 0);
    lines.forEach(([from, to, z], index) => {
      assert.ok(from > RULES.from + 0.05 && to < RULES.to - 0.05 && to - from > 0.2, `${count}: zu breit oder nur ein Punkt`);
      assert.ok(z > RULES.bottom + 0.05 && z < RULES.top - 0.4, `${count}: unter der Überschrift`);
      for (const [start, end, height] of lines.slice(index + 1)) assert.ok(Math.abs(height - z) > 0.08 || start > to || from > end, `${count}: übereinander`);
    });
  }
});

test("je Vorschlag hängt ein Zettel an der Tafel, höchstens drei, und jeder ist zu sehen", () => {
  assert.deepEqual([0, 1, 2, 3, 60].map((count) => slips(count).length), [0, 1, 2, 3, 3]);
  const places = slips(3);
  for (const [s0, z0, s1, z1] of places) assert.ok(s0 > RULES.from && s1 < RULES.to && z0 > RULES.bottom && z1 < RULES.top - 0.4);
  places.slice(1).forEach(([s0], index) => assert.ok(s0 - places[index][0] >= 0.15, "der vordere verdeckt nicht alles"));
});

test("ein Zettel verdeckt keinen Strich, und die anderen bleiben, wo sie sind", () => {
  for (const count of COUNTS) {
    for (const waiting of [1, 2, 3]) {
      const lines = strokes(count, waiting);
      for (const [from, to, z] of lines) {
        for (const [s0, z0, s1, z1] of slips(waiting)) assert.ok(to < s0 || from > s1 || z < z0 || z > z1, `${count} mit ${waiting}`);
      }
      const free = strokes(count, 0).map(([from, , z]) => `${from} ${z}`);
      for (const [from, , z] of lines) assert.ok(free.includes(`${from} ${z}`));
    }
    assert.equal(strokes(Math.min(count, 10), 1).length, Math.min(count, 10), "bis zehn fehlt neben einem Zettel keiner");
  }
});
