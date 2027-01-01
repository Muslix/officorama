import assert from "node:assert/strict";
import { test } from "node:test";

import { helperLook, look } from "../../src/officorama/buero/adapters/static/room/colours.mjs";
import { Crew, RESULT_LIES } from "../../src/officorama/buero/adapters/static/room/crew.mjs";
import { DESKS, HELPER_SEATS } from "../../src/officorama/buero/adapters/static/room/floorplan.mjs";
import { farewell, helperOf, helping, memberOf, SHORT, tableOf } from "../../src/officorama/buero/adapters/static/room/helping.mjs";
import { HELPER_SIZE } from "../../src/officorama/buero/adapters/static/room/motions.mjs";
import { OUTSIDE, placeOf } from "../../src/officorama/buero/adapters/static/room/paths.mjs";
import { personAt } from "../../src/officorama/buero/adapters/static/room/pointing.mjs";
import { project } from "../../src/officorama/buero/adapters/static/room/projection.mjs";
import { anchor, beside, viewOf } from "../../src/officorama/buero/adapters/static/room/scene.mjs";

const NOW = "2026-12-28T15:00:00+01:00";
const EARLIER = "2026-12-28T14:48:00+01:00";
const helper = (id, values = {}) => ({ id, art: "codex", name: "Codex", auftrag: "Leuchtturm", stand: "arbeitet", taetigkeit: "schreibt", satz: "", seit: EARLIER, beendet: null, tokens: 10, ...values });
const person = (id, tisch, helfer = [], values = {}) => ({ id, tisch, zustand: "arbeitet", taetigkeit: "denkt", seit: EARLIER, helfer, ...values });
const office = (personen, gaeste = [], rollen = []) => ({ personen, gaeste, rollen, godot: [] });
const four = ["h1", "h2", "h3", "h4"].map((id) => helper(id));
const places = ({ goals }) => Object.fromEntries([...goals].map(([id, { place }]) => [helperOf(id), place]));
const FRAME = 1 / 60;

function run(crew, seconds, each = () => {}) {
  for (let time = 0; time < seconds; time += FRAME) {
    crew.step(FRAME);
    each();
  }
}
const opened = (...all) => {
  const crew = new Crew();
  crew.show(office(...all), NOW);
  return crew;
};
const member = (crew, id) => crew.members.get(memberOf(id));

test("vier Helfer an einem Tisch: Drei sitzen, der vierte steht als „+1“ daneben", () => {
  const found = helping(office([person("a", "spiel", four)]), NOW);
  assert.deepEqual(places(found), { h1: "hocker_spiel_1", h2: "hocker_spiel_2", h3: "hocker_spiel_3" });
  assert.deepEqual(found.more.map(({ table, person: who, helpers }) => [table, who, helpers.map(({ id }) => id)]), [["spiel", "a", ["h4"]]]);
});

test("geht einer der vier, rückt niemand, und der vierte bekommt den Hocker erst, wenn er frei ist", () => {
  const crew = opened([person("a", "spiel", four)]);
  assert.equal(member(crew, "h4"), undefined);
  const next = office([person("a", "spiel", [four[0], { ...four[1], stand: "fertig" }, four[2], four[3]])]);
  crew.show(next, NOW);
  assert.equal(member(crew, "h4"), undefined, "dort sitzt noch jemand");
  assert.equal(crew.more[0].helpers[0].id, "h4");
  run(crew, 2.5);
  crew.show(next, NOW);
  crew.show(next, NOW);
  assert.equal(member(crew, "h4").goal.place, "hocker_spiel_2");
  run(crew, 5);
  assert.deepEqual(["h1", "h3", "h4"].map((id) => member(crew, id).place), ["hocker_spiel_1", "hocker_spiel_3", "hocker_spiel_2"]);
  assert.equal(member(crew, "h2"), undefined);
  assert.deepEqual(crew.more, []);
});

test("ein sehr kurzer Helfer erscheint nicht im Raum, ab zehn Sekunden schon", () => {
  const at = (seconds) => new Date(Date.parse(EARLIER) + seconds * 1000).toISOString();
  const short = office([person("a", "spiel", [helper("h1")])]);
  assert.equal(SHORT, 10);
  assert.equal(helping(short, at(9)).goals.size, 0);
  assert.equal(helping(short, at(10)).goals.size, 1);
  assert.equal(helping(office([person("a", "spiel", [helper("h1", { stand: "fertig" })])]), NOW).goals.size, 0);
});

test("ein Gast sitzt an einem freien Tisch, nie an einem des Teams", () => {
  const roles = [{ tisch: "frei_3" }, { tisch: null }];
  const found = helping(office([person("a", "frei_2", [], { zustand: "weg" })], [helper("g1"), helper("g2")], roles), NOW);
  assert.deepEqual(places(found), { g1: "frei_1", g2: "tester" });
  const everyone = DESKS.map(({ id }) => person(id, id));
  const full = helping(office(everyone, four), NOW);
  assert.deepEqual(places(full), { h1: "hocker_ecke_1", h2: "hocker_ecke_2", h3: "hocker_ecke_3" });
  assert.deepEqual([full.more[0].table, full.more[0].person], ["ecke", null]);
});

test("bekommt jemand vom Team den Tisch, an dem ein Gast sitzt, steht der Gast auf", () => {
  const crew = opened([], [helper("g1")]);
  assert.equal(member(crew, "g1").place, "frei_3");
  crew.show(office([person("neu", "frei_3")], [helper("g1")]), NOW);
  assert.equal(member(crew, "g1").goal.place, "frei_2");
  run(crew, 6);
  assert.deepEqual([member(crew, "g1").place, crew.members.get("neu").place], ["frei_2", "frei_3"]);
});

test("geht die Person vor ihrem Helfer, bleibt er auf seinem Hocker und arbeitet zu Ende", () => {
  const crew = opened([person("a", "spiel", [helper("h1")])]);
  crew.show(office([person("a", "spiel", [helper("h1")], { zustand: "weg" })]), NOW);
  run(crew, 6);
  assert.equal(crew.members.has("a"), false);
  assert.deepEqual([member(crew, "h1").state, member(crew, "h1").place], ["here", "hocker_spiel_1"]);
  // Kennt sie niemand mehr, ist er ein Gast; seinen Platz behält er.
  crew.show(office([], [helper("h1")]), NOW);
  run(crew, 3);
  assert.equal(member(crew, "h1").place, "hocker_spiel_1");
});

test("sitzt an ihrem Tisch inzwischen jemand anderes, geht der Helfer in die Ecke; ohne eigenen Tisch sitzt er gleich dort", () => {
  const gone = person("a", "spiel", [helper("h1")], { zustand: "weg" });
  const before = helping(office([gone]), NOW).goals;
  assert.equal(before.get(memberOf("h1")).place, "hocker_spiel_1");
  assert.deepEqual(places(helping(office([gone, person("b", "spiel")]), NOW, before)), { h1: "hocker_ecke_1" });
  assert.deepEqual(places(helping(office([person("a", null, [helper("h1")])]), NOW)), { h1: "hocker_ecke_1" });
});

test("im Meeting bleibt ein Helfer sitzen, nimmt keinen Platz am Tisch und zählt nicht mit", () => {
  const crew = opened([person("a", "spiel", [helper("h1")]), person("b", "leitung")], [helper("g1")]);
  crew.meet({ nummer: 1, beitraege: [{ rolle: "Spiel", person: "a", art: "beitrag", text: "Der Kran hält die Kiste jetzt auch im Regen fest." }], aenderung: null }, true);
  let watched = false;
  run(crew, 6, () => {
    assert.equal(member(crew, "h1").place, "hocker_spiel_1");
    assert.equal(member(crew, "h1").act, "schreibt");
    if (crew.members.get("a").place.startsWith("besprechung_") && crew.members.get("a").act === "schaut_zu") watched = true;
  });
  assert.equal(member(crew, "g1").place, "frei_3");
  assert.ok(crew.members.get("a").place.startsWith("besprechung_"));
  assert.equal(watched, false, "am Besprechungstisch zählt das Meeting");
  assert.equal(crew.homeless(office([person("a", "spiel", [helper("h1")])]).personen), 0);
});

test("wer dazukommt, tritt mit einem Zettel und ohne Rucksack durch die Tür", () => {
  const crew = opened([person("a", "spiel")]);
  crew.show(office([person("a", "spiel", [helper("h1")])]), NOW);
  assert.ok(!crew.visible().includes(member(crew, "h1")), "vor der Tür sieht man niemanden");
  run(crew, 1.5);
  const pose = crew.pose(member(crew, "h1"));
  assert.deepEqual([pose.kind, pose.prop.kind, pose.bag, pose.size], ["walk", "note", false, HELPER_SIZE]);
  run(crew, 4);
  assert.deepEqual([member(crew, "h1").place, crew.pose(member(crew, "h1")).prop.kind], ["hocker_spiel_1", "laptop"]);
});

test("ist er fertig, legt er das Ergebnis auf den Tisch und geht; dort liegt es eine Weile", () => {
  const crew = opened([person("a", "spiel", [helper("h1")])]);
  crew.show(office([person("a", "spiel", [helper("h1", { stand: "fertig" })])]), NOW);
  run(crew, 0.6);
  assert.equal(member(crew, "h1").act, "bringt");
  assert.equal(crew.pose(member(crew, "h1")).prop.kind, "result");
  assert.deepEqual(crew.results(), []);
  run(crew, 6);
  assert.equal(member(crew, "h1"), undefined);
  assert.deepEqual(crew.results(), ["hocker_spiel_1"]);
  run(crew, RESULT_LIES);
  assert.deepEqual(crew.results(), []);
});

test("wer abbricht oder scheitert, klappt nur den Laptop zu", () => {
  for (const stand of ["abgebrochen", "gescheitert"]) assert.equal(farewell({ stand }, "hocker_spiel_1"), "klappt_zu");
  assert.equal(farewell({ stand: "fertig" }, "hocker_ecke_1"), "klappt_zu", "in der Ecke steht kein Tisch");
  assert.equal(farewell({ stand: "fertig" }, "frei_3"), "bringt");
  const crew = opened([person("a", "spiel", [helper("h1")])]);
  crew.show(office([person("a", "spiel", [])]), NOW);
  run(crew, 0.7);
  assert.equal(member(crew, "h1").act, "klappt_zu", "wie es ausging, weiß niemand");
  run(crew, 6);
  assert.deepEqual([member(crew, "h1"), crew.results()], [undefined, []]);
});

test("mit „Bewegung“ aus sitzt ein Helfer gleich da und ist gleich fort", () => {
  const crew = opened([person("a", "spiel")]);
  crew.show(office([person("a", "spiel", [helper("h1")])]), NOW);
  crew.settle();
  assert.deepEqual([member(crew, "h1").state, member(crew, "h1").place, member(crew, "h1").helper.id], ["here", "hocker_spiel_1", "h1"]);
  crew.show(office([person("a", "spiel", [helper("h1", { stand: "fertig" })])]), NOW);
  crew.settle();
  assert.deepEqual([member(crew, "h1"), crew.results()], [undefined, []]);
});

test("wer nur auf seinen Helfer wartet, sieht ihm zu, sobald er sitzt", () => {
  const crew = opened([person("a", "spiel")]);
  assert.equal(crew.members.get("a").act, "denkt");
  crew.show(office([person("a", "spiel", [helper("h1")])]), NOW);
  run(crew, 1);
  assert.equal(crew.members.get("a").act, "denkt", "er ist noch unterwegs");
  run(crew, 5);
  assert.deepEqual([crew.members.get("a").act, crew.members.get("a").towards], ["schaut_zu", "hocker_spiel_1"]);
  crew.show(office([person("a", "spiel", [helper("h1")], { taetigkeit: "schreibt" })]), NOW);
  run(crew, 1);
  assert.equal(crew.members.get("a").act, "schreibt", "wer selbst etwas tut, tut das");
});

test("ein Helfer, der auf halbem Weg fertig ist, dreht um; niemand sonst bekommt derweil seinen Rucksack zu sehen", () => {
  const crew = opened([person("a", "spiel")]);
  crew.show(office([person("a", "spiel", [helper("h1")])]), NOW);
  run(crew, 1.5);
  crew.show(office([person("a", "spiel", [helper("h1", { stand: "fertig" })])]), NOW);
  crew.step(FRAME);
  crew.step(FRAME);
  assert.deepEqual([member(crew, "h1").target, member(crew, "h1").bag], [OUTSIDE, false]);
  run(crew, 5);
  assert.equal(member(crew, "h1"), undefined);
});

test("Codex sieht anders aus als ein Unteragent, und beide tragen die Farbe des Tischs", () => {
  const boss = person("a", "spiel");
  const [codex, agent] = ["codex", "unteragent"].map((art) => helperLook(helper("h1", { art }), boss));
  assert.equal(codex.style, "robot");
  assert.notEqual(agent.style, "robot");
  assert.deepEqual([codex.desk, agent.desk], [look(boss).desk, look(boss).desk]);
  assert.notEqual(helperLook(helper("g1"), null).desk, look(boss).desk);
});

test("die Maus trifft einen Helfer, wo er kleiner gezeichnet ist, und sein Schild hängt über seinem Kopf", () => {
  const view = viewOf(1280, 676, { top: 8, right: 12, bottom: 34, left: 12 });
  const crew = opened([person("a", "spiel", [helper("h1")])], [helper("g1")]);
  const people = crew.visible().map((one) => ({ member: one, pose: crew.pose(one) }));
  for (const id of ["h1", "g1"]) {
    const { place } = member(crew, id);
    const { x, y } = anchor(view, people, { id: memberOf(id) });
    assert.equal(personAt(view, people, [x, y + 0.4 * view.scale]), memberOf(id));
    const grown = project(view, ...placeOf(place).at, 0.5 + 1.05);
    assert.ok(y > grown[1], `${id} ist kleiner als jemand vom Team`);
  }
  assert.ok(beside(view, "spiel").x > project(view, ...placeOf("hocker_spiel_2").at)[0]);
});

test("jeder Hocker gehört zu einem Tisch oder in die Ecke, je Tisch drei", () => {
  const tables = HELPER_SEATS.map(({ id }) => tableOf(id));
  for (const table of [...DESKS.map(({ id }) => id), "ecke"]) assert.equal(tables.filter((each) => each === table).length, 3, table);
});
