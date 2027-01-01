import assert from "node:assert/strict";
import { test } from "node:test";

import { outline, spread } from "../../src/officorama/buero/adapters/static/room/labels.mjs";

const field = { width: 1280, height: 640 };
const label = (x, y, width = 120, height = 36) => ({ x, y, width, height });

function check(labels, places, within = field) {
  places.forEach(({ left, top }, index) => {
    const { width, height } = labels[index];
    assert.ok(left >= 0 && top >= 0 && left + width <= within.width && top + height <= within.height);
    places.slice(index + 1).forEach((other, offset) => {
      const { width: wide, height: high } = labels[index + 1 + offset];
      const apart = left + width <= other.left || other.left + wide <= left || top + height <= other.top || other.top + high <= top;
      assert.ok(apart, `Schild ${index} verdeckt ${index + 1 + offset}`);
    });
  });
}

test("ein Schild mit Platz bleibt genau über seinem Anker", () => {
  assert.deepEqual(spread([label(300, 200)], field), [{ left: 240, top: 164 }]);
  assert.deepEqual(spread([], field), []);
});

test("am Rand rückt ein Schild nach innen", () => {
  const labels = [label(5, 10), label(1279, 639), label(5, 639)];
  check(labels, spread(labels, field));
});

test("Schilder am selben Punkt weichen einander aus", () => {
  const labels = [label(600, 300), label(600, 300), label(610, 305), label(640, 310)];
  check(labels, spread(labels, field));
});

test("einem festen Schild weichen die anderen, es selbst bleibt", () => {
  const firm = { ...label(600, 300, 240, 80), firm: true };
  const labels = [label(560, 250), firm, label(700, 300)];
  const places = spread(labels, field);
  check(labels, places);
  assert.deepEqual(places[1], { left: 480, top: 220 });
});

test("eine frei gehaltene Stelle bleibt frei, nur ein festes Schild darf darüber", () => {
  const face = { left: 590, top: 303, width: 20, height: 25 };
  const firm = { ...label(600, 310, 240, 80), firm: true };
  const labels = [label(540, 350), firm];
  const [before] = spread(labels, field);
  assert.ok(before.left + 120 > face.left && before.top < face.top + face.height, "ohne sie läge das Schild darüber");
  const places = spread(labels, field, [face]);
  check(labels, places);
  assert.ok(places[0].left + 120 <= face.left);
  assert.deepEqual(places[1], { left: 480, top: 230 });
});

test("bleibt sonst kein Platz, liegt ein Schild auch auf einer frei gehaltenen Stelle", () => {
  const small = { width: 126, height: 42 };
  assert.deepEqual(spread([label(63, 39)], small, [{ left: 0, top: 0, ...small }]), [{ left: 3, top: 3 }]);
});

test("Schild und Blase brauchen zusammen Platz, auch wenn die Blase zur Seite gerückt ist", () => {
  const [tag, bubble] = [{ width: 100, height: 36 }, { width: 240, height: 45 }];
  const over = (side, shift) => outline([tag, bubble], { x: 600, y: 300, side }, shift);
  assert.deepEqual(outline([tag], { x: 600, y: 300, side: 0.5 }), { x: 650, y: 300, ...tag, indent: 0 });
  assert.deepEqual(over(0), { x: 600, y: 300, width: 240, height: 90, indent: 0 });
  assert.deepEqual(over(-0.5), { x: 480, y: 300, width: 240, height: 90, indent: 0 });
  // Ganz nach links: Das Schild steht rechts über, und was vorher links begann, beginnt jetzt 124 weiter rechts.
  assert.deepEqual(over(0, -124), { x: 503, y: 300, width: 294, height: 90, indent: 124 });
  assert.deepEqual(over(0, 124), { x: 697, y: 300, width: 294, height: 90, indent: -70 });
});

test("reicht der Platz daneben nicht, rückt auch das feste", () => {
  const labels = [label(60, 60), { ...label(60, 60, 120, 60), firm: true }, { ...label(70, 90), firm: true }];
  check(labels, spread(labels, field));
});

test("auch zufällig verteilte Schilder überdecken sich nicht", () => {
  let seed = 7;
  const random = () => {
    seed = (seed * 16807) % 2147483647;
    return seed / 2147483647;
  };
  for (let round = 0; round < 300; round += 1) {
    const labels = Array.from({ length: 9 }, () => label(random() * 1280, random() * 640, 70 + random() * 100, 36));
    check(labels, spread(labels, field));
    labels[0].firm = true;
    check(labels, spread(labels, field));
  }
});

test("im kleinsten Fenster verdeckt auch neben einer Frage kein Schild ein anderes", () => {
  // Gemessen in der Vorführung bei 1280 × 560: sechs Menschen, einer mit einer Frage, drei leere Tische, ein Nutzer am Testrechner.
  const small = { width: 1280, height: 406 };
  const labels = [
    label(533.4, 101.8, 65, 38), label(542.5, 30.8, 118, 38), { ...label(618.2, 148.6, 263, 97), firm: true }, label(579.1, 149.7, 118, 38), label(637.8, 182.3, 118, 52),
    label(518.2, 183.3, 118, 38), label(468.2, 149.1, 28, 28), label(576.9, 227.4, 28, 28), label(666.1, 271.9, 28, 28), label(595.4, 139.1, 48, 21),
  ];
  const faces = [{ left: 694.4, top: 148.6, width: 8.7, height: 10.9 }, { left: 591.9, top: 139.1, width: 7, height: 8.7 }];
  check(labels, spread(labels, small, faces), small);
});
