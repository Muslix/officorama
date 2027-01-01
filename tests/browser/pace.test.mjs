import assert from "node:assert/strict";
import { test } from "node:test";

import { Crew } from "../../src/officorama/buero/adapters/static/room/crew.mjs";
import { MISSED, pace, STEP } from "../../src/officorama/buero/adapters/static/room/pace.mjs";
import { placeOf } from "../../src/officorama/buero/adapters/static/room/paths.mjs";

const near = (value, expected) => assert.ok(Math.abs(value - expected) < 1e-9, `${value} statt ${expected}`);

test("ein Bild nach dem anderen geht genau so weit, wie Zeit vergangen ist", () => {
  assert.deepEqual(pace(null, 5000, true), { passed: 0, jump: false, step: 0 });
  near(pace(1000, 1016, true).step, 0.016);
  near(pace(1000, 1000 + STEP * 1000, true).step, STEP);
});

test("stockt der Rechner kurz, geht niemand schneller als sonst", () => {
  for (const missing of [60, 200, 999, MISSED * 1000]) {
    const { jump, step } = pace(1000, 1000 + missing, true);
    assert.equal(jump, false);
    near(step, STEP);
  }
});

test("ohne Bewegung ist jedes Bild gleich am Ziel, auch das erste", () => {
  for (const last of [null, 1000]) assert.deepEqual([pace(last, 1016, false).jump, pace(last, 1016, false).step], [true, 0]);
});

test("nach einem verdeckten Fenster sitzt jeder am Ziel, kein Weg wird nachgeholt", () => {
  const NOW = "2026-12-28T15:00:00+01:00";
  const office = (...tische) => ({ godot: [], personen: tische.map((tisch) => ({ id: tisch, tisch, zustand: "arbeitet", taetigkeit: "schreibt", seit: NOW })) });
  for (const hidden of [MISSED * 1000 + 1, 60_000, 8 * 3600_000]) {
    const crew = new Crew();
    crew.show(office("spiel"), NOW);
    crew.show(office("spiel", "leitung"), NOW);
    // Eine Sekunde lang kommt die Leitung herein, dann verschwindet das Fenster.
    let last = null;
    let time = 0;
    const draw = () => {
      const { jump, step } = pace(last, time, true);
      last = time;
      if (jump) crew.settle();
      else crew.step(step);
    };
    for (; time < 1000; time += 16) draw();
    assert.equal(crew.members.get("leitung").state, "walking");
    const before = crew.now;
    time += hidden;
    draw();
    const { state, place } = crew.members.get("leitung");
    assert.deepEqual([state, place], ["here", "leitung"]);
    assert.deepEqual(crew.position(crew.members.get("leitung")), placeOf("leitung").at);
    assert.equal(crew.now, before, "die Uhr des Büros springt nicht");
  }
});
