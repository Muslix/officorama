import assert from "node:assert/strict";
import { test } from "node:test";

import { look, MOODS } from "../../src/officorama/buero/adapters/static/room/colours.mjs";
import { Crew, DUMPING } from "../../src/officorama/buero/adapters/static/room/crew.mjs";
import { TRASH_EVERY } from "../../src/officorama/buero/adapters/static/room/errands.mjs";
import { DESKS, FURNITURE, GUEST_PLACE, LEANING_PLACE, MOP_PLACES, ROOM } from "../../src/officorama/buero/adapters/static/room/floorplan.mjs";
import { goals } from "../../src/officorama/buero/adapters/static/room/goals.mjs";
import { cleaners, dwell, IN_HAND, nextSpot, pailAt, shine } from "../../src/officorama/buero/adapters/static/room/mopping.mjs";
import { chance, poseOf } from "../../src/officorama/buero/adapters/static/room/motions.mjs";
import { OUTSIDE, placeOf, trackBetween } from "../../src/officorama/buero/adapters/static/room/paths.mjs";
import { Pen } from "../../src/officorama/buero/adapters/static/room/pen.mjs";
import { compose, viewOf } from "../../src/officorama/buero/adapters/static/room/scene.mjs";

const NOW = "2026-12-28T15:00:00+01:00";
const FRAME = 1 / 60;
const TOUR = MOP_PLACES.map(({ id }) => id);
const LONG_AGO = "2026-12-28T14:50:00+01:00";
const ROLES = [{ name: "Fegt durch", ausstattung: "reinigung", tisch: "industrie" }, { name: "Putzkraft", ausstattung: "texte", tisch: "spiel" }];
const person = (id, tisch, values = {}) => ({ id, tisch, rolle: null, zustand: "arbeitet", taetigkeit: "schreibt", seit: NOW, nachrichten: [], entsorgt: null, ...values });
const cleaner = (values = {}, id = "p", tisch = "industrie") => person(id, tisch, { rolle: "Fegt durch", ...values });
const apart = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const solid = [...FURNITURE, ...DESKS.map((desk) => ({ ...desk, kind: `Tisch ${desk.id}` }))];
const space = ([x, y], [x0, y0, x1, y1]) => Math.hypot(Math.max(x0 - x, 0, x - x1), Math.max(y0 - y, 0, y - y1));

/** Ein Büro mit einer, die putzt; `show` ändert, was von ihr im Stand steht. */
function opened(values, others = []) {
  const crew = new Crew();
  const office = (one) => ({ personen: [...(one ? [cleaner(one)] : []), ...others], godot: [], rollen: ROLES });
  const world = {
    crew,
    get her() {
      return crew.members.get("p");
    },
    show: (next) => crew.show(office(next), NOW),
    run(seconds, each = () => {}) {
      for (let time = 0; time < seconds; time += FRAME) {
        crew.step(FRAME);
        each();
      }
    },
    until(what, most = 30) {
      const start = crew.now;
      while (!what()) {
        assert.ok(crew.now - start < most, `nach ${most} s noch nicht: ${what}`);
        crew.step(FRAME);
      }
    },
  };
  world.show(values);
  return world;
}
const here = ({ state, place }, wanted) => state === "here" && place === wanted;

test("wer putzt, sagt die Ausstattung der Rolle, nicht ihr Name", () => {
  const people = [cleaner(), person("a", "spiel", { rolle: "Putzkraft" }), person("b", "grafik")];
  assert.deepEqual(cleaners({ personen: people, rollen: ROLES }), [people[0]]);
  assert.deepEqual(cleaners({ personen: people }), []);
});

test("je Zustand eine Bewegung: wischen, lehnen, Kaffee, innehalten, melden", () => {
  const goal = (values, more = {}) => goals({ personen: [cleaner(values)], godot: [], rollen: ROLES, ...more }, NOW).get("p");
  const seat = "industrie";
  for (const taetigkeit of ["liest", "schreibt", "testet", "denkt", "nichts"]) {
    assert.deepEqual(goal({ taetigkeit }), { seat, place: TOUR[0], act: "wischt", mops: true }, taetigkeit);
  }
  assert.deepEqual(goal({ taetigkeit: "fasst_zusammen" }), { seat, place: seat, act: "fasst_zusammen", mops: true });
  assert.deepEqual(goal({ taetigkeit: "rendert" }), { seat, place: "render", act: "rendert", mops: true });
  assert.deepEqual(goal({}, { godot: [{ platz: 1, person: "p" }] }), { seat, place: "test_1", act: "testet", mops: true });
  assert.deepEqual(goal({ zustand: "frei" }), { seat, place: "wand", act: "lehnt", mops: true });
  assert.deepEqual(goal({ zustand: "frei", seit: LONG_AGO }), { seat, place: "kaffee_1", act: "kaffee", mops: true });
  assert.deepEqual(goal({ zustand: "hold" }), { seat, place: TOUR[0], act: "haelt_inne", mops: true });
  assert.deepEqual(goal({ zustand: "wartet_auf_dich" }), { seat, place: seat, act: "meldet", mops: true });
  assert.deepEqual(goal({ zustand: "unbekannt" }), { seat, place: seat, act: "ruht", mops: true });
});

test("wer angehalten wird, bleibt, wo er gerade wischt; die Zweite wischt woanders und lehnt nicht an derselben Wand", () => {
  const office = (...values) => ({ personen: values.map((each, index) => cleaner(each, `p-${index}`, ["industrie", "spiel", "grafik", "tester"][index])), godot: [], rollen: ROLES });
  const before = goals(office({}, {}), NOW);
  assert.deepEqual([...before.values()].map(({ place }) => place), [TOUR[0], TOUR[2]]);
  before.get("p-0").place = TOUR[4];
  assert.deepEqual([...goals(office({ zustand: "hold" }, {}), NOW, before).values()].map(({ place, act }) => [place, act]), [[TOUR[4], "haelt_inne"], [TOUR[2], "wischt"]]);
  assert.deepEqual([...goals(office({ zustand: "frei" }, { zustand: "frei" }), NOW, before).values()].map(({ place, act }) => [place, act]), [["wand", "lehnt"], ["spiel", "ruht"]]);
  // Es gibt nur so viele Bereiche: Wer keinen findet, arbeitet an seinem Tisch.
  assert.deepEqual([...goals(office({}, {}, {}, {}), NOW).values()].map(({ act }) => act), ["wischt", "wischt", "wischt", "schreibt"]);
});

test("der Rundgang führt überall vorbei und nie neben jemanden, der dort schon wischt", () => {
  const seen = [null];
  for (let step = 0; step < TOUR.length; step += 1) seen.push(nextSpot(seen.at(-1), []));
  assert.deepEqual(seen.slice(1), TOUR);
  assert.equal(nextSpot(TOUR.at(-1), []), TOUR[0]);
  assert.equal(nextSpot(TOUR[1], [TOUR[3]]), TOUR[4]);
  assert.equal(nextSpot(TOUR[1], [TOUR[3], TOUR[4]]), TOUR[0]);
  assert.equal(nextSpot(null, [TOUR[0], TOUR[2], TOUR[4]]), null);
});

test("Eimer stehen frei: nicht im Möbel, nicht an der Wand und nicht auf jemandem", () => {
  for (const place of [...MOP_PLACES, LEANING_PLACE]) {
    const at = pailAt(place.id);
    for (const { kind, footprint } of solid) assert.ok(space(at, footprint) >= 0.13, `${place.id}: Eimer in ${kind}`);
    assert.ok(at[0] < ROOM.width - 0.13 && at[1] < ROOM.depth - 0.13, place.id);
    assert.ok(apart(at, place.at) > 0.2 && apart(at, place.at) < 0.8, place.id);
  }
  for (const { id, footprint } of DESKS) assert.ok(space(pailAt(id), footprint) >= 0.13, id);
});

test("sie wischt ein paar Züge und zieht weiter; dahinter glänzt der Boden kurz", () => {
  const { crew, run, until, her } = opened({});
  assert.deepEqual([her.place, her.act, her.gear], [TOUR[0], "wischt", IN_HAND]);
  run(3);
  assert.deepEqual([...crew.wiped()], [[TOUR[0], shine(0)]]);
  const seen = [TOUR[0]];
  until(() => {
    if (her.state === "here" && her.place !== seen.at(-1)) seen.push(her.place);
    assert.equal(her.gear, IN_HAND);
    return seen.length > TOUR.length;
  }, 120);
  assert.deepEqual(seen, [...TOUR, TOUR[0]]);
  assert.ok(crew.wiped().size <= 2);
  assert.deepEqual([shine(0), shine(2), shine(5.9), shine(6)], [4, 3, 1, 0]);
  assert.ok(dwell(TOUR[1]) > dwell(TOUR[0]), "an der zweiten Stelle drückt sie den Mopp aus");
});

test("beim Weiterziehen hat sie es nicht eilig, alle anderen Gänge bleiben kurz", () => {
  for (const from of TOUR) {
    const to = nextSpot(from, []);
    const slow = trackBetween(from, to, 1, true);
    assert.ok(slow.duration >= trackBetween(from, to).duration && slow.duration <= 6.5, `${from} → ${to}`);
  }
});

test("wer sich meldet, bringt den Mopp an den Tisch; danach geht es dort weiter, wo Platz ist", () => {
  const { show, until, her } = opened({});
  show({ zustand: "wartet_auf_dich" });
  until(() => here(her, "industrie"));
  until(() => her.act === "meldet");
  assert.equal(her.gear, "industrie");
  show({});
  until(() => here(her, TOUR[0]));
  assert.deepEqual([her.act, her.gear], ["wischt", IN_HAND]);
});

test("für Kaffee stellt sie den Mopp ab und holt ihn sich danach wieder", () => {
  const { show, until, her } = opened({ zustand: "frei" });
  assert.deepEqual([her.place, her.act, her.gear], ["wand", "lehnt", IN_HAND]);
  show({ zustand: "frei", seit: LONG_AGO });
  until(() => here(her, "kaffee_1"));
  assert.equal(her.gear, "wand");
  show({ zustand: "wartet_auf_dich" });
  until(() => here(her, "wand"));
  assert.equal(her.gear, IN_HAND);
  until(() => here(her, "industrie"));
  assert.equal(her.gear, "industrie");
});

test("wer sie braucht, bekommt sie: Für eine Nachricht stellt sie den Mopp ab, und wer zu ihr kommt, findet sie", () => {
  const { crew, until, her } = opened({}, [person("a", "spiel"), person("b", "tester")]);
  const say = (von, an) => crew.errands.send({ art: "nachricht", von, an, text: `${von} an ${an}`, zeit: NOW });
  say("p", "a");
  until(() => crew.errands.speeches().get("p"));
  assert.deepEqual([her.place, her.gear], [GUEST_PLACE.get("spiel"), TOUR[0]]);
  until(() => here(her, TOUR[0]));
  assert.deepEqual([her.act, her.gear], ["wischt", IN_HAND]);
  say("b", "p");
  until(() => her.act === "hoert_zu");
  assert.equal(her.place, TOUR[0]);
  assert.equal(crew.members.get("b").place, GUEST_PLACE.get(TOUR[0]));
  until(() => her.state === "walking");
  assert.equal(her.target, TOUR[1], "danach zieht sie weiter");
});

test("hat sie etwas gelöscht, trägt sie einen Sack zur Tür hinaus und kommt ohne Rucksack zurück", () => {
  const { crew, show, run, until, her } = opened({});
  show({ entsorgt: "2026-12-28T15:00:01+01:00" });
  until(() => her.state === "walking");
  assert.deepEqual([her.sack, her.bag, her.gear, her.target], [true, false, TOUR[0], OUTSIDE]);
  until(() => crew.visible().length === 0);
  run(DUMPING / 2);
  assert.equal(crew.members.get("p"), her);
  until(() => her.state === "walking");
  assert.deepEqual([her.sack, her.bag, her.target], [false, false, TOUR[0]]);
  until(() => here(her, TOUR[0]));
  assert.deepEqual([her.act, her.gear], ["wischt", IN_HAND]);
  // Räumt sie viel auf einmal weg, läuft sie nicht jedes Mal.
  show({ entsorgt: "2026-12-28T15:00:09+01:00" });
  run(3);
  assert.equal(her.visit, null);
  run(TRASH_EVERY);
  show({ entsorgt: "2026-12-28T15:01:00+01:00" });
  run(FRAME * 2);
  assert.ok(her.visit?.trash || her.letters.length);
});

test("wer nicht putzt, sich meldet oder schon vor dem Öffnen gelöscht hat, trägt keinen Müll", () => {
  const busy = opened({ zustand: "wartet_auf_dich" });
  busy.show({ zustand: "wartet_auf_dich", entsorgt: NOW });
  const late = opened({ entsorgt: NOW });
  late.show({ entsorgt: NOW });
  const crew = new Crew();
  for (const entsorgt of [null, NOW]) crew.show({ personen: [person("a", "spiel", { entsorgt })], godot: [], rollen: ROLES }, NOW);
  for (const each of [busy.crew, late.crew, crew]) {
    each.step(FRAME);
    for (const { visit, letters } of each.members.values()) assert.deepEqual([visit, letters], [null, []]);
  }
});

test("wird sie im Meeting gebraucht, bleibt der Mopp stehen, und niemand wischt", () => {
  const { crew, until, run, her } = opened({}, [person("a", "leitung")]);
  crew.meet({ nummer: 1, aenderung: "", beitraege: [{ rolle: "Leitung", person: "a", art: "lief_gut", text: "Alles sauber, und das schon den ganzen Tag über." }] }, false);
  until(() => here(her, crew.meeting.place("p")));
  assert.equal(her.gear, TOUR[0]);
  while (crew.meeting) {
    assert.notEqual(her.act, "wischt");
    run(FRAME);
  }
  until(() => here(her, TOUR[0]));
  assert.equal(her.gear, IN_HAND);
});

test("angehalten sitzt sie im Meeting wie alle anderen, die angehalten sind", () => {
  const { crew, until, her } = opened({ zustand: "hold" }, [person("a", "leitung")]);
  crew.meet({ nummer: 1, aenderung: "", beitraege: [{ rolle: "Leitung", person: "a", art: "lief_gut", text: "Alles sauber." }] }, false);
  until(() => here(her, crew.meeting.place("p")));
  assert.equal(her.act, "haelt");
});

test("ist ihre Session zu Ende, holt sie ihr Gerät und nimmt es mit hinaus", () => {
  const { crew, show, until, her } = opened({ zustand: "frei", seit: LONG_AGO });
  assert.equal(her.gear, "industrie");
  show(null);
  until(() => her.gear === IN_HAND);
  until(() => her.target === OUTSIDE);
  until(() => crew.members.size === 0);
});

test("ohne Bewegung steht sie mit dem Mopp an ihrem Tisch", () => {
  const { crew, show, her } = opened({});
  for (const [zustand, act] of [["arbeitet", "wischt"], ["hold", "haelt_inne"], ["frei", "lehnt"]]) {
    show({ zustand });
    crew.settle();
    const { place, gear, act: seen, state } = crew.members.get("p");
    assert.deepEqual([place, gear, seen, state], [GUEST_PLACE.get("industrie"), IN_HAND, act, "here"]);
  }
  show({ zustand: "wartet_auf_dich" });
  crew.settle();
  assert.deepEqual([crew.members.get("p").place, crew.members.get("p").gear], ["industrie", "industrie"]);
  assert.equal(her.id, "p");
});

test("ohne Bewegung verdecken weder Stuhl noch Tisch ihren Mopp, an keinem Tisch", () => {
  for (const { id, seat } of DESKS) for (const zustand of ["arbeitet", "hold", "frei"]) {
    const crew = new Crew();
    crew.show({ personen: [cleaner({ zustand }, "p", id)], godot: [], rollen: ROLES }, NOW);
    crew.settle();
    const { at, facing: [fx, fy], prop } = poseOf(crew.members.get("p"), 0);
    const [f, s] = prop.head;
    const head = [at[0] + f * fx - s * fy, at[1] + f * fy + s * fx];
    assert.deepEqual(at, placeOf(GUEST_PLACE.get(id)).at);
    assert.ok(apart(head, seat) > apart(at, seat) + 0.2, `${id}, ${zustand}: Der Mopp steht am Stuhl`);
    for (const { kind, footprint } of solid) assert.ok(space(head, footprint) > 0.05, `${id}, ${zustand}: Der Mopp steckt in ${kind}`);
  }
});

test("verliert die Rolle ihre Ausstattung, ist der Mopp fort und sie sitzt wieder", () => {
  const { crew, until, her } = opened({});
  crew.show({ personen: [cleaner()], godot: [], rollen: [] }, NOW);
  assert.equal(her.gear, null);
  until(() => here(her, "industrie"));
  crew.show({ personen: [cleaner()], godot: [], rollen: ROLES }, NOW);
  assert.equal(her.gear, "industrie");
});

test("zehn unruhige Minuten mit zweien, die putzen: nie durch Möbel, nie ein Sprung, und am Ende sind beide an ihrem Platz", () => {
  const crew = new Crew();
  const states = [{}, {}, {}, { zustand: "frei" }, { zustand: "frei", seit: LONG_AGO }, { zustand: "hold" }, { zustand: "wartet_auf_dich" }, { taetigkeit: "fasst_zusammen" }];
  const pick = (index, slot) => states[Math.floor(chance(index + 7, slot) * states.length)];
  const show = (slot) => crew.show({
    personen: [cleaner({ ...pick(0, slot), entsorgt: `t-${Math.floor(slot / 5)}` }), cleaner(pick(1, slot), "q", "tester"), person("a", "spiel", pick(2, slot)), person("b", "leitung", pick(3, slot))],
    godot: [], rollen: ROLES,
  }, NOW);
  show(0);
  const before = new Map();
  for (let step = 0; step < 600 / FRAME; step += 1) {
    const slot = Math.floor((step * FRAME) / 7);
    if (step % 420 === 0) show(slot);
    if (step % 1100 === 0) crew.errands.send({ art: "nachricht", von: ["p", "a", "b"][slot % 3], an: ["a", "p", "q"][slot % 3], text: `${slot}`, zeit: NOW });
    crew.step(FRAME);
    for (const member of crew.visible()) {
      const at = crew.position(member);
      const last = before.get(member.id);
      if (last) assert.ok(apart(at, last) < 0.12 || member.state !== "walking", `${member.id} springt bei ${crew.now}`);
      before.set(member.id, at);
      if (member.state !== "walking" || member.track.points[0][1] < 0 || at[1] < 0.3) continue;
      for (const { kind, footprint } of solid) assert.ok(space(at, footprint) >= 0.2, `${member.id} geht durch ${kind} bei ${at}`);
    }
    for (const member of crew.members.values()) assert.equal(Boolean(member.gear), Boolean(member.goal?.mops), member.id);
  }
  crew.show({ personen: [cleaner({ zustand: "wartet_auf_dich", entsorgt: "t-99" }), cleaner({ zustand: "wartet_auf_dich" }, "q", "tester")], godot: [], rollen: ROLES }, NOW);
  for (let time = 0; time < 40; time += FRAME) crew.step(FRAME);
  for (const [id, desk] of [["p", "industrie"], ["q", "tester"]]) {
    const { place, state, gear } = crew.members.get(id);
    assert.deepEqual([place, state, gear], [desk, "here", desk]);
  }
});

test("alles daran lässt sich zeichnen, hell und dunkel, und der Mopp liegt in der Fläche, die neu entsteht", () => {
  const context = new Proxy({}, { get: (_, name) => () => ({ getTransform: { a: 1 }, createLinearGradient: { addColorStop() {} }, createRadialGradient: { addColorStop() {} } })[name], set: () => true });
  const view = viewOf(1920, 998);
  const seen = new Set();
  for (const theme of ["light", "dark"]) {
    const world = opened({});
    const draw = () => {
      const one = cleaner();
      const { things } = compose(view, theme, { personen: [one], godot: [], rollen: ROLES, wandfarbe: "ton", renderplatz: false, team: null }, world.crew, new Map([["p", look(one)]]));
      const pen = new Pen(context, view, MOODS[theme]);
      for (const { layers } of things) {
        for (const layer of layers) {
          layer.draw(pen);
          for (const kind of ["eimer", "glanz"]) if (layer.id.startsWith(kind)) seen.add(kind);
          for (const kind of ["mop", "gear", "sack"]) if (layer.key.includes(`"kind":"${kind}"`)) seen.add(kind);
        }
      }
    };
    for (const values of [{}, { zustand: "hold" }, { zustand: "wartet_auf_dich" }, { zustand: "frei" }, { entsorgt: NOW }]) {
      world.show(values);
      world.run(9, () => Math.floor(world.crew.now * 60) % 20 === 0 && draw());
    }
  }
  assert.deepEqual(seen, new Set(["eimer", "glanz", "mop", "gear", "sack"]));
});
