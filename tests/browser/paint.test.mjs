import assert from "node:assert/strict";
import { test } from "node:test";

import { MOODS } from "../../src/officorama/buero/adapters/static/room/colours.mjs";
import { boxArea, changes, merged, Paint } from "../../src/officorama/buero/adapters/static/room/paint.mjs";
import { project } from "../../src/officorama/buero/adapters/static/room/projection.mjs";
import { viewOf } from "../../src/officorama/buero/adapters/static/room/scene.mjs";

const layer = (key, ...area) => ({ key, area });

test("Rechtecke, die sich berühren, werden eines, auch über drei Ecken", () => {
  assert.deepEqual(merged([[0, 0, 10, 10], [20, 0, 30, 10]]), [[0, 0, 10, 10], [20, 0, 30, 10]]);
  assert.deepEqual(merged([[0, 0, 10, 10], [20, 0, 30, 10], [5, 5, 25, 6]]), [[0, 0, 30, 10]]);
  assert.deepEqual(merged([]), []);
});

test("neu gezeichnet wird, wo etwas dazukommt, sich ändert oder verschwindet, sonst nichts", () => {
  const before = new Map([["still", layer("a", 0, 0, 5, 5)], ["geht", layer("1", 10, 10, 12, 12)], ["fort", layer("x", 50, 50, 52, 52)]]);
  assert.deepEqual(changes(before, before), []);
  const after = new Map([["still", layer("a", 0, 0, 5, 5)], ["geht", layer("2", 11, 10, 13, 12)], ["neu", layer("n", 80, 80, 90, 90)]]);
  assert.deepEqual(changes(before, after), [[10, 10, 13, 12], [80, 80, 90, 90], [50, 50, 52, 52]]);
});

test("die Fläche eines Quaders umschließt alle seine Ecken", () => {
  const view = viewOf(1920, 998);
  const box = [2, 3, 0, 4, 5, 1.5];
  const [x0, y0, x1, y1] = boxArea(view, box, 0);
  for (const x of [2, 4]) for (const y of [3, 5]) for (const z of [0, 1.5]) {
    const [column, row] = project(view, x, y, z);
    assert.ok(column >= x0 - 1e-9 && column <= x1 + 1e-9 && row >= y0 - 1e-9 && row <= y1 + 1e-9);
  }
});

function fake(width, height) {
  const calls = [];
  const context = new Proxy({}, { get: (_, name) => (...values) => void calls.push([name, ...values]), set: () => true });
  return { width, height, calls, getContext: () => context };
}

test("was still steht, wird einmal gezeichnet und danach nur noch hingelegt", () => {
  const canvas = fake(800, 600);
  const paint = new Paint(canvas, fake);
  const drawn = { still: 0, geht: 0, hinten: 0 };
  const thing = (id, key, x) => ({ box: [x, 1, 0, x + 1, 2, 1], light: 0, layers: [{ id, key, draw: () => void (drawn[id] += 1) }] });
  const show = (step, mood = MOODS.light) => paint.show({
    view: viewOf(800, 600), mood, ratio: [1, 1],
    background: { key: "leer", draw: () => void (drawn.hinten += 1) },
    things: [thing("still", "", 1), thing("geht", `${step}`, 1.5)],
  });
  assert.equal(show(0), 1);
  const once = { ...drawn };
  assert.deepEqual(once, { still: 1, geht: 1, hinten: 1 });
  for (let step = 1; step <= 10; step += 1) assert.equal(show(step), 1);
  // Einmal für das ganze Bild, einmal für das fertige Bild, das seitdem wiederkommt
  assert.equal(drawn.still, 2);
  assert.equal(drawn.geht, 11);
  assert.equal(drawn.hinten, 1);
  const before = canvas.calls.length;
  assert.equal(show(10), 0);
  assert.equal(canvas.calls.length, before, "ohne Änderung bleibt der Canvas unberührt");
  // Am Abend ist alles anders.
  show(10, MOODS.dark);
  assert.equal(drawn.hinten, 2);
});

test("ein fertiges Bild liegt immer dort, wo es entstanden ist, auch wenn sein Ding wächst oder schrumpft", () => {
  const canvas = fake(800, 600);
  const paint = new Paint(canvas, fake);
  // Wer sich auf einen Stuhl setzt, macht das Ding höher. Der Stuhl selbst bleibt, wie er ist.
  const show = (step, height) => paint.show({
    view: viewOf(800, 600), mood: MOODS.light, ratio: [1, 1],
    background: { key: "leer", draw() {} },
    things: [{ box: [4, 4, 0, 5, 5, height], light: 0, layers: [{ id: "stuhl", key: "", draw() {} }, { id: "person", key: `${step}`, area: [300, 100, 500, 400], draw() {} }] }],
  });
  for (const [step, height] of [1, 1, 1.45, 1.45, 1, 1, 1.45].entries()) show(step, height);
  const laid = canvas.calls.filter(([name, image, ...rest]) => name === "drawImage" && rest.length === 2 && image.calls);
  assert.ok(laid.length >= 5, `${laid.length} Mal hingelegt`);
  for (const [, image, x, y] of laid) {
    const [, , , , , left, top] = image.calls.find(([name]) => name === "setTransform");
    assert.deepEqual([x, y], [-left, -top]);
  }
});
