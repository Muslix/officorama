import assert from "node:assert/strict";
import { test } from "node:test";

import { followTheme, themeFor } from "../../src/officorama/buero/adapters/static/theme.mjs";

class System extends EventTarget {
  matches = false;
  turn(dark) {
    this.matches = dark;
    this.dispatchEvent(new Event("change"));
  }
}

function setUp(first = "system") {
  const system = new System();
  const seen = [];
  const choose = followTheme(system, first, (...change) => seen.push(change));
  return { system, seen, choose };
}

test("ohne Wahl gilt das System, auch wenn es sich ändert", () => {
  const { system, seen } = setUp();
  system.turn(true);
  assert.deepEqual(seen, [["light", "system"], ["dark", "system"]]);
});

test("eine Wahl gilt sofort und geht vor", () => {
  const { system, seen, choose } = setUp();
  choose("dunkel");
  system.turn(true);
  system.turn(false);
  assert.deepEqual(seen.at(-1), ["dark", "dunkel"]);
  assert.deepEqual(setUp("hell").seen, [["light", "hell"]]);
});

test("Unbekanntes gilt als System", () => {
  assert.equal(themeFor("lila", true), "dark");
  assert.equal(themeFor("system", false), "light");
});
