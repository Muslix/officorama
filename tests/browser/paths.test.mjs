import assert from "node:assert/strict";
import { test } from "node:test";

import { DESKS, FURNITURE, PLACES, ROOM } from "../../src/officorama/buero/adapters/static/room/floorplan.mjs";
import {
  feetAt,
  goneAfter,
  headingAt,
  LONGEST_WALK,
  OUTSIDE,
  placeOf,
  pointAt,
  RISE,
  trackBetween,
  trackFrom,
} from "../../src/officorama/buero/adapters/static/room/paths.mjs";

const solid = [...FURNITURE, ...DESKS.map((desk) => ({ ...desk, kind: `Tisch ${desk.id}` }))];
const ids = [...PLACES.map(({ id }) => id), OUTSIDE];
const pairs = ids.flatMap((from) => ids.filter((to) => to !== from).map((to) => [from, to]));
const apart = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

function space([x, y], [x0, y0, x1, y1]) {
  return Math.hypot(Math.max(x0 - x, 0, x - x1), Math.max(y0 - y, 0, y - y1));
}

/** Aufstehen, Gehen und Hinsetzen zusammen. */
function whole(from, to, { duration }) {
  return duration + [from, to].filter((id) => placeOf(id).pose === "sit").length * RISE;
}

test("von jedem Platz führt ein Weg zu jedem anderen, in höchstens vier Sekunden", () => {
  assert.equal(LONGEST_WALK, 4);
  for (const [from, to] of pairs) {
    const track = trackBetween(from, to);
    for (const [id, end] of [[from, track.points[0]], [to, track.points.at(-1)]]) {
      const beside = apart(end, placeOf(id).at);
      assert.ok(placeOf(id).pose === "sit" ? beside < 0.5 : beside < 0.01, `${from} → ${to}: ${beside} neben ${id}`);
    }
    assert.ok(whole(from, to, track) <= 4 + 1e-9, `${from} → ${to} dauert ${whole(from, to, track)} s`);
  }
});

test("niemand geht durch ein Möbelstück, eine Wand oder jemanden, der sitzt, auf welcher Seite des Gangs auch immer", () => {
  const seats = PLACES.filter(({ pose }) => pose === "sit");
  const worst = { space: Infinity };
  const check = (space, limit, where) => {
    if (space - limit < worst.space) Object.assign(worst, { space: space - limit, where });
  };
  for (const [from, to] of pairs) {
    const others = seats.filter(({ id }) => id !== from && id !== to);
    for (const side of [1, 0, -1]) {
      for (const point of trackBetween(from, to, side).points) {
        for (const { kind, footprint } of solid) check(space(point, footprint), 0.24, [from, to, side, kind, point]);
        for (const { id, at } of others) check(apart(point, at), 0.4, [from, to, side, id, point]);
        check(Math.min(point[0], ROOM.width - point[0], ROOM.depth - point[1]), 0.2, [from, to, side, "Wand", point]);
        // Durch die hintere Wand geht es nur in der Tür.
        if (point[1] < 0.3) check(0.3, Math.abs(point[0] - placeOf("tuer").at[0]), [from, to, side, "neben der Tür", point]);
      }
    }
  }
  assert.ok(worst.space >= 0, JSON.stringify(worst));
});

test("wer geht, hält sich rechts: Zwei, die einander entgegenkommen, haben Platz", () => {
  const there = trackBetween("test_2", "tuer");
  const back = trackBetween("tuer", "test_2");
  const closest = Math.min(...there.points.slice(40, -40).map((a) => Math.min(...back.points.map((b) => apart(a, b)))));
  assert.ok(closest > 0.42, `${closest} m`);
});

test("auf einer Bahn gibt es keinen Sprung und keine scharfe Ecke", () => {
  for (const [from, to] of pairs) {
    const track = trackBetween(from, to);
    for (let gone = 0; gone < track.length; gone += 0.05) {
      assert.ok(apart(pointAt(track, gone), pointAt(track, gone + 0.05)) < 0.06);
      const [a, b] = [headingAt(track, gone), headingAt(track, gone + 0.05)];
      assert.ok(a[0] * b[0] + a[1] * b[1] > 0.8, `${from} → ${to}: Knick bei ${gone}`);
    }
  }
});

test("gegangen wird gleichmäßig, mit kurzem Anlauf und Auslauf", () => {
  const track = trackBetween("leitung", "besprechung_7");
  const speed = (time) => (goneAfter(track, time + 0.01) - goneAfter(track, time - 0.01)) / 0.02;
  assert.equal(goneAfter(track, -1), 0);
  assert.ok(Math.abs(goneAfter(track, track.duration + 1) - track.length) < 1e-9);
  const middle = speed(track.duration / 2);
  assert.ok(Math.abs(speed(0.5) - middle) < 1e-6 && Math.abs(speed(track.duration - 0.5) - middle) < 1e-6);
  assert.ok(speed(0.05) < middle / 2 && speed(track.duration - 0.05) < middle / 2);
});

test("ein Fuß, der steht, rutscht nicht, und beide erreichen das Ziel", () => {
  for (const [from, to] of [["spiel", "test_1"], ["leitung", OUTSIDE], ["test_1", "test_2"], ["kaffee_1", "kaffee_4"]]) {
    const track = trackBetween(from, to);
    let before = feetAt(track, 0);
    let steps = 0;
    for (let gone = 0.01; gone <= track.length; gone += 0.01) {
      const feet = feetAt(track, gone);
      feet.forEach((foot, index) => {
        if (foot.planted && before[index].planted) assert.ok(apart(foot.at, before[index].at) < 1e-9, `${from} → ${to} bei ${gone}`);
        if (before[index].planted && !foot.planted) steps += 1;
        // Weiter als ein Bein reicht, steht kein Fuß vom Körper weg.
        if (foot.planted) assert.ok(apart(foot.at, pointAt(track, gone)) < 0.36, `${from} → ${to}: Fuß ${apart(foot.at, pointAt(track, gone))} m weg`);
      });
      before = feet;
    }
    assert.ok(steps >= track.steps, `${steps} von ${track.steps} Schritten`);
    for (const foot of feetAt(track, track.length)) assert.ok(foot.planted && apart(foot.at, track.points.at(-1)) < 0.1);
  }
});

test("wer es sich unterwegs anders überlegt, geht von dort weiter, wo er ist", () => {
  const old = trackBetween("leitung", OUTSIDE);
  for (const share of [0.05, 0.3, 0.6, 0.9, 1]) {
    for (const goal of ["leitung", "kaffee_2", OUTSIDE]) {
      const gone = old.length * share;
      const track = trackFrom(old, gone, goal);
      assert.ok(apart(track.points[0], pointAt(old, gone)) < 1e-9);
      assert.ok(track.duration <= 4);
      for (const point of track.points) for (const { kind, footprint } of solid) assert.ok(space(point, footprint) >= 0.24, `${goal}: ${kind}`);
      // Kein Umweg: höchstens so weit wie zurück an den Anfang und von dort zum Ziel
      const around = goal === "leitung" ? 0 : trackBetween("leitung", goal).length;
      assert.ok(track.length <= gone + around + 1.2, `${goal}: ${track.length} m`);
    }
  }
});
