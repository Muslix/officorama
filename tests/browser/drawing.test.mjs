import assert from "node:assert/strict";
import { test } from "node:test";

import { look, MOODS } from "../../src/officorama/buero/adapters/static/room/colours.mjs";
import { Crew } from "../../src/officorama/buero/adapters/static/room/crew.mjs";
import { DESKS, FACING, MEETING_SEATS } from "../../src/officorama/buero/adapters/static/room/floorplan.mjs";
import { person as drawPerson } from "../../src/officorama/buero/adapters/static/room/figure.mjs";
import { poseOf } from "../../src/officorama/buero/adapters/static/room/motions.mjs";
import { Pen } from "../../src/officorama/buero/adapters/static/room/pen.mjs";
import { compose, viewOf } from "../../src/officorama/buero/adapters/static/room/scene.mjs";

const COLOUR = /^(#[\da-f]{3,8}|rgb\(\d+ \d+ \d+( \/ [\d.]+)?\))$/;

/** Ein Canvas ohne Bild: Er lehnt ab, was auch der Browser nicht zeichnen kann, und zählt die Aufrufe. */
function canvas() {
  const calls = {};
  const gradient = {
    addColorStop(stop, colour) {
      assert.ok(stop >= 0 && stop <= 1, `Stelle ${stop} im Verlauf`);
      assert.match(colour, COLOUR);
    },
  };
  const known = { getTransform: () => ({ a: 1 }), createLinearGradient: () => gradient, createRadialGradient: () => gradient };
  const context = new Proxy({}, {
    get: (_, name) => (...values) => {
      for (const value of values) if (typeof value !== "string" && typeof value !== "object") assert.ok(Number.isFinite(value), `${name}(${values})`);
      calls[name] = (calls[name] ?? 0) + 1;
      return known[name]?.();
    },
    set: (_, name, value) => {
      if (/Style$|Color$/.test(name) && value !== gradient) assert.match(value, COLOUR, name);
      return true;
    },
  });
  return { calls, context };
}

const view = viewOf(1920, 998);
const by = (index) => ({ id: `s-${index}`, name: `Name ${index}`, rolle: "Spiel" });
const task = (nummer, spalte) => ({ nummer, titel: `Aufgabe ${nummer}`, fertig_wenn: "", spalte, hat: by(1), gebaut_von: [], fuer: null });
const slip = (nummer) => ({ nummer, ueberholt: false, von: by(nummer % 9) });
/** Was ein Büro am Board hat: Fragen, Karten und Zettel. */
const work = (karten, wissen) => ({
  board: { fragen: 1, aenderung: 1, neue_ideen: 0, beitraege_offen: 0, beitraege: [], regeln: 26, regeln_offen: 1 },
  kanban: { karten, wissen, fragen: [{ nummer: 90, frage: "Rot oder weiß?", hintergrund: "", antworten: [], von: by(2), antwort: null }] },
});
const team = { rueckblick: { nummer: 1, aenderung: "Erst laden", beitraege: [] } };
const FULL = work(["als_naechstes", "in_arbeit", "pruefen", "fertig"].map((stand, i) => task(i, stand)), [slip(10), slip(11)]);
const NOW = "2026-12-28T15:00:00+01:00";
const WORK = ["schreibt", "liest", "rendert", "denkt", "fasst_zusammen", "testet"];
const people = (count, tisch) =>
  Array.from({ length: count }, (_, i) => ({ id: `s-${i}`, rolle: null, tisch: tisch(i), zustand: "arbeitet", taetigkeit: WORK[i % WORK.length], seit: NOW, kontext: { tokens: i * 60_000, voll_bei: 350_000 } }));
/** Zusammen haben die beiden Teams jede Ausstattung und einen neutralen Tisch. */
const roles = (...outfits) => outfits.map((ausstattung, i) => ({ name: `Rolle ${i}`, tisch: DESKS[i].id, ausstattung }));
const GAME = roles("leitung", "spiel", "grafik", "industrie", "performance", "tester");
const SITE = roles("programmierung", "gestaltung", "texte", "recherche", "ton", null, "reinigung");
const offices = {
  leer: { personen: [], team: null, godot: [] },
  "alle Tische": { personen: people(DESKS.length, (i) => DESKS[i].id), team, ...FULL, godot: [{ platz: 1, person: "s-1" }, { platz: 2, person: null }] },
  "alle Hocker": { personen: people(MEETING_SEATS.length, () => null), team: null, godot: [] },
};

function paint(theme, office, crew, pictures, sounds) {
  const { calls, context } = canvas();
  const pen = new Pen(context, view, MOODS[theme]);
  const looks = new Map(office.personen.map((one) => [one.id, look(one)]));
  const { background, things } = compose(view, theme, { wandfarbe: "ton", renderplatz: true, rollen: GAME, ...office }, crew, looks, pictures, sounds);
  background.draw(pen);
  for (const { layers } of things) for (const layer of layers) layer.draw(pen);
  return calls;
}

function drawn(theme, office) {
  const crew = new Crew();
  crew.show(office, NOW);
  return paint(theme, office, crew);
}

test("nur mit Klängen steht ein Plattenspieler auf der Fensterbank, und die Pflanze dort macht ihm Platz", () => {
  const crew = new Crew();
  crew.show(offices.leer, NOW);
  const looks = new Map();
  const thingsOf = (sounds) => compose(view, "light", { wandfarbe: "ton", renderplatz: true, rollen: GAME, ...offices.leer }, crew, looks, [], sounds).things;
  const layer = (things, name) => things.flatMap(({ layers }) => layers).find(({ id }) => id.startsWith(name));
  assert.equal(layer(thingsOf(false), "plattenspieler"), undefined);
  assert.ok(layer(thingsOf(true), "plattenspieler"));
  assert.notEqual(layer(thingsOf(true), "sill").key, layer(thingsOf(false), "sill").key, "sonst bliebe das alte Bild mit der Pflanze stehen");
  for (const theme of ["light", "dark"]) assert.notEqual(paint(theme, offices.leer, crew, [], true).fill, paint(theme, offices.leer, crew, [], false).fill, theme);
});

test("auf der Fensterbank stehen so viele Rahmen, wie es Bilder gibt, auch von einem SVG ohne Größe", () => {
  const crew = new Crew();
  crew.show(offices.leer, NOW);
  const picture = (key, naturalWidth, naturalHeight) => ({ key, image: { naturalWidth, naturalHeight } });
  const images = [picture("a", 1920, 1080), picture("b", 30, 900), picture("c", 0, 0)];
  for (const theme of ["light", "dark"]) {
    for (const count of [0, 1, 3]) assert.equal(paint(theme, offices.leer, crew, images.slice(0, count)).drawImage ?? 0, count);
  }
});

test("jeder Platz lässt sich besetzt und leer zeichnen, am Tag und am Abend", () => {
  for (const theme of ["light", "dark"]) {
    const [empty, desks, stools] = Object.values(offices).map((office) => drawn(theme, office));
    assert.ok(desks.ellipse > empty.ellipse, theme);
    assert.ok(stools.ellipse > empty.ellipse, theme);
  }
});

test("jede Ausstattung lässt sich zeichnen, auf Tischen in jeder Richtung", () => {
  for (const theme of ["light", "dark"]) {
    const plain = drawn(theme, { ...offices.leer, rollen: [] });
    for (let turn = 0; turn < SITE.length; turn += 1) {
      const rollen = SITE.map((role, i) => ({ ...role, tisch: DESKS[(i + turn) % DESKS.length].id }));
      assert.ok(drawn(theme, { ...offices.leer, rollen }).fill > plain.fill, theme);
    }
  }
});

test("am Abend brennen die Hängelampen nur, wenn jemand am Besprechungstisch sitzt", () => {
  assert.ok(drawn("dark", offices["alle Hocker"]).fillRect > drawn("dark", offices.leer).fillRect);
});

test("Kommen, Gehen, Kaffee, Hold, Melden und Aufräumen lassen sich in jedem Augenblick zeichnen", () => {
  const values = [
    { zustand: "frei", seit: "2026-12-28T10:00:00+01:00" }, { zustand: "hold" }, { zustand: "wartet_auf_dich" }, { zustand: "weg" }, {}, { taetigkeit: "rendert" },
  ];
  const personen = people(9, (i) => DESKS[i].id);
  const godot = [{ platz: 1, person: null }, { platz: 2, person: null }];
  const crew = new Crew();
  crew.show({ personen: [], godot }, NOW);
  const states = new Set();
  // Jede Runde wandert eine Karte, und ein Zettel kommt dazu.
  const busy = (round) => work([task(0, ["als_naechstes", "in_arbeit", "fertig"][round % 3])], Array.from({ length: round + 1 }, (_, i) => slip(10 + i)));
  for (let round = 0; round < 6; round += 1) {
    const office = { personen: personen.map((one, i) => ({ ...one, ...values[(i + round) % values.length] })), team, ...busy(round), godot: [{ platz: 1, person: `s-${round}` }, godot[1]] };
    crew.show(office, NOW);
    for (let frame = 0; frame < 300; frame += 1) {
      crew.step(1 / 60);
      if (frame % 23) continue;
      for (const { state, act } of crew.visible()) states.add(state).add(act);
      assert.ok(paint(round % 2 ? "dark" : "light", office, crew).ellipse > 0);
    }
  }
  for (const seen of ["walking", "here", "kaffee", "haelt", "meldet", "packt", "testet", "rendert", "haengt_auf"]) assert.ok(states.has(seen), seen);
});

test("ein ganzes Meeting lässt sich in jedem Augenblick zeichnen, und am Abend ist der Tisch hell", () => {
  const personen = people(6, (i) => DESKS[i].id);
  const speech = (person, text, art = "rueckblick") => ({ rolle: person, person, art, text });
  const rueckblick = { nummer: 2, aenderung: "Erst laden", beitraege: [speech("s-1", "Das Band kam gut voran."), speech("s-2", null), speech("s-0", "Erst laden", "aenderung")] };
  const office = { personen, team: { rueckblick }, ...FULL, godot: [] };
  const crew = new Crew();
  crew.show({ ...office, team }, NOW);
  const dark = paint("dark", office, crew).fillRect;
  crew.show(office, NOW);
  crew.meet(rueckblick, true);
  assert.ok(paint("dark", office, crew).fillRect > dark, "die Hängelampen gehen an, wenn es beginnt");
  const acts = new Set();
  for (let frame = 0; frame < 40 * 60; frame += 1) {
    crew.step(1 / 60);
    if (frame % 23) continue;
    for (const { act } of crew.visible()) acts.add(act);
    assert.ok(paint(frame % 2 ? "dark" : "light", office, crew).ellipse > 0);
  }
  for (const seen of ["spricht", "hoert_zu", "verneint", "haengt_auf"]) assert.ok(acts.has(seen), seen);
});

test("die Brille sieht man nur von vorn", () => {
  const lines = (facing, extra) => {
    const { calls, context } = canvas();
    const looks = { ...look({ id: "x", tisch: "leitung", rolle: null }), extra };
    const pose = poseOf({ id: "x", state: "here", place: "spiel", act: "ruht", began: 0, since: 0, before: null, bag: false }, 0);
    drawPerson(new Pen(context, view, MOODS.light), { ...pose, facing, turn: 0, nod: 0, blink: false }, looks);
    return calls.stroke;
  };
  for (const name of ["SE", "SW"]) assert.ok(lines(FACING[name], "glasses") > lines(FACING[name], "none"), name);
  for (const name of ["NW", "NE"]) assert.equal(lines(FACING[name], "glasses"), lines(FACING[name], "none"), name);
});
