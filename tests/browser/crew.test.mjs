import assert from "node:assert/strict";
import { test } from "node:test";

import { APART, Crew, DECIDED, PACKING, SHORTEST } from "../../src/officorama/buero/adapters/static/room/crew.mjs";
import { DESKS } from "../../src/officorama/buero/adapters/static/room/floorplan.mjs";
import { chance } from "../../src/officorama/buero/adapters/static/room/motions.mjs";
import { OUTSIDE, placeOf } from "../../src/officorama/buero/adapters/static/room/paths.mjs";

const NOW = "2026-12-28T15:00:00+01:00";
const person = (id, tisch, values = {}) => ({ id, tisch, zustand: "arbeitet", taetigkeit: "schreibt", seit: NOW, ...values });
const office = (personen, godot = []) => ({ personen, godot });
const FRAME = 1 / 60;
const apart = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

function run(crew, seconds, each = () => {}) {
  for (let time = 0; time < seconds; time += FRAME) {
    crew.step(FRAME);
    each();
  }
}

/** Ein Büro, in dem `a` schon sitzt. */
function settled(values) {
  const crew = new Crew();
  crew.show(office([person("a", "spiel", values)]), NOW);
  return crew;
}
const one = (crew) => crew.members.get("a");

test("beim Öffnen der Seite sitzen alle schon da", () => {
  const crew = settled();
  assert.deepEqual([one(crew).state, one(crew).place, one(crew).act], ["here", "spiel", "schreibt"]);
  assert.deepEqual(crew.position(one(crew)), placeOf("spiel").at);
});

test("wer dazukommt, tritt durch die Tür ein, geht zum Platz und setzt sich", () => {
  const crew = settled();
  crew.show(office([person("a", "spiel"), person("b", "leitung", { taetigkeit: "liest" })]), NOW);
  const b = crew.members.get("b");
  assert.ok(!crew.visible().includes(b), "vor der Tür sieht man niemanden");
  const seen = new Set();
  let open = 0;
  run(crew, 4.3, () => {
    seen.add(b.state);
    open = Math.max(open, crew.door);
  });
  assert.ok(seen.has("walking"));
  assert.equal(open, 1);
  assert.equal(crew.door, 0);
  assert.deepEqual([b.state, b.place, b.act], ["here", "leitung", "liest"]);
});

test("wer geht, räumt erst auf und ist danach nicht mehr da", () => {
  const crew = settled();
  crew.show(office([person("a", "spiel", { zustand: "weg" })]), NOW);
  run(crew, 0.2);
  assert.equal(one(crew).act, "packt");
  run(crew, PACKING - 0.4);
  assert.equal(one(crew).state, "here");
  run(crew, 0.6);
  assert.ok(["rising", "walking"].includes(one(crew).state));
  run(crew, 4);
  assert.equal(crew.members.size, 0);
});

test("wer beim Gehen zurückgerufen wird, dreht um; wer aus der Liste fällt, geht hinaus", () => {
  const crew = settled();
  crew.show(office([]), NOW);
  run(crew, PACKING + 1.5);
  assert.equal(one(crew).target, OUTSIDE);
  const from = crew.position(one(crew));
  crew.show(office([person("a", "spiel")]), NOW);
  crew.step(FRAME);
  assert.ok(apart(crew.position(one(crew)), from) < 0.2, "ohne Sprung");
  run(crew, 4);
  assert.deepEqual([one(crew).state, one(crew).place], ["here", "spiel"]);
});

test("wer im letzten Augenblick in der Tür zurückgerufen wird, kommt gleich wieder herein", () => {
  const crew = settled();
  crew.show(office([]), NOW);
  const leaving = one(crew);
  while (leaving.state !== "walking" || crew.now + FRAME < leaving.starts + leaving.track.duration) crew.step(FRAME);
  crew.show(office([person("a", "spiel")]), NOW);
  run(crew, 4.5, () => assert.ok(crew.members.has("a"), "bleibt im Büro gemeldet"));
  assert.deepEqual([one(crew).state, one(crew).place, one(crew).bag], ["here", "spiel", false]);
});

test("eine Tätigkeit ist mindestens 300 Millisekunden zu sehen", () => {
  assert.ok(SHORTEST >= 0.3);
  const crew = settled();
  const acts = ["liest", "denkt", "schreibt", "liest", "schreibt", "denkt"];
  let [shown, since] = ["schreibt", -1];
  let changes = 0;
  for (let time = 0; time < 12; time += FRAME) {
    crew.show(office([person("a", "spiel", { taetigkeit: acts[Math.floor(time / 0.07) % acts.length] })]), NOW);
    crew.step(FRAME);
    if (one(crew).act === shown) continue;
    assert.ok(time - since >= SHORTEST - 1e-9, `${shown} nur ${time - since} s`);
    [shown, since] = [one(crew).act, time];
    changes += 1;
  }
  assert.ok(changes > 5);
});

test("für ein Ziel, das gleich wieder vorbei ist, steht niemand auf", () => {
  const crew = settled();
  const testing = office([person("a", "spiel", { taetigkeit: "testet" })], [{ platz: 1, person: "a" }]);
  crew.show(testing, NOW);
  run(crew, DECIDED - 0.1);
  assert.equal(one(crew).state, "here");
  crew.show(office([person("a", "spiel")]), NOW);
  run(crew, 2, () => assert.equal(one(crew).state, "here"));
  crew.show(testing, NOW);
  run(crew, DECIDED + 0.1);
  assert.equal(one(crew).state, "rising");
  run(crew, 4);
  assert.deepEqual([one(crew).place, one(crew).act], ["test_1", "testet"]);
});

test("wer auf eine Antwort wartet, bleibt sitzen und meldet sich", () => {
  const crew = settled({ zustand: "wartet_auf_dich", taetigkeit: "nichts" });
  run(crew, 20, () => assert.deepEqual([one(crew).state, one(crew).place, one(crew).act], ["here", "spiel", "meldet"]));
});

test("ohne Bewegung und nach einer Pause sind alle sofort am Ziel", () => {
  const crew = settled();
  crew.show(office([person("b", "grafik")], [{ platz: 1, person: "b" }]), NOW);
  run(crew, 0.5);
  crew.settle();
  assert.deepEqual([...crew.members.keys()], ["b"]);
  assert.deepEqual([crew.members.get("b").state, crew.members.get("b").place, crew.door], ["here", "test_1", 0]);
});

test("ein leeres Büro füllt sich durch die Tür, sobald jemand kommt", () => {
  const crew = new Crew();
  crew.show(office([]), NOW);
  crew.show(office([person("a", "spiel")]), NOW);
  assert.equal(crew.visible().length, 0);
  run(crew, 4.5);
  assert.equal(one(crew).place, "spiel");
});

test("wer keinen Platz findet, wird gezählt", () => {
  const crew = new Crew();
  const crowd = Array.from({ length: 12 }, (_, i) => person(`p${i}`, null));
  crew.show(office(crowd), NOW);
  assert.equal(crew.homeless([...crowd, person("fort", null, { zustand: "weg" })]), 2);
});

test("zehn unruhige Minuten: Niemand springt, keine zwei gehen durcheinander", () => {
  const crew = new Crew();
  const people = DESKS.map(({ id }) => person(id, id));
  const godot = [{ platz: 1, person: null }, { platz: 2, person: null }];
  crew.show(office(people, godot), NOW);
  let [walked, close, meetings] = [0, 0, 0];
  let before = new Map();
  for (let second = 0; second < 600; second += 1) {
    // Jede Sekunde ändert sich bei einer Person etwas: Sie kommt, geht, testet, rendert, macht Pause.
    const who = people[Math.floor(chance(7, second) * people.length)];
    const what = chance(11, second);
    for (const place of godot) if (place.person === who.id) place.person = null;
    Object.assign(who, { zustand: "arbeitet", taetigkeit: "schreibt", seit: NOW });
    if (what < 0.25) who.zustand = "weg";
    else if (what < 0.5) Object.assign(who, { zustand: "frei", seit: "2026-12-28T10:00:00+01:00" });
    else if (what < 0.75) (godot.find((place) => !place.person) ?? {}).person = who.id;
    else if (what < 0.85) who.taetigkeit = "rendert";
    crew.show(office(people, godot), NOW);
    run(crew, 1 - FRAME / 2, () => {
      const now = new Map(crew.visible().map((member) => [member.id, { member, pose: crew.pose(member) }]));
      const walking = [...now.values()].filter(({ member }) => member.state === "walking");
      walked += walking.length;
      for (const [id, { pose }] of now) {
        const old = before.get(id);
        if (old) assert.ok(apart(old.pose.at, pose.at) < 0.16, `${id} springt ${apart(old.pose.at, pose.at)} m`);
      }
      for (const [index, a] of walking.entries()) {
        for (const b of walking.slice(index + 1)) {
          meetings += 1;
          if (apart(a.pose.at, b.pose.at) < 0.3) close += 1;
        }
      }
      before = now;
    });
  }
  assert.ok(walked > 20_000 / 4, `${walked}`);
  assert.ok(APART >= 0.4);
  // Sehr selten geht es nicht anders: wenn jemand mitten im Gang umkehrt und hinter ihm schon der Nächste kommt.
  assert.ok(close / meetings < 0.01, `${close} von ${meetings} Bildern zu nah`);
});
