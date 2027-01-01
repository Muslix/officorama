import assert from "node:assert/strict";
import { test } from "node:test";

import { alongside, clock, mayMove, stands, stepped } from "../../src/officorama/buero/adapters/static/film.mjs";

test("ein GIF oder WebP kann sich bewegen, ein PNG nur, wenn der Eintrag ein Film ist", () => {
  const moving = (art) => ["a.gif", "b.WEBP", "c.png", "gif.svg"].map((name) => mayMove({ name }, { art }));
  assert.deepEqual(moving("bild"), [true, true, false, false]);
  assert.deepEqual(moving("film"), [true, true, true, false]);
});

test("die Zeit steht auf die Zehntelsekunde da", () => {
  assert.deepEqual([0, 3.45, 0.3, 59.99, 61, -1].map(clock), ["0:00,0", "0:03,4", "0:00,3", "0:59,9", "1:01,0", "0:00,0"]);
});

test("ein Schritt landet in der Mitte des nächsten Bildes", () => {
  const near = (value, wanted) => assert.ok(Math.abs(value - wanted) < 1e-9, `${value} statt ${wanted}`);
  near(stepped(0, 1, 0.1, 2), 0.15);
  near(stepped(0.15, 1, 0.1, 2), 0.25);
  near(stepped(0.25, -1, 0.1, 2), 0.15);
  // Knapp unter der Grenze steht wegen der Rundung schon das nächste Bild da.
  near(stepped(0.29999, 1, 0.1, 2), 0.45);
});

test("nach dem letzten Bild kommt das erste und vor dem ersten das letzte", () => {
  assert.ok(Math.abs(stepped(1.95, 1, 0.1, 2) - 0.05) < 1e-9);
  assert.ok(Math.abs(stepped(0, -1, 0.1, 2) - 1.95) < 1e-9);
  assert.ok(Math.abs(stepped(0, -26, 1 / 12, 2) - 22.5 / 12) < 1e-9, "öfter gedrückt, als er Bilder hat");
  assert.equal(stepped(0, 1, 5, 2), 2, "ein Film aus einem einzigen Bild");
});

test("ein GIF ohne Zeiten läuft wie in jedem Browser mit zehn Bildern je Sekunde", () => {
  assert.deepEqual([40_000, 0, 10_000, null].map(stands), [0.04, 0.1, 0.1, 0.1]);
});

test("der Film von früher läuft mit, solange er reicht", () => {
  const now = (at, playing) => ({ at, playing });
  const before = (at, length = 2) => ({ at, length });
  assert.deepEqual(alongside(now(1, true), before(1.05)), { playing: true, seek: null }, "beim Laufen darf er ein wenig daneben liegen");
  assert.deepEqual(alongside(now(1, true), before(0.5)), { playing: true, seek: 1 });
  assert.deepEqual(alongside(now(1, false), before(1.05)), { playing: false, seek: 1 }, "angehalten muss es stimmen");
  assert.deepEqual(alongside(now(3, true), before(1.5)), { playing: false, seek: 2 }, "er ist kürzer und wartet am Ende");
  assert.deepEqual(alongside(now(3, true), before(2)), { playing: false, seek: null });
});
