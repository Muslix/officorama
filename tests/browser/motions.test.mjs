import assert from "node:assert/strict";
import { test } from "node:test";

import { Crew } from "../../src/officorama/buero/adapters/static/room/crew.mjs";
import { joint } from "../../src/officorama/buero/adapters/static/room/figure.mjs";
import { BOARD, GUEST_PLACE } from "../../src/officorama/buero/adapters/static/room/floorplan.mjs";
import { between, blinks, chance, poseOf, SITTING, STANDING } from "../../src/officorama/buero/adapters/static/room/motions.mjs";
import { placeOf } from "../../src/officorama/buero/adapters/static/room/paths.mjs";

const AT_DESK = ["schreibt", "liest", "testet", "rendert", "denkt", "fasst_zusammen", "meldet", "haelt", "ruht", "packt", "hoert_zu"];
const AT_TABLE = [...AT_DESK, "spricht", "verneint"];
const STANDING_UP = ["testet", "rendert", "kaffee", "meldet", "hoert_zu"];
const AS_GUEST = ["ruht", "meldet", "spricht", "legt_hin"];
const AT_BOARD = ["ruht", "meldet", "haengt_auf"];
const at = (act, place, id = "a", towards = null) => (time) =>
  poseOf({ id, state: "here", place, act, towards, began: 0, since: 0, before: null, bag: false }, time);
const seconds = (from, to, step = 1 / 60) => Array.from({ length: Math.round((to - from) / step) }, (_, i) => from + i * step);
const numbers = ({ at: spot, facing, hip, lean, sway, turn, nod, feet, hands }) => [spot, facing, hip, lean, sway, turn, nod, feet, hands].flat(2);
/** Wie weit sich die Hände in einer Zeitspanne insgesamt bewegen, je Sekunde. */
function busy(pose, from = 0, to = 20) {
  let sum = 0;
  let before = pose(from).hands.flat();
  for (const time of seconds(from, to)) {
    const now = pose(time).hands.flat();
    sum += now.reduce((all, value, i) => all + Math.abs(value - before[i]), 0);
    before = now;
  }
  return sum / (to - from);
}

test("jede Tätigkeit geht am Tisch, am Hocker und im Stehen, immer mit ganzen Zahlen in jedem Gelenk", () => {
  for (const [place, acts, hip] of [
    ["leitung", AT_DESK, SITTING], ["spiel", AT_DESK, SITTING], ["besprechung_1", AT_TABLE, SITTING], ["besprechung_8", AT_TABLE, SITTING],
    ["test_1", STANDING_UP, STANDING], ["render", STANDING_UP, STANDING], ["kaffee_2", STANDING_UP, STANDING],
    ["besuch_spiel", AS_GUEST, STANDING], ["besuch_tisch_1", AS_GUEST, STANDING], ["besuch_kaffee", AS_GUEST, STANDING],
    ["brett", AT_BOARD, STANDING],
  ]) {
    for (const act of acts) {
      for (const time of seconds(0, 30, 0.13)) {
        const pose = at(act, place)(time);
        assert.ok(numbers(pose).every(Number.isFinite), `${act} an ${place} bei ${time}`);
        assert.equal(pose.hip, hip);
        assert.ok(pose.hands.every(([f, s, z]) => Math.hypot(f, s) < 0.6 && z > 0.45 && z < 1.9), `${act} an ${place}: ${pose.hands}`);
      }
    }
  }
});

test("jede Tätigkeit hat eine eigene Haltung: Im Mittel unterscheiden sich Hände, Rücken oder Gehaltenes", () => {
  const mean = (act) => {
    const poses = seconds(0, 12, 0.1).map(at(act, "spiel"));
    const all = poses.map(({ hands, lean, nod }) => [...hands.flat(), lean, nod]);
    return { body: all[0].map((_, i) => all.reduce((sum, row) => sum + row[i], 0) / all.length), prop: poses[60].prop?.kind ?? "nichts" };
  };
  const found = [...AT_DESK, "spricht", "legt_hin", "haengt_auf"].map((act) => [act, mean(act)]);
  found.forEach(([one, a], index) => {
    for (const [two, b] of found.slice(index + 1)) {
      const apart = Math.hypot(...a.body.map((value, i) => value - b.body[i]));
      assert.ok(apart > 0.1 || a.prop !== b.prop, `${one} und ${two}: ${apart}`);
    }
  });
});

test("was wichtig ist, bewegt sich am meisten, wer nichts tut, sitzt still", () => {
  assert.equal(busy(at("ruht", "spiel")), 0);
  assert.equal(busy(at("haelt", "spiel")), 0);
  for (const act of ["schreibt", "liest", "testet", "fasst_zusammen", "meldet"]) assert.ok(busy(at(act, "spiel")) > 0.25, act);
  const highest = Math.max(...at("meldet", "spiel")(1).hands.map(([, , z]) => z));
  assert.ok(highest > 1.45, "die Hand ist über dem Kopf");
});

test("zwei tippen nie im Takt, und zwischendurch macht jeder Pause", () => {
  const down = (id) => seconds(0, 60).map((time) => at("schreibt", "spiel", id)(time).hands[0][2] < 0.79);
  const [a, b] = [down("a"), down("b")];
  const same = a.filter((value, i) => value === b[i]).length / a.length;
  assert.ok(same > 0.3 && same < 0.7, `${same}`);
  let [rest, longest] = [0, 0];
  for (const value of a) longest = Math.max(longest, (rest = value ? rest + 1 : 0));
  assert.ok(longest > 50, "länger als 0,8 Sekunden ohne Anschlag");
});

test("der Papierstapel wird beim Zusammenfassen kleiner und bleibt klein", () => {
  const heights = [0, 5, 10, 14, 60].map((time) => at("fasst_zusammen", "spiel")(time).prop.left);
  assert.ok(heights[0] > heights[1] && heights[1] > heights[2] && heights[2] > heights[3]);
  assert.ok(heights[3] < heights[0] / 3);
  assert.equal(heights[3], heights[4]);
});

test("geblinzelt wird kurz und unregelmäßig, bei der Arbeit seltener", () => {
  const starts = (busyNow, seed) => {
    const found = [];
    let shut = false;
    let length = 0;
    for (const time of seconds(0, 900, 0.01)) {
      const now = blinks(time, seed, busyNow);
      if (now && !shut) found.push(time);
      length = now ? length + 0.01 : 0;
      assert.ok(length < 0.2, "die Augen bleiben zu");
      shut = now;
    }
    return found;
  };
  const [idle, working] = [starts(false, 42), starts(true, 42)];
  assert.ok(working.length < idle.length * 0.9 && working.length > 100);
  const gaps = working.slice(1).map((time, i) => time - working[i]).sort((a, b) => a - b);
  assert.ok(gaps[0] < 0.5 && gaps[gaps.length >> 1] < 5 && gaps.at(-1) > 9, `${gaps[0]} ${gaps[gaps.length >> 1]} ${gaps.at(-1)}`);
  assert.notDeepEqual(starts(false, 42).slice(0, 5), starts(false, 43).slice(0, 5));
});

test("fester Zufall liegt gleichmäßig zwischen 0 und 1", () => {
  const values = Array.from({ length: 2000 }, (_, i) => chance(5, i));
  assert.ok(values.every((value) => value >= 0 && value < 1));
  assert.ok(Math.abs(values.reduce((sum, value) => sum + value) / 2000 - 0.5) < 0.03);
  assert.equal(chance(5, 9), chance(5, 9));
});

test("zwischen zwei Haltungen dreht sich der Körper auf dem kürzeren Weg", () => {
  const facing = (angle) => ({ ...at("ruht", "spiel")(0), facing: [Math.cos(angle), Math.sin(angle)] });
  const half = between(facing(3), facing(-3), 0.5).facing;
  assert.ok(half[0] < -0.99, `${half}`);
  assert.deepEqual(between(facing(1), facing(2), 0).facing.map((v) => v.toFixed(6)), facing(1).facing.map((v) => v.toFixed(6)));
});

test("Ellbogen und Knie halten die Länge der Knochen, auch wenn das Ziel zu weit weg ist", () => {
  const length = (a, b) => Math.hypot(...a.map((value, i) => value - b[i]));
  for (const goal of [[0.3, 0, 0], [0.1, 0.1, 0.1], [2, 1, 0], [0.01, 0, 0]]) {
    const { bend, end } = joint([0, 0, 0], goal, [0.24, 0.25], [0, 0, -1]);
    assert.ok(Math.abs(length([0, 0, 0], bend) - 0.24) < 1e-6, `${goal}`);
    assert.ok(length(bend, end) < 0.2501);
    if (length(goal, [0, 0, 0]) < 0.49) assert.ok(length(end, goal) < 1e-9);
  }
});

test("Aufstehen, Gehen, Hinsetzen und jeder Wechsel gehen ohne Sprung ineinander über", () => {
  const now = "2026-12-28T15:00:00+01:00";
  const crew = new Crew();
  const person = { id: "a", tisch: "spiel", zustand: "arbeitet", taetigkeit: "denkt", seit: now };
  const godot = [{ platz: 1, person: null }];
  const show = (values, tester = null) => {
    godot[0].person = tester;
    crew.show({ personen: [{ ...person, ...values }], godot }, now);
  };
  show({});
  const script = [
    [2, () => show({ taetigkeit: "schreibt" })], [4, () => show({}, "a")], [9, () => show({ zustand: "wartet_auf_dich" })],
    [14, () => show({ taetigkeit: "liest" })], [16, () => show({ zustand: "hold" })], [18, () => show({ zustand: "frei" })], [20, () => show({ zustand: "weg" })],
  ];
  let before = null;
  for (const time of seconds(0, 26)) {
    while (script.length && script[0][0] <= time) script.shift()[1]();
    crew.step(1 / 60);
    const member = crew.members.get("a");
    if (!member) break;
    const pose = crew.pose(member);
    if (before) {
      // Wer eilt, hat vier Meter je Sekunde; sein freier Fuß ist gut doppelt so schnell.
      for (const [part, most] of [["hands", 0.13], ["feet", 0.18]]) {
        pose[part].forEach((point, i) => {
          const jump = Math.hypot(...point.map((value, axis) => value - before[part][i][axis]));
          assert.ok(jump < most, `${time}: ${part} ${i} springt ${jump} (${member.state}, ${member.act})`);
        });
      }
      assert.ok(Math.abs(pose.hip - before.hip) < 0.04, `${time}: Hüfte springt`);
      assert.ok(Math.hypot(pose.facing[0] - before.facing[0], pose.facing[1] - before.facing[1]) < 0.4, `${time}: dreht sich ruckartig`);
    }
    before = pose;
  }
  assert.equal(crew.members.size, 0);
});

test("wer spricht und wer zuhört, schauen einander an, so weit ein Hals das kann", () => {
  // Wohin das Gesicht zeigt, und wohin es zeigen müsste, als Winkel im Raum.
  const angle = ([x, y]) => Math.atan2(y, x);
  for (const [guest, host] of [...GUEST_PLACE].map(([host, guest]) => [guest, host])) {
    for (const [act, here, there] of [["spricht", guest, host], ["hoert_zu", host, guest]]) {
      const pose = at(act, here, "a", there)(3);
      const [from, to] = [here, there].map((place) => placeOf(place).at);
      const wanted = angle([to[0] - from[0], to[1] - from[1]]) - angle(pose.facing);
      const missing = Math.atan2(Math.sin(wanted - pose.turn), Math.cos(wanted - pose.turn));
      assert.ok(Math.abs(missing) < 0.5, `${act} an ${here}: ${missing}`);
      assert.ok(Math.abs(pose.turn) < 1.35, `${act} an ${here} dreht den Kopf zu weit: ${pose.turn}`);
    }
  }
});

test("einen Zettel hat man in der Hand, bis er liegt", () => {
  const laying = at("legt_hin", "besuch_spiel");
  assert.equal(laying(0.3).prop.kind, "note");
  assert.equal(laying(1).prop, null);
  assert.ok(laying(0.7).lean > laying(0).lean + 0.2, "beugt sich über den Tisch");
});

test("einen Zettel fürs Brett hält man hoch, bis er hängt", () => {
  const hanging = at("haengt_auf", "brett");
  assert.equal(hanging(0.5).prop.kind, "sheet");
  assert.equal(hanging(1).prop, null);
  const height = (time) => Math.min(...hanging(time).hands.map(([, , z]) => z));
  assert.ok(height(0.8) > height(0) + 0.5);
  assert.ok(height(0.8) + 0.05 > BOARD.bottom && height(0.8) < BOARD.top, "auf der Höhe des Bretts");
});

test("Kopfschütteln: Der Kopf geht hin und her und steht danach still", () => {
  const shaking = at("verneint", "besprechung_1");
  const turns = seconds(0, 1.6).map((time) => shaking(time).turn);
  assert.ok(Math.max(...turns) > 0.1 && Math.min(...turns) < -0.1, `${Math.min(...turns)} bis ${Math.max(...turns)}`);
  const after = seconds(2.5, 3).map((time) => shaking(time).turn);
  assert.ok(Math.max(...after) - Math.min(...after) < 0.05);
});
