import assert from "node:assert/strict";
import { test } from "node:test";

import { deskColour, fingerprint, FREE_DESK, look, MOODS, roleColour, tone, wall } from "../../src/officorama/buero/adapters/static/room/colours.mjs";
import { Crew } from "../../src/officorama/buero/adapters/static/room/crew.mjs";
import { BOARD, DESKS, MEETING_SEATS, ROOM, SIGN } from "../../src/officorama/buero/adapters/static/room/floorplan.mjs";
import { boardAt } from "../../src/officorama/buero/adapters/static/room/pointing.mjs";
import { backToFront, fit, project, screenPixels, shape } from "../../src/officorama/buero/adapters/static/room/projection.mjs";
import { anchor, besideBoards, compose, faceUnder, lightAt, running, viewOf } from "../../src/officorama/buero/adapters/static/room/scene.mjs";

const corners = [0, ROOM.width].flatMap((x) => [0, ROOM.depth].flatMap((y) => [0, ROOM.height].map((z) => [x, y, z])));

test("der ganze Raum passt in jedes Feld, auch mit Rand", () => {
  const margin = { top: 8, right: 12, bottom: 34, left: 12 };
  for (const [width, height] of [[1920, 998], [1280, 650], [900, 1400], [3440, 1300]]) {
    const view = fit(ROOM, width, height, margin);
    for (const corner of corners) {
      const [x, y] = project(view, ...corner);
      assert.ok(x >= 11.99 && x <= width - 11.99, `${width}×${height}: x = ${x}`);
      assert.ok(y >= 7.99 && y <= height - 33.99, `${width}×${height}: y = ${y}`);
    }
  }
});

test("das Gebäude rechnet mit der Form, die der Raum auf dem Bild wirklich hat", () => {
  const [columns, rows] = [0, 1].map((axis) => corners.map((corner) => project({ scale: 1, left: 0, top: 0 }, ...corner)[axis]));
  const [wide, high] = [columns, rows].map((values) => Math.max(...values) - Math.min(...values));
  assert.ok(Math.abs(shape(ROOM) - wide / high) < 1e-9);
});

test("das Bild ist isometrisch 2:1", () => {
  const view = { scale: 50, left: 0, top: 0 };
  assert.deepEqual(project(view, 1, 0), [50, 25]);
  assert.deepEqual(project(view, 0, 1), [-50, 25]);
  assert.ok(project(view, 0, 0, 1)[1] < -50);
});

test("der Canvas hat für jeden Punkt des Bildschirms einen eigenen", () => {
  assert.deepEqual(screenPixels(null, [1536, 782], 1.25), [1920, 978]);
  assert.deepEqual(screenPixels([1920, 977], [1536, 782], 1.25), [1920, 977]);
  assert.deepEqual(screenPixels([1536, 782], [1536, 782], 1.5), [2304, 1173]);
  assert.deepEqual(screenPixels(null, [0, 0], 1), [1, 1]);
});

test("gezeichnet wird von hinten nach vorn, auch neben langen Dingen", () => {
  const thing = (name, ...box) => ({ name, box });
  const long = thing("langer Tisch", 0, 2, 0, 10, 3, 1);
  const behind = thing("dahinter", 9, 1, 0, 9.5, 1.5, 2);
  const before = thing("davor", 0, 3.5, 0, 0.5, 4, 2);
  const above = thing("darauf", 4, 2, 1, 5, 3, 2);
  for (const things of [[before, above, long, behind], [behind, long, above, before], [above, before, behind, long]]) {
    const order = backToFront(things).map(({ name }) => name);
    assert.equal(order.length, 4);
    assert.ok(order.indexOf("dahinter") < order.indexOf("langer Tisch"));
    assert.ok(order.indexOf("langer Tisch") < order.indexOf("davor"));
    assert.ok(order.indexOf("langer Tisch") < order.indexOf("darauf"));
  }
});

test("oben ist es hell, links mittel, rechts dunkel, und am Abend zählt die Lampe", () => {
  const brightness = (...values) => tone("#6080a0", ...values).match(/\d+/g).reduce((sum, value) => sum + Number(value), 0);
  assert.ok(brightness(1, 0, MOODS.light) > brightness(0, 0, MOODS.light));
  assert.ok(brightness(0, 0, MOODS.light) > brightness(-1, 0, MOODS.light));
  assert.equal(brightness(0, 0, MOODS.light), brightness(0, 1, MOODS.light));
  assert.ok(brightness(0, 1, MOODS.dark) > 2 * brightness(0, 0, MOODS.dark));
});

test("jede Rolle hat eigenes Haar, eigene Kleidung und einen eigenen Tisch", () => {
  const roles = ["leitung", "spiel", "grafik", "industrie", "performance", "tester"];
  const looks = roles.map((tisch) => look({ id: "x", tisch, rolle: tisch }));
  for (const key of ["desk", "top", "hair"]) assert.equal(new Set(looks.map((one) => one[key])).size, 6, key);
});

test("nur wer so heißt wie der Platz, sieht aus wie immer; jeder trägt die Farbe seines Tischs", () => {
  const classic = look({ id: "x", tisch: "spiel", rolle: "Spiel" });
  const other = look({ id: "x", tisch: "spiel", rolle: "Programmierung" });
  assert.equal(classic.extra, "headphones");
  assert.deepEqual([other.desk, other.top], [classic.desk, classic.top]);
  assert.notDeepEqual(other, classic);
  assert.deepEqual(other, look({ id: "y", tisch: "spiel", rolle: "Programmierung" }), "dieselbe Rolle, derselbe Mensch");
  assert.equal(look({ id: "x", tisch: "frei_2", rolle: "Spiel" }).desk, deskColour("frei_2"));
});

test("wer den Code oder die Level baut, sieht aus wie Spiel und Industrie, in beiden Sprachen", () => {
  const person = (rolle, tisch) => look({ id: "x", tisch, rolle });
  for (const role of ["Coder", "coder", "Game"]) assert.deepEqual(person(role, "spiel"), person("Spiel", "spiel"), role);
  for (const role of ["Leveldesign", "Level design", "Industry"]) {
    assert.deepEqual(person(role, "industrie"), person("Industrie", "industrie"), role);
  }
  assert.notDeepEqual(person("Coder", "industrie"), person("Industrie", "industrie"), "nur am eigenen Platz");
});

test("eine Rolle hat in den Team-Dateien die Farbe ihres Platzes in diesem Büro", () => {
  const rollen = [{ name: "Programmierung", tisch: "spiel" }, { name: "Ton und Musik", tisch: "frei_1" }, { name: "Prüfer", tisch: null }];
  assert.equal(roleColour(" programmierung", { rollen }), deskColour("spiel"));
  assert.equal(roleColour("Ton und Musik", { rollen }), deskColour("frei_1"));
  assert.deepEqual(["Prüfer", "Spiel", "alle"].map((role) => roleColour(role, { rollen })), [FREE_DESK, FREE_DESK, FREE_DESK]);
});

test("wer keine Rolle hat, sieht immer gleich aus und anders als die Nachbarn", () => {
  const free = ["frei_1", "frei_2", "frei_3"].map((tisch) => look({ id: "s-1", tisch, rolle: null }));
  assert.equal(new Set(free.map(({ desk }) => desk)).size, 3);
  assert.deepEqual(look({ id: "s-1", tisch: null, rolle: null }), look({ id: "s-1", tisch: null, rolle: null }));
  assert.notEqual(fingerprint("s-1"), fingerprint("s-2"));
  for (let index = 0; index < 200; index += 1) {
    const someone = look({ id: `sitzung-${index}`, tisch: null, rolle: null });
    assert.ok(Object.values(someone).every(Boolean), JSON.stringify(someone));
  }
});

test("eine unbekannte Wandfarbe wird Salbei", () => {
  assert.equal(wall("neu"), wall("salbei"));
  assert.notEqual(wall("ton"), wall("salbei"));
});

const NOW = "2026-12-28T15:00:00+01:00";
const office = {
  wandfarbe: "ton",
  team: null,
  renderplatz: true,
  rollen: ["spiel", "grafik", "tester"].map((name) => ({ name, tisch: name, ausstattung: name })),
  personen: [
    { id: "a", rolle: "spiel", tisch: "spiel", zustand: "arbeitet", taetigkeit: "testet", seit: NOW, last: null },
    { id: "b", rolle: "grafik", tisch: "grafik", zustand: "arbeitet", taetigkeit: "schreibt", seit: NOW, last: { programme: [{ name: "Blender" }] } },
    { id: "c", rolle: "tester", tisch: "tester", zustand: "weg", taetigkeit: "nichts", seit: NOW, last: null },
  ],
  godot: [{ platz: 1, person: null }, { platz: 2, person: "a" }],
};
const view = viewOf(1920, 998);
function scene(state, theme = "light", prepare = () => {}) {
  const crew = new Crew();
  crew.show(state, NOW);
  prepare(crew);
  return compose(view, theme, state, crew, new Map(state.personen.map((one) => [one.id, look(one)])));
}
const layers = ({ things }) => new Map(things.flatMap((thing) => thing.layers.map((layer) => [layer.id, { ...layer, light: layer.light ?? thing.light }])));

test("Renderplatz und Testrechner wissen, ob sie laufen", () => {
  assert.deepEqual(running(office), { rendering: true, testing: [null, "a"], ideas: 0, slips: 0 });
  assert.deepEqual(running({ personen: [], godot: [] }), { rendering: false, testing: [], ideas: 0, slips: 0 });
  assert.deepEqual(running({ ...office, personen: [{ ...office.personen[1], zustand: "weg" }], godot: [] }), { rendering: false, testing: [], ideas: 0, slips: 0 });
  const ids = [...layers(scene(office)).keys()];
  assert.equal(ids.filter((id) => id.endsWith(":schirm")).length, 2, "Renderplatz und ein Testrechner zeigen ein Bild");
});

test("ist nach dem Feierabend der Letzte gegangen, geht das Licht aus", () => {
  const away = office.personen.map((person) => ({ ...person, zustand: "weg" }));
  const mood = (values) => scene({ ...office, ...values }).mood;
  assert.equal(mood({ personen: away, feierabend: { vorbei: NOW } }), MOODS.dark);
  assert.equal(mood({ personen: away, feierabend: { vorbei: null } }), MOODS.light, "der Abend läuft noch");
  assert.equal(mood({ feierabend: { vorbei: NOW } }), MOODS.light, "jemand ist noch da");
  assert.equal(mood({ personen: away, feierabend: null }), MOODS.light, "am nächsten Morgen ist es wieder hell");
});

test("das Glas steht nur da, wenn es neue Ideen gibt, und füllt sich mit ihnen bis sieben", () => {
  const jar = (neue_ideen) => layers(scene({ ...office, board: { fragen: 0, aenderung: 1, neue_ideen, beitraege_offen: 0, beitraege: [] } })).get("ideen")?.key;
  assert.deepEqual([0, 1, 7, 40].map(jar), [undefined, "1", "7", "7"]);
  assert.equal(layers(scene(office)).has("ideen"), false);
});

test("der Kasten hängt mit einem Board unter dem schwarzen Brett, und je offenem Beitrag schaut ein Zettel heraus, höchstens fünf", () => {
  const slips = (beitraege_offen) => layers(scene({ ...office, board: { fragen: 0, aenderung: 1, neue_ideen: 0, beitraege_offen, beitraege: [] } })).get("kasten")?.key;
  assert.deepEqual([0, 1, 5, 40].map(slips), ["0", "1", "5", "5"]);
  assert.equal(layers(scene(office)).has("kasten"), false);
});

test("an der Tafel mit den Arbeitsregeln sieht jedes Büro seine eigenen; ändern sie sich, entsteht nur sie neu", () => {
  const state = (regeln, regeln_offen) => ({ ...office, board: { fragen: 0, aenderung: 1, neue_ideen: 0, beitraege_offen: 0, beitraege: [], regeln, regeln_offen } });
  const rules = (...counts) => layers(scene(state(...counts))).get("regeln").key;
  assert.deepEqual([rules(0, 0), rules(1, 0), rules(26, 0), rules(60, 0), rules(1, 1)], ["0 0", "1 0", "26 0", "30 0", "1 1"]);
  const [one, other] = [scene(state(0, 0)), scene(state(3, 1))];
  assert.equal(one.background.key, other.background.key);
  const before = layers(one);
  assert.deepEqual([...layers(other)].filter(([id, { key }]) => before.get(id).key !== key).map(([id]) => id), ["regeln"]);
  assert.equal(layers(scene({ ...office, team: { rueckblick: null }, board: null })).get("regeln").key, "0 0", "sie hängt auch nur mit einem Team");
  assert.equal(layers(scene({ ...office, team: null, board: null })).has("regeln"), false);
});

test("ohne Godot und Blender fehlen Testrechner und Renderplatz, und der Hintergrund entsteht dafür neu", () => {
  const furniture = (values) => [...layers(scene({ ...office, personen: [], ...values })).keys()].filter((id) => /^(render|test)/.test(id));
  const key = (values) => scene({ ...office, ...values }).background.key;
  assert.equal(furniture({}).filter((id) => !id.endsWith(":schirm")).length, 3);
  assert.ok(furniture({ renderplatz: false }).every((id) => id.startsWith("test")));
  assert.deepEqual(furniture({ renderplatz: false, godot: [] }), []);
  assert.notEqual(key({}), key({ renderplatz: false }));
});

test("auf dem Tisch steht, was die Rolle hat; gehört er keiner, ist er grau, bis jemand kommt", () => {
  const rollen = [{ name: "Texte", tisch: "spiel", ausstattung: "texte" }, { name: "Bau", tisch: "frei_1", ausstattung: null }];
  const keys = (values) => {
    const seen = layers(scene({ ...office, personen: [], rollen, ...values }));
    return ["spiel", "grafik", "frei_1"].map((id) => seen.get(`auf:${id}`).key);
  };
  assert.deepEqual(keys({}), [`${deskColour("spiel")} false texte`, `${FREE_DESK} false null`, `${deskColour("frei_1")} false null`]);
  const guest = { ...office.personen[1], rolle: null };
  assert.equal(keys({ personen: [guest] })[1], `${deskColour("grafik")} true null`);
  assert.notEqual(new Set(keys({})).size, 1, "ein anderer Tisch ist ein anderes Bild");
});

test("der Körper kommt nach seinem Stuhl und vor dem Tisch, die Hände nach der Platte und vor dem, was darauf steht", () => {
  const ids = [...layers(scene(office)).keys()];
  const order = ["stuhl:grafik", "b:body", "tisch:grafik", "b:table", "auf:grafik"].map((id) => ids.indexOf(id));
  assert.ok(order.every((place, i) => place >= 0 && (!i || place > order[i - 1])), `${order}`);
  assert.ok(!ids.includes("c:body"), "wer weg ist, ist nicht zu sehen");
});

test("Hold stellt ein Pausenschild auf den Tisch", () => {
  const on = (zustand) => layers(scene({ ...office, personen: [{ ...office.personen[1], zustand }] })).has("pause:grafik");
  assert.deepEqual(["arbeitet", "hold"].map(on), [false, true]);
});

test("der Papierstapel auf dem Tisch wächst mit dem Kontext und bleibt liegen, wenn jemand woanders steht", () => {
  const kontext = (tokens) => ({ tokens, voll_bei: 350_000, cache_warm_bis: null });
  const heaps = (...tokens) => {
    const seen = layers(scene({ ...office, personen: office.personen.map((one, i) => ({ ...one, kontext: kontext(tokens[i]) })) }));
    return ["spiel", "grafik", "tester"].map((id) => seen.get(`papier:${id}`)?.key);
  };
  assert.deepEqual(heaps(60_000, 340_000, 340_000), ["1", "6", undefined], "wer weg ist, hat keinen mehr");
  assert.deepEqual(heaps(61_000, 340_000, 340_000)[0], "1", "ein paar Tokens mehr ändern nichts am Bild");
  assert.equal([...layers(scene(office)).keys()].filter((id) => id.startsWith("papier:")).length, 0);
});

test("auf dem Tisch von jemandem, der nicht da ist, liegen seine Zettel", () => {
  const letter = (minute) => ({ zeit: `2026-12-28T15:0${minute}:00+01:00`, von: "a", an: "c", text: "Bitte prüfen" });
  const slips = (...nachrichten) => layers(scene({ ...office, personen: [...office.personen.slice(0, 2), { ...office.personen[2], nachrichten }] })).get("zettel:tester")?.key;
  assert.deepEqual([slips(), slips(letter(1)), slips(letter(1), letter(2))], [undefined, "1", "2"], "ein zweiter Zettel wird neu gezeichnet");
});

test("Lampen brennen an besetzten Tischen, auch wenn jemand kurz woanders steht; Menschen sind nie ganz dunkel", () => {
  const seen = layers(scene(office, "dark"));
  assert.deepEqual(["spiel", "grafik", "tester"].map((id) => seen.get(`tisch:${id}`).light === 1), [true, true, false]);
  assert.ok(seen.get("a:body").light >= 0.45);
  assert.equal([...seen.keys()].filter((id) => id.startsWith("schein:")).length, 2);
  assert.equal([...layers(scene(office)).keys()].filter((id) => id.startsWith("schein:")).length, 0);
});

test("ein neuer Messwert ändert nichts am Bild, eine Karte nur ihre Tafel und nie den Hintergrund", () => {
  const picture = (state) => ({ hintergrund: scene(state).background.key, lagen: [...layers(scene(state))].map(([id, { key }]) => [id, key]) });
  const first = { ...office.personen[0], last: { cpu: 90, programme: [{ name: "Godot" }] } };
  assert.deepEqual(picture({ ...office, personen: [first, ...office.personen.slice(1)] }), picture(office));
  const hung = (spalte, ...wissen) => picture({ ...office, board: { fragen: 0, aenderung: 1, neue_ideen: 0, beitraege_offen: 0, beitraege: [] }, kanban: {
    fragen: [], karten: [{ nummer: 1, titel: "Kran", fertig_wenn: "", spalte, hat: { id: "a", name: "A", rolle: "Spiel" }, gebaut_von: [], fuer: null }],
    wissen: wissen.map((nummer) => ({ nummer, ueberholt: false, von: { id: "a", name: "A", rolle: "Spiel" } })),
  } });
  const changed = (one, other) => {
    assert.equal(one.hintergrund, other.hintergrund);
    const before = new Map(one.lagen);
    return other.lagen.filter(([id, key]) => before.get(id) !== key).map(([id]) => id);
  };
  assert.deepEqual(changed(hung("in_arbeit"), hung("fertig")), ["karten"]);
  assert.deepEqual(changed(hung("fertig"), hung("fertig", 1)), ["brettzettel"]);
  assert.notEqual(picture(office).hintergrund, hung("fertig").hintergrund, "ohne Board hängen keine Tafeln");
});

test("beim Tippen entsteht der Körper seltener neu als die Hände", () => {
  const keys = { body: new Set(), table: new Set() };
  for (let frame = 0; frame < 120; frame += 1) {
    const seen = layers(scene(office, "light", (crew) => crew.step(frame / 60)));
    for (const part of ["body", "table"]) keys[part].add(seen.get(`b:${part}`).key);
  }
  assert.ok(keys.body.size < keys.table.size, `${keys.body.size} ${keys.table.size}`);
});

test("Lampen leuchten nur in ihrer Nähe", () => {
  assert.equal(lightAt([5, 5], []), 0);
  assert.equal(lightAt([5, 5], [[5, 5]]), 1);
  assert.equal(lightAt([12, 5], [[5, 5]]), 0);
  assert.ok(lightAt([6.5, 5], [[5, 5]]) < lightAt([5.8, 5], [[5, 5]]));
});

test("das Schild hängt über dem Kopf, bei leerem Stuhl tiefer, ohne Platz gar nicht", () => {
  const { people } = scene({ ...office, godot: [] });
  const seat = (id) => DESKS.find((desk) => desk.id === id).seat;
  const over = anchor(view, people, office.personen[0]);
  assert.equal(over.x, project(view, ...seat("spiel"))[0]);
  assert.ok(over.y < project(view, ...seat("spiel"), 1.4)[1]);
  assert.ok(anchor(view, people, office.personen[2]).y > project(view, ...seat("tester"), 1.4)[1]);
  assert.equal(anchor(view, people, { id: "unbekannt", tisch: null }), null);
});

test("sprechen zwei miteinander, hängen ihre Schilder voneinander weg; am leeren Tisch weicht das Schild dem Besuch aus", () => {
  const talk = (to) => scene({ ...office, godot: [] }, "light", (crew) => {
    crew.errands.send({ von: "a", an: to, text: "Hallo", zeit: NOW });
    for (let frame = 0; crew.members.get("a").visit?.since == null && frame < 900; frame += 1) crew.step(1 / 60);
  }).people;
  for (const [to, index] of [["b", 1], ["c", 2]]) {
    const people = talk(to);
    const [guest, host] = [office.personen[0], office.personen[index]].map((one) => anchor(view, people, one));
    assert.notEqual(host.side, 0, to);
    assert.equal(Math.sign(host.side), Math.sign(host.head[0] - guest.head[0]), `${to}: weg vom Besuch`);
    if (to === "b") assert.equal(guest.side, -host.side);
  }
});

test("wer vorn am Besprechungstisch sitzt, hat sein Schild rechts, die anderen haben es über dem Kopf", () => {
  const guests = MEETING_SEATS.map((_, i) => ({ id: `gast-${i}`, rolle: null, tisch: null, zustand: "arbeitet", taetigkeit: "schreibt", seit: NOW }));
  const { people } = scene({ personen: guests, rollen: [], godot: [], team: null });
  const sides = new Map(people.map(({ member }) => [member.place, anchor(view, people, member).side]));
  for (const { id } of MEETING_SEATS) assert.equal(sides.get(id), Number(id.split("_")[1]) >= 7 ? 0.5 : 0, id);
});

test("wer einen Zettel aufhängt, verdeckt ihn nicht mit seinem Schild", () => {
  const state = { ...office, godot: [] };
  const { people } = scene(state, "light", (crew) => {
    crew.errands.hang("a", "neu");
    for (let frame = 0; crew.members.get("a").act !== "haengt_auf" && frame < 900; frame += 1) crew.step(1 / 60);
  });
  const { x, y } = anchor(view, people, office.personen[0]);
  const s = (x - view.left) / view.scale;
  assert.ok(s > BOARD.from && s < BOARD.to, "es hängt beim Brett");
  // Die Wand fällt nach rechts ab: Die Ecke unten links kommt dem Brett am nächsten.
  assert.ok(y < project(view, s - 90 / view.scale, 0, BOARD.top)[1]);
});

test("am Testrechner und am Renderplatz verdeckt das Schild weder Schirme noch Büroname noch Menschen", () => {
  const working = (id, taetigkeit) => ({ id, rolle: id, tisch: id, zustand: "arbeitet", taetigkeit, seit: NOW, last: null });
  const state = {
    ...office,
    personen: [working("spiel", "testet"), working("tester", "testet"), working("grafik", "rendert")],
    godot: [{ platz: 1, person: "spiel" }, { platz: 2, person: "tester" }],
  };
  // Umrisse als Ecken im Raum: die drei Schirme und das Büroschild an der Wand
  const flat = (from, to, y, low, high) => [[from, y, low], [to, y, low], [to, y, high], [from, y, high]];
  const screens = [flat(1.54, 2.56, 0.23, 1.03, 1.64), flat(3.24, 4.26, 0.23, 1.03, 1.64), flat(1.15, 2.35, 0.22, 0.9, 1.58).map(([y, x, z]) => [x, y, z])];
  const name = flat(SIGN.from, SIGN.to, 0, SIGN.bottom, SIGN.top);
  for (const [width, height, labels] of [[1920, 998, [[80, 40], [168, 40]]], [1280, 676, [[70, 38], [118, 38]]]]) {
    const seen = viewOf(width, height, { top: 8, right: 12, bottom: 34, left: 12 });
    const crew = new Crew();
    crew.show(state, NOW);
    const { people } = compose(seen, "light", state, crew, new Map(state.personen.map((one) => [one.id, look(one)])));
    assert.deepEqual(people.map(({ member }) => member.place).sort(), ["render", "test_1", "test_2"]);
    const bodies = people.map(({ pose: { at: [x, y] } }) => {
      const [[across, top], [, feet]] = [project(seen, x, y, 1.62), project(seen, x, y)];
      const half = 0.25 * seen.scale;
      return [[across - half, top], [across + half, top], [across + half, feet], [across - half, feet]];
    });
    const outlines = [...screens, name].map((corners) => corners.map((corner) => project(seen, ...corner))).concat(bodies);
    for (const [wide, high] of labels) {
      for (const person of state.personen) {
        const { x, y, side } = anchor(seen, people, person);
        const left = x + (side - 0.5) * wide;
        const label = [[left, y - high], [left + wide, y - high], [left + wide, y], [left, y]];
        for (const [index, outline] of outlines.entries()) assert.ok(apart(label, outline), `${person.id}, ${width} breit, Schild ${wide}: ${index}`);
      }
    }
  }
});

test("eine Frage an den Nutzer hängt an keinem Tisch vor der Aufgabenwand oder dem Brett, auch mit drei Zeilen", () => {
  const personen = DESKS.map(({ id }) => ({ id, rolle: id, tisch: id, zustand: "wartet_auf_dich", taetigkeit: null, seit: NOW, last: null }));
  const { people } = scene({ personen, rollen: [], godot: [], team: null });
  const above = 46;
  const moved = new Set();
  for (const [width, height] of [[1920, 912], [1280, 570]]) {
    const seen = viewOf(width, height, { top: 8, right: 12, bottom: 34, left: 12 });
    for (const bubble of [{ width: 150, height: 33 }, { width: 210, height: 68 }, { width: 290, height: 68 }]) {
      for (const person of personen) {
        const point = anchor(seen, people, person);
        const shift = besideBoards(seen, point, bubble, above);
        if (shift) moved.add(person.id);
        const left = point.x - bubble.width / 2 + shift;
        assert.ok(left <= point.x + 0.1 * seen.scale + 1e-9 && left + bubble.width >= point.x - 0.1 * seen.scale - 1e-9, `${person.id}: die Blase bleibt beim Kopf`);
        for (let across = 0; across <= bubble.width; across += 5) {
          for (let up = 0; up <= bubble.height; up += 3) {
            assert.equal(boardAt(seen, [left + across, point.y - above - up]), null, `${person.id}, ${width} breit, Blase ${bubble.width}`);
          }
        }
      }
    }
  }
  assert.ok(moved.has("grafik"), "sitzt gleich neben der Aufgabenwand");
  assert.ok(!moved.has("tester"), "hat genug Platz");
});

test("wer neben jemandem steht oder einen festen Ort fürs Schild hat, dessen Blase rückt nicht noch einmal", () => {
  const [x, y] = project(view, 6, 0, 1);
  const bubble = { width: 200, height: 60 };
  assert.notEqual(besideBoards(view, { x, y, side: 0 }, bubble, 10), 0);
  assert.equal(besideBoards(view, { x, y, side: 0.5 }, bubble, 10), 0);
});

test("das Gesicht liegt unter dem Schild, mittig unter dem Punkt über dem Kopf", () => {
  for (const scale of [40, 80]) {
    const { left, top, width, height } = faceUnder({ scale, left: 0, top: 0 }, [300, 200]);
    assert.deepEqual([left + width / 2, top], [300, 200]);
    assert.ok(width >= 0.32 * scale && width < 0.6 * scale, "so breit wie ein Kopf, nicht wie ein Tisch");
    assert.ok(height >= 0.45 * scale && height < 0.7 * scale, "vom Scheitel bis zum Kinn");
  }
});

/** Zwei gewölbte Umrisse berühren sich nicht, wenn eine ihrer Kanten sie trennt. */
function apart(one, two) {
  return [one, two].some((shape) => shape.some(([x, y], index) => {
    const [nextX, nextY] = shape[(index + 1) % shape.length];
    const along = (points) => points.map(([a, b]) => (a - x) * (nextY - y) - (b - y) * (nextX - x));
    const [a, b] = [along(one), along(two)];
    return Math.max(...a) <= Math.min(...b) + 0.5 || Math.max(...b) <= Math.min(...a) + 0.5;
  }));
}
