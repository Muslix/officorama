import assert from "node:assert/strict";
import { test } from "node:test";

import {
  BOARD,
  DESKS,
  DOOR,
  FURNITURE,
  MEETING_SEATS,
  PLACES,
  ROOM,
  RULES,
  seating,
  SCREEN,
  SIGN,
  TASK_WALL,
  TEST_PLATES,
  WAYS,
  WINDOWS,
} from "../../src/officorama/buero/adapters/static/room/floorplan.mjs";

/** So hoch ist ein Meter nach oben auf dem Bild, in waagerechten Metern (`projection.mjs`). */
const UP = Math.sqrt(1.5);
/** So hoch ist ein Mensch, der steht, und so weit reicht er zur Seite. */
const PERSON = { height: 1.75, half: 0.2 };
/** So viel Luft braucht ein Mensch zwischen seiner Mitte und einem Möbelstück. */
const ELBOW_ROOM = 0.25;
const solid = [...FURNITURE, ...DESKS.map((desk) => ({ ...desk, kind: `Tisch ${desk.id}` }))];
const name = ([x, y]) => `${x}/${y}`;

function distance([x, y], [x0, y0, x1, y1]) {
  return Math.hypot(Math.max(x0 - x, 0, x - x1), Math.max(y0 - y, 0, y - y1));
}

function* alongWay(way) {
  for (let index = 1; index < way.length; index += 1) {
    const [a, b] = [way[index - 1], way[index]];
    const steps = Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 0.05);
    for (let step = 0; step <= steps; step += 1) {
      yield [a[0] + ((b[0] - a[0]) * step) / steps, a[1] + ((b[1] - a[1]) * step) / steps];
    }
  }
}

test("Möbel stehen im Raum und nicht ineinander", () => {
  for (const { kind, footprint: [x0, y0, x1, y1] } of solid) {
    assert.ok(x0 >= 0 && y0 >= 0 && x1 <= ROOM.width && y1 <= ROOM.depth, `${kind} ragt hinaus`);
  }
  solid.forEach((one, index) => {
    for (const other of solid.slice(index + 1)) {
      const [a, b] = [one.footprint, other.footprint];
      const apart = a[2] <= b[0] || b[2] <= a[0] || a[3] <= b[1] || b[3] <= a[1];
      assert.ok(apart, `${one.kind} steht in ${other.kind}`);
    }
  });
});

test("niemand sitzt oder steht in einem Möbelstück oder auf jemand anderem", () => {
  for (const { id, at } of PLACES) {
    for (const { kind, footprint } of solid) assert.ok(distance(at, footprint) >= 0.2, `${id} in ${kind}`);
  }
  PLACES.forEach((one, index) => {
    for (const other of PLACES.slice(index + 1)) {
      const apart = Math.hypot(one.at[0] - other.at[0], one.at[1] - other.at[1]);
      assert.ok(apart > 0.6, `${one.id} und ${other.id}`);
    }
  });
});

test("kein Weg führt durch ein Möbelstück oder aus dem Raum", () => {
  for (const way of WAYS) {
    for (const point of alongWay(way)) {
      assert.ok(point[0] >= 0 && point[1] >= 0 && point[0] <= ROOM.width && point[1] <= ROOM.depth);
      for (const { kind, footprint } of solid) {
        assert.ok(distance(point, footprint) >= ELBOW_ROOM, `${kind} steht im Weg bei ${name(point)}`);
      }
    }
  }
});

test("kein Weg führt über einen Platz, an dem jemand anderes sitzt oder steht", () => {
  for (const way of WAYS) {
    const ends = [name(way[0]), name(way.at(-1))];
    for (const { id, at } of PLACES) {
      if (ends.includes(name(at))) continue;
      for (const point of alongWay(way)) {
        assert.ok(Math.hypot(point[0] - at[0], point[1] - at[1]) > 0.5, `über ${id} bei ${name(point)}`);
      }
    }
  }
});

test("von der Tür führt ein Weg zu jedem Platz", () => {
  const next = new Map();
  const join = (a, b) => next.set(name(a), [...(next.get(name(a)) ?? []), name(b)]);
  for (const way of WAYS) {
    for (let index = 1; index < way.length; index += 1) {
      join(way[index - 1], way[index]);
      join(way[index], way[index - 1]);
    }
  }
  const door = PLACES.find(({ id }) => id === "tuer");
  const reached = new Set([name(door.at)]);
  for (const point of reached) for (const other of next.get(point) ?? []) reached.add(other);
  for (const { id, at } of PLACES) assert.ok(reached.has(name(at)), `${id} ist nicht erreichbar`);
  assert.equal(reached.size, next.size);
});

test("Tafeln, Tür und Fenster hängen an der Wand und nicht übereinander", () => {
  for (const [length, places] of [
    [ROOM.width, [SIGN, TASK_WALL, BOARD, RULES, DOOR]],
    [ROOM.depth, [...WINDOWS, SCREEN]],
  ]) {
    places.forEach(({ from, to, bottom, top }, index) => {
      assert.ok(from >= (places[index - 1]?.to ?? 0) && to > from && to <= length);
      assert.ok(bottom >= 0 && top > bottom && top <= ROOM.height);
    });
  }
});

test("die Arbeitsregeln hängen frei zwischen Brett und Tür, und nichts verdeckt sie", () => {
  const frame = 0.08;
  assert.ok(RULES.to - RULES.from >= 1.4, "breit genug für die Arbeitsregeln");
  assert.ok(RULES.from - BOARD.to >= 0.2 && DOOR.from - frame - RULES.to >= 0.2, "Abstand zu Brett und Tür");
  // Der Blick geht schräg: Was bei (x, y) steht, liegt auf dem Bild vor der Wandstelle x - y und dort um y / UP tiefer.
  const hides = ([x0, y0, x1, y1], height) => {
    for (let y = y0; y <= y1; y += 0.05) if (x0 - y < RULES.to && x1 - y > RULES.from && height - y / UP > RULES.bottom) return true;
    return false;
  };
  assert.ok(hides([14, 1.2, 14.4, 1.5], 1.8), "auch von rechts vorn");
  for (const { kind, footprint, height = 1.3 } of solid) assert.ok(!hides(footprint, height), `${kind} steht davor`);
  const { half, height } = PERSON;
  for (const { id, at: [x, y] } of PLACES) assert.ok(!hides([x - half, y - half, x + half, y + half], height), `${id} ist davor`);
});

test("das Schild jedes Testrechners hängt über ihm und nicht am Namen des Büros", () => {
  const computers = FURNITURE.filter(({ kind }) => kind === "test");
  assert.equal(TEST_PLATES.length, computers.length);
  TEST_PLATES.forEach(({ from, to, bottom, top }, index) => {
    const [x0, , x1] = computers[index].footprint;
    // Der Tisch steht vor der Wand: Auf dem Bild liegt er darum etwas links von dem, was hinter ihm hängt.
    assert.ok(from >= x0 - 0.35 && to <= x1 + 0.1, `Testrechner ${index + 1}`);
    assert.ok(top <= SIGN.bottom && top > bottom);
  });
});

test("jeder sitzt am eigenen Tisch, ohne Tisch am Besprechungstisch, danach ohne Platz", () => {
  const people = [
    { id: "a", tisch: "spiel", zustand: "arbeitet" },
    { id: "b", tisch: null, zustand: "frei" },
    { id: "c", tisch: "ein_neuer", zustand: "arbeitet" },
    { id: "d", tisch: "tester", zustand: "weg" },
    { id: "e", tisch: null, zustand: "weg" },
  ];
  assert.deepEqual([...seating(people)], [
    ["a", "spiel"],
    ["b", "besprechung_1"],
    ["c", "besprechung_2"],
    ["d", "tester"],
  ]);
  const crowd = Array.from({ length: 12 }, (_, index) => ({ id: index, tisch: null, zustand: "frei" }));
  const places = [...seating(crowd).values()];
  const before = seating(crowd);
  const left = seating(crowd.slice(1), before);
  assert.equal(left.get(5), before.get(5), "wer schon sitzt, rückt nicht auf");
  assert.equal(left.get(10), before.get(0), "wer noch stand, bekommt den freien Hocker");
  assert.equal(new Set(places.slice(0, MEETING_SEATS.length)).size, 10);
  assert.deepEqual(places.slice(MEETING_SEATS.length), [null, null]);
});
