import assert from "node:assert/strict";
import { test } from "node:test";

import { remembered } from "../../src/officorama/buero/adapters/static/choice.mjs";

function storage(saved = {}) {
  return { getItem: (key) => saved[key] ?? null, setItem: (key, value) => void (saved[key] = value), saved };
}
const motion = (box) => remembered({ storage: () => box, key: "bewegung", choices: ["an", "aus"] });

test("ohne eigene Wahl gilt die erste Möglichkeit, eine gespeicherte geht vor", () => {
  assert.equal(motion(storage()).value, "an");
  assert.equal(motion(storage({ bewegung: "aus" })).value, "aus");
  assert.equal(motion(storage({ bewegung: "vielleicht" })).value, "an");
});

test("eine Wahl bleibt gespeichert", () => {
  const box = storage();
  const choice = motion(box);
  choice.set("aus");
  assert.equal(choice.value, "aus");
  assert.equal(motion(box).value, "aus");
});

test("blockiert der Browser den Speicher, gilt die Wahl bis zum Neuladen", () => {
  const choice = remembered({
    storage: () => {
      throw new Error("gesperrt");
    },
    key: "bewegung",
    choices: ["an", "aus"],
  });
  assert.equal(choice.value, "an");
  choice.set("aus");
  assert.equal(choice.value, "aus");
});

test("ohne feste Möglichkeiten gilt, was gespeichert ist, am Anfang nichts", () => {
  const office = (box) => remembered({ storage: () => box, key: "buero" });
  assert.equal(office(storage()).value, null);
  assert.equal(office(storage({ buero: "a1b2" })).value, "a1b2");
});
