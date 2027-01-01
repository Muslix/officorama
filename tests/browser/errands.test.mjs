import assert from "node:assert/strict";
import { test } from "node:test";

import { Crew } from "../../src/officorama/buero/adapters/static/room/crew.mjs";
import { DRINKING, HANGING, HURRIED, LAYING, MOST, TALK } from "../../src/officorama/buero/adapters/static/room/errands.mjs";
import { DESKS, GUEST_PLACE, isGuestPlace, isHelperSeat, PLACES } from "../../src/officorama/buero/adapters/static/room/floorplan.mjs";
import { chance } from "../../src/officorama/buero/adapters/static/room/motions.mjs";
import { placeOf } from "../../src/officorama/buero/adapters/static/room/paths.mjs";

const NOW = "2026-12-28T15:00:00+01:00";
const FRAME = 1 / 60;
const person = (id, tisch = id, values = {}) => ({ id, tisch, zustand: "arbeitet", taetigkeit: "schreibt", seit: NOW, nachrichten: [], ...values });
const gone = (id, values = {}) => person(id, id, { zustand: "weg", taetigkeit: "nichts", ...values });
const message = (von, an, text = `${von} an ${an}`, zeit = NOW) => ({ art: "nachricht", von, an, text, zeit });
const apart = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

/** Ein Büro, dem man etwas erzählen kann; `log` sagt, was wann gesprochen wurde. */
function opened(personen, godot = []) {
  const crew = new Crew();
  const office = { personen, godot };
  const world = {
    crew,
    log: [],
    member: (id) => crew.members.get(id),
    show(next = office.personen, places = office.godot) {
      Object.assign(office, { personen: next, godot: places });
      crew.show(office, NOW);
    },
    send: (...values) => crew.errands.send(message(...values)),
    run(seconds, each = () => {}) {
      for (let time = 0; time < seconds; time += FRAME) {
        const before = crew.errands.speeches();
        crew.step(FRAME);
        const said = crew.errands.speeches();
        for (const [id, text] of said) if (before.get(id) !== text) world.log.push({ id, text, at: crew.now });
        for (const [id, text] of before) if (said.get(id) !== text) world.log.findLast((entry) => entry.id === id && entry.text === text).until = crew.now;
        each();
      }
    },
    /** Läuft, bis etwas stimmt, und sagt, wie lange das gedauert hat. */
    until(what, most = 30) {
      const start = crew.now;
      while (!what()) {
        assert.ok(crew.now - start < most, `nach ${most} s noch nicht: ${what}`);
        world.run(FRAME / 2);
      }
      return crew.now - start;
    },
    home: (id) => {
      const { state, place, goal, visit } = crew.members.get(id);
      return state === "here" && !visit && place === goal.place;
    },
  };
  world.show();
  return world;
}
const said = ({ log }) => log.map(({ text }) => text);

test("wer schreibt, steht auf, geht hin, spricht, und der andere schaut auf; danach geht es zurück", () => {
  const office = opened([person("spiel"), person("grafik")]);
  office.send("spiel", "grafik", "Der Kran ist fertig");
  assert.equal(office.crew.errands.speeches().size, 0, "gesprochen wird erst am Tisch");
  office.until(() => office.log.length, 5);
  const [a, b] = ["spiel", "grafik"].map(office.member);
  assert.deepEqual([a.state, a.place], ["here", "besuch_grafik"]);
  assert.ok(apart(office.crew.position(a), office.crew.position(b)) < 0.8, "steht neben dem Stuhl");
  assert.deepEqual([...office.crew.errands.speeches()], [["spiel", "Der Kran ist fertig"]]);
  office.run(0.5);
  assert.deepEqual([a.act, b.act], ["spricht", "hoert_zu"]);
  office.until(() => office.home("spiel"));
  assert.ok(Math.abs(office.log[0].until - office.log[0].at - TALK) < 0.1);
  office.run(0.5);
  assert.deepEqual([a.act, b.act], ["schreibt", "schreibt"]);
});

test("schickt der Nutzer nur ein Bild, sagt er das", () => {
  const office = opened([person("a")]);
  office.crew.errands.send({ ...message("du", "a", ""), anhaenge: 1 });
  office.run(20);
  assert.deepEqual([...new Set(office.log.map(({ text }) => text))], ["Ein Anhang"]);
});

test("mehrere Empfänger ergeben einen Rundweg, ohne zwischendurch zurückzugehen", () => {
  const office = opened(["leitung", "industrie", "performance"].map((id) => person(id)));
  office.send("leitung", "industrie");
  office.run(2);
  office.send("leitung", "performance");
  const visited = new Set();
  office.until(() => office.log.length === 2, 25);
  office.run(1, () => visited.add(office.member("leitung").place));
  assert.deepEqual(said(office), ["leitung an industrie", "leitung an performance"]);
  assert.deepEqual([...visited], ["besuch_performance"]);
  assert.ok(office.log[0].until - office.log[0].at < HURRIED + 0.1, "wer noch weiter muss, fasst sich kürzer");
});

test("zwei schreiben einander gleichzeitig: Erst geht der eine, dann der andere, und niemand wartet ewig", () => {
  const office = opened([person("spiel"), person("tester")]);
  office.send("spiel", "tester");
  office.send("tester", "spiel");
  office.until(() => office.log.length === 1, 5);
  assert.equal(office.member("tester").place, "tester", "wer Besuch bekommt, bleibt");
  office.until(() => office.log.length === 2, 15);
  assert.equal(office.member("spiel").place, "spiel");
  office.until(() => office.home("spiel") && office.home("tester"), 15);
  assert.deepEqual(said(office), ["spiel an tester", "tester an spiel"]);
});

test("schreiben sich drei im Kreis, steht am Ende niemand an einem leeren Tisch", () => {
  const ids = ["spiel", "grafik", "tester"];
  const office = opened(ids.map((id) => person(id)));
  ids.forEach((id, index) => office.send(id, ids[(index + 1) % 3]));
  office.until(() => office.log.length === 3 && ids.every(office.home), 45);
  assert.deepEqual(said(office).sort(), ["grafik an tester", "spiel an grafik", "tester an spiel"]);
});

test("fünf Nachrichten in zehn Sekunden: höchstens drei Gänge vor sich, die ältesten fallen weg", () => {
  assert.equal(MOST, 3);
  const others = ["leitung", "grafik", "industrie", "performance", "tester"];
  const office = opened([person("spiel"), ...others.map((id) => person(id))]);
  for (const id of others) {
    office.send("spiel", id);
    const { visit, letters } = office.member("spiel");
    assert.ok(letters.length + (visit ? 1 : 0) <= MOST);
    office.run(2);
  }
  office.until(() => office.home("spiel") && !office.member("spiel").letters.length, 60);
  // Zur Leitung war er schon unterwegs; Grafik stand am längsten in der Schlange.
  assert.deepEqual(said(office), ["spiel an leitung", "spiel an performance", "spiel an tester"].filter((text) => said(office).includes(text)));
  assert.ok(office.log.length >= 3 && office.log.at(-1).text === "spiel an tester", said(office).join());
  assert.ok(!said(office).includes("spiel an grafik"));
});

test("ist der Empfänger unterwegs, wartet man an seinem Tisch, bis er wieder da ist", () => {
  const office = opened([person("spiel"), person("grafik"), person("tester")]);
  office.send("grafik", "tester");
  office.run(1);
  office.send("spiel", "grafik");
  office.until(() => office.member("spiel").place === "besuch_grafik", 6);
  assert.notEqual(office.member("grafik").place, undefined);
  assert.ok(!office.home("grafik"));
  let waited = 0;
  office.until(() => {
    if (!office.home("grafik")) waited += 1;
    return office.log.length === 2;
  }, 15);
  assert.ok(waited > 60, "eine Weile gewartet");
  assert.ok(office.home("grafik") && office.member("grafik").place === "grafik");
});

test("geht der Empfänger gerade an den Testrechner, geht man dorthin", () => {
  const people = [person("leitung"), person("spiel")];
  const office = opened(people);
  office.show(people, [{ platz: 1, person: "spiel" }]);
  office.run(1);
  assert.equal(office.member("spiel").state, "walking");
  office.send("leitung", "spiel");
  office.until(() => office.log.length === 1, 8);
  assert.deepEqual(["leitung", "spiel"].map((id) => office.member(id).place), ["besuch_test", "test_1"]);
  // Und andersherum: Er bricht auf, während man schon zu seinem Tisch unterwegs ist.
  const second = opened(people);
  second.send("leitung", "spiel");
  second.run(1);
  second.show(people, [{ platz: 1, person: "spiel" }]);
  second.until(() => second.log.length === 1, 10);
  assert.deepEqual(["leitung", "spiel"].map((id) => second.member(id).place), ["besuch_test", "test_1"]);
});

test("mitten im Gespräch steht der Empfänger nicht auf, sein Ziel vergisst er nicht", () => {
  const people = [person("leitung"), person("spiel")];
  const office = opened(people);
  office.send("leitung", "spiel");
  office.until(() => office.log.length === 1, 5);
  office.show(people, [{ platz: 2, person: "spiel" }]);
  office.run(TALK - 0.5, () => assert.equal(office.member("spiel").place, "spiel"));
  office.until(() => office.member("spiel").place === "test_2", 6);
});

test("wer zuhört, wendet sich nicht ab, auch wenn er selbst eine Nachricht hat und woanders gebraucht wird", () => {
  const people = [person("leitung"), person("spiel"), person("tester")];
  const office = opened(people);
  office.send("leitung", "spiel");
  office.until(() => office.log.length === 1, 5);
  office.run(1);
  office.send("spiel", "tester");
  office.show(people, [{ platz: 2, person: "spiel" }]);
  while (office.crew.errands.speeches().has("leitung")) {
    const { act, towards, visit } = office.member("spiel");
    assert.deepEqual([act, towards, visit], ["hoert_zu", "besuch_spiel", null]);
    office.run(FRAME / 2);
  }
  office.until(() => office.log.length === 2 && office.home("spiel"), 25);
  assert.deepEqual([said(office).at(-1), office.member("spiel").place], ["spiel an tester", "test_2"]);
});

test("endet die Sitzung des Absenders unterwegs, geht er sofort zur Tür; seine Nachrichten sagt niemand mehr", () => {
  for (const moment of [0.1, 1.2, 5]) {
    const office = opened([person("leitung"), person("tester")]);
    office.send("leitung", "tester");
    office.run(moment);
    office.send("leitung", "tester", "noch etwas");
    office.show([gone("leitung"), person("tester")]);
    office.run(FRAME);
    assert.equal(office.crew.errands.speeches().size, 0);
    office.until(() => !office.crew.members.has("leitung"), 6);
    assert.ok(said(office).length <= 1);
    office.run(1);
    assert.equal(office.member("tester").act, "schreibt");
  }
});

test("geht der Empfänger mitten im Gespräch, endet es", () => {
  const office = opened([person("leitung"), person("tester")]);
  office.send("leitung", "tester");
  office.until(() => office.log.length === 1, 5);
  office.show([person("leitung"), gone("tester")]);
  office.run(FRAME);
  assert.equal(office.crew.errands.speeches().size, 0);
  office.until(() => office.home("leitung") && !office.crew.members.has("tester"), 8);
});

test("ist der Empfänger nicht da, liegt danach ein Zettel auf seinem Tisch, bis er wieder sitzt", () => {
  const office = opened([person("spiel"), gone("tester")]);
  const notes = () => office.crew.errands.notes(office.crew.now).get("tester") ?? 0;
  // Der Stand mit der Nachricht kommt vor dem Ereignis: Der Zettel darf nicht schon vorher daliegen.
  office.show([person("spiel"), gone("tester", { nachrichten: [message("spiel", "tester")] })]);
  office.run(0.1, () => assert.equal(notes(), 0));
  office.send("spiel", "tester");
  office.until(() => office.member("spiel").place === "besuch_tester", 5);
  assert.equal(notes(), 0);
  office.run(0.5);
  assert.equal(office.member("spiel").act, "legt_hin");
  office.run(LAYING);
  assert.equal(notes(), 1);
  assert.equal(office.log.length, 0, "zu einem leeren Stuhl spricht niemand");
  office.until(() => office.home("spiel"), 6);
  office.show([person("spiel"), person("tester")]);
  office.run(1);
  assert.equal(notes(), 1, "noch unterwegs von der Tür");
  office.until(() => office.home("tester"), 6);
  assert.equal(notes(), 0);
});

test("geht der Empfänger, während jemand zu ihm unterwegs ist oder noch andere besucht, liegt danach genau ein Zettel da", () => {
  const LEFT = "2026-12-28T15:00:01+01:00";
  const notes = (office) => office.crew.errands.notes(office.crew.now).get("tester") ?? 0;
  // Geschrieben ist die Nachricht, bevor er ging: Im Stand zählt sie deshalb nicht zu denen seit dem Weggehen.
  const left = gone("tester", { seit: LEFT, nachrichten: [message("spiel", "tester")] });
  for (const first of [[], ["grafik"], ["grafik", "leitung"]]) {
    const office = opened([person("spiel"), person("grafik"), person("leitung"), person("tester")]);
    const others = [person("spiel"), person("grafik"), person("leitung")];
    for (const id of [...first, "tester"]) office.send("spiel", id);
    office.run(1);
    office.show([...others, left]);
    office.until(() => office.member("spiel").act === "legt_hin", 40);
    assert.equal(notes(office), 0, "noch in der Hand");
    office.until(() => office.home("spiel"), 10);
    assert.equal(notes(office), 1);
    assert.equal(office.log.length, first.length, "zum leeren Stuhl spricht niemand");
    office.show([...others, left]);
    office.run(1);
    assert.equal(notes(office), 1, "ein neuer Stand nimmt ihn nicht weg");
    office.show([...others, person("tester")]);
    office.until(() => office.home("tester"), 8);
    assert.equal(notes(office), 0);
  }
});

test("kommen Nachricht und Weggehen zusammen, liegt der Zettel auch da, wenn niemand mehr hingeht", () => {
  const left = gone("tester", { seit: "2026-12-28T15:00:01+01:00", nachrichten: [message("spiel", "tester")] });
  const notes = (office) => office.crew.errands.notes(office.crew.now).get("tester") ?? 0;
  const ends = [
    (office) => office.crew.settle(),
    (office) => office.show([gone("spiel"), left]),
    (office) => office.until(() => office.home("spiel") && !office.member("spiel").letters.length, 15),
  ];
  for (const end of ends) {
    const office = opened([person("spiel"), person("tester")]);
    office.show([person("spiel"), left]);
    office.send("spiel", "tester");
    office.run(0.7);
    assert.equal(notes(office), 0, "noch in der Hand");
    end(office);
    office.run(FRAME);
    assert.equal(notes(office), 1);
  }
});

test("geht der Empfänger ein zweites Mal, liegen die Zettel vom ersten Mal nicht wieder da", () => {
  const office = opened([person("spiel"), gone("tester", { nachrichten: [message("spiel", "tester")] })]);
  const notes = () => office.crew.errands.notes(office.crew.now).get("tester") ?? 0;
  assert.equal(notes(), 1);
  // Bei verdecktem Fenster kommen Stände an, ohne dass jemand einen Schritt macht.
  office.show([person("spiel"), person("tester")]);
  office.show([person("spiel"), gone("tester", { seit: "2026-12-28T16:00:00+01:00", nachrichten: [message("spiel", "tester")] })]);
  office.crew.settle();
  assert.equal(notes(), 0);
});

test("Nachrichten aus derselben Sekunde sind je ein eigener Zettel, und jeder liegt da, sobald er hingelegt ist", () => {
  const letters = [message("spiel", "tester", "eins"), message("spiel", "tester", "zwei"), message("spiel", "grafik", "drei")];
  const away = ["tester", "grafik"].map((id) => gone(id, { nachrichten: letters.filter(({ an }) => an === id) }));
  assert.deepEqual([...opened([person("spiel"), ...away]).crew.errands.notes(0)], [["tester", 2], ["grafik", 1]]);
  const office = opened([person("spiel"), gone("tester"), gone("grafik")]);
  office.show([person("spiel"), ...away]);
  for (const { von, an, text } of letters) office.send(von, an, text);
  const seen = [];
  office.until(() => {
    const count = [...office.crew.errands.notes(office.crew.now).values()].reduce((sum, value) => sum + value, 0);
    if (seen.at(-1) !== count) seen.push(count);
    return office.home("spiel") && !office.member("spiel").letters.length;
  }, 30);
  assert.deepEqual(seen, [0, 1, 2, 3]);
});

test("beim Öffnen der Seite liegen die Zettel schon da, aber nur die seit dem Weggehen", () => {
  const early = "2026-12-28T14:00:00+01:00";
  const letters = [message("grafik", "tester"), message("spiel", "tester"), message("spiel", "tester", "früher", early), message("tester", "spiel")];
  const office = opened([person("spiel"), gone("tester", { nachrichten: letters }), gone("fort", { tisch: null, nachrichten: [message("spiel", "fort")] })]);
  assert.deepEqual([...office.crew.errands.notes(0)], [["tester", 2]]);
});

test("niemand geht los: für einen Fremden, an Unbekannte, an sich selbst, ohne Tisch oder ohne Platz", () => {
  const crowd = Array.from({ length: 11 }, (_, index) => person(`gast_${index}`, null));
  const office = opened([person("spiel"), gone("fort", { tisch: null }), ...crowd]);
  for (const [von, an] of [["wer?", "spiel"], ["spiel", "*"], ["spiel", "du"], ["spiel", "spiel"], ["spiel", "fort"], ["spiel", "gast_10"], ["fort", "spiel"], ["du", "*"], ["du", "fort"], ["du", "gast_10"]]) office.send(von, an);
  office.run(3, () => assert.equal(office.member("spiel").place, "spiel"));
  assert.equal(office.member("spiel").letters.length, 0);
  assert.equal(office.crew.errands.notes(office.crew.now).size, 0);
  assert.equal(office.member("du"), undefined, "auch der Nutzer kommt dafür nicht herein");
});

test("schreibt der Nutzer, kommt er zur Tür herein, sagt es am Tisch und geht wieder", () => {
  const office = opened([person("spiel"), person("grafik")]);
  office.send("du", "spiel", "Nimm Grün");
  assert.equal(office.crew.visible().length, 2, "zuerst steht er noch vor der Tür");
  let open = 0;
  office.until(() => (open = Math.max(open, office.crew.door)) && office.log.length, 6);
  const you = office.member("du");
  assert.ok(open > 0.9, "die Tür geht für ihn auf");
  assert.deepEqual([you.place, you.bag, office.log[0].id], ["besuch_spiel", false, "du"]);
  office.run(1);
  assert.deepEqual([you.act, office.member("spiel").act, office.member("grafik").act], ["spricht", "hoert_zu", "schreibt"]);
  assert.equal(office.crew.errands.partner(office.member("spiel")), "du");
  office.show();
  assert.ok(office.member("du").goal, "ein neuer Stand schickt ihn nicht weg, auch wenn er darin nicht vorkommt");
  office.until(() => !office.member("du"), 15);
  assert.ok(Math.abs(office.log[0].until - office.log[0].at - TALK) < 0.1);
  assert.ok(["spiel", "grafik"].every(office.home));
});

test("schreibt der Nutzer gleich noch einmal, geht er weiter oder kehrt auf dem Weg hinaus um", () => {
  const office = opened(["leitung", "spiel", "grafik"].map((id) => person(id)));
  office.send("du", "spiel", "eins");
  office.send("du", "grafik", "zwei");
  office.until(() => office.log.length === 2, 25);
  office.until(() => office.member("du").state === "walking", 15);
  office.run(0.4);
  office.send("du", "leitung", "drei");
  const before = office.member("du");
  office.until(() => office.log.length === 3, 8);
  assert.equal(office.member("du"), before, "derselbe Besuch, ohne vorher hinauszugehen");
  office.until(() => !office.member("du"), 15);
  assert.deepEqual(said(office), ["eins", "zwei", "drei"]);
});

test("sagt der Nutzer allen dasselbe, geht er zu einem, und alle schauen auf", () => {
  const office = opened([person("spiel"), person("grafik"), person("tester", "tester", { zustand: "wartet_auf_dich" }), person("industrie", "industrie", { zustand: "hold" })]);
  for (const id of ["spiel", "grafik", "tester", "industrie"]) office.send("du", id, "Feierabend!");
  office.until(() => office.log.length, 6);
  office.run(1);
  const acts = ["spiel", "grafik", "tester", "industrie"].map((id) => office.member(id).act);
  assert.deepEqual(acts, ["hoert_zu", "hoert_zu", "meldet", "haelt"], "wer sich meldet oder angehalten ist, bleibt dabei");
  const partners = ["du", "spiel", "grafik"].map((id) => office.crew.errands.partner(office.member(id)));
  assert.deepEqual(partners, ["spiel", "du", null]);
  office.until(() => !office.member("du"), 20);
  office.run(1);
  assert.equal(office.log.length, 1);
  assert.deepEqual([office.member("spiel").act, office.member("grafik").act], ["schreibt", "schreibt"]);
});

test("ist jemand nicht da, legt ihm der Nutzer einen Zettel hin", () => {
  const office = opened([person("spiel"), gone("tester")]);
  office.send("du", "tester", "Feierabend!");
  office.send("du", "spiel", "Feierabend!");
  office.until(() => !office.member("du"), 30);
  assert.deepEqual([...office.crew.errands.notes(office.crew.now)], [["tester", 1]]);
  assert.deepEqual(said(office), ["Feierabend!"]);
});

test("ohne Bewegung oder nach einer Lücke steht der Nutzer nicht mehr im Raum", () => {
  const office = opened([person("spiel")]);
  office.send("du", "spiel");
  office.run(3);
  office.crew.settle();
  assert.equal(office.member("du"), undefined);
  assert.ok(office.home("spiel"));
});

test("die Sprechblase bleibt, solange die Maus darauf steht, aber nicht länger als die Sitzung", () => {
  const office = opened([person("spiel"), person("grafik")]);
  office.send("spiel", "grafik");
  office.until(() => office.log.length === 1, 5);
  office.crew.errands.reading = "spiel";
  office.run(TALK * 2);
  assert.equal(office.crew.errands.speeches().size, 1);
  office.crew.errands.reading = null;
  office.run(FRAME);
  assert.equal(office.crew.errands.speeches().size, 0);
  office.send("spiel", "grafik");
  office.until(() => office.log.length === 2, 10);
  office.crew.errands.reading = "spiel";
  office.show([gone("spiel"), person("grafik")]);
  office.run(FRAME);
  assert.deepEqual([office.crew.errands.speeches().size, office.crew.errands.reading], [0, null]);
});

test("wer auf den Nutzer wartet, hebt die Hand weiter, auch wenn jemand mit ihm spricht oder er selbst am Tisch wartet", () => {
  const waits = { zustand: "wartet_auf_dich" };
  const office = opened([person("spiel"), person("grafik", "grafik", waits), person("tester")]);
  office.send("spiel", "grafik");
  office.until(() => office.log.length === 1, 5);
  office.run(1);
  assert.equal(office.member("grafik").act, "meldet");
  const second = opened([person("spiel"), person("grafik"), person("tester")]);
  second.send("grafik", "tester");
  second.run(1);
  second.send("spiel", "grafik");
  second.show([person("spiel", "spiel", waits), person("grafik"), person("tester")]);
  second.until(() => second.member("spiel").place === "besuch_grafik", 6);
  second.run(0.5);
  assert.equal(second.member("spiel").act, "meldet");
});

/** Ein Büro mit schwarzem Brett. `pin` hängt Zettel ans Board, je einen von `ids`, `hung` sagt, wie viele zu sehen sind. */
function withBoard(...personen) {
  const office = opened(personen);
  const wissen = [];
  const show = (people = personen) => office.crew.show({ personen: people, godot: [], board: { beitraege_offen: 0, beitraege: [] }, kanban: { karten: [], fragen: [], wissen: [...wissen] } }, NOW);
  const write = (id) => wissen.push({ nummer: wissen.length + 1, ueberholt: false, von: { id, name: id, rolle: id } });
  write("spiel");
  show();
  return Object.assign(office, {
    update: show,
    pin(...ids) {
      ids.forEach(write);
      show();
    },
    hung: () => office.crew.pinned.visible(office.crew.now).length,
  });
}

test("kommt ein Zettel dazu, geht die Person zum Brett und hängt ihn auf; danach arbeitet sie weiter", () => {
  const office = withBoard(person("spiel"), person("grafik"));
  assert.equal(office.hung(), 1);
  office.pin("spiel");
  office.until(() => office.member("spiel").act === "haengt_auf");
  assert.equal(office.member("spiel").place, "brett");
  assert.equal(office.hung(), 1, "sie hat ihn noch in der Hand");
  const began = office.crew.now;
  office.until(() => office.hung() === 2, HANGING);
  assert.equal(office.member("spiel").place, "brett");
  office.until(() => !office.member("spiel").visit, HANGING);
  assert.ok(Math.abs(office.crew.now - began - HANGING) < 0.4);
  office.until(() => office.home("spiel"));
  assert.ok(office.home("grafik"));
  assert.deepEqual(office.log, []);
});

test("zwei Zettel hängt eine Person nacheinander auf, ohne zwischendurch zurückzugehen; vor dem Brett steht immer nur eine", () => {
  const office = withBoard(person("spiel"), person("grafik"));
  office.pin("spiel", "spiel", "grafik");
  let left = false;
  office.until(() => {
    const at = ["spiel", "grafik"].filter((id) => office.member(id).state === "here" && office.member(id).place === "brett");
    assert.ok(at.length < 2);
    if (office.hung() === 2 && office.member("spiel").state === "walking") left = true;
    return office.hung() === 4;
  }, 60);
  assert.equal(left, false);
});

test("ist niemand da, der ihn aufhängen kann, hängt der Zettel gleich", () => {
  const office = withBoard(person("spiel"), gone("grafik"));
  office.pin("du");
  assert.equal(office.hung(), 2);
  office.pin("grafik");
  assert.equal(office.hung(), 3);
  office.pin("fremd");
  assert.equal(office.hung(), 4);
  assert.ok(office.home("spiel"));
});

test("endet die Sitzung auf dem Weg zum Brett oder kommen zu viele Gänge dazwischen, hängt der Zettel trotzdem", () => {
  const office = withBoard(person("spiel"), person("grafik"));
  office.pin("spiel");
  office.run(2);
  assert.equal(office.hung(), 1);
  office.update([gone("spiel"), person("grafik")]);
  office.run(0.1);
  assert.equal(office.hung(), 2);
  const busy = withBoard(person("spiel"), person("grafik"));
  busy.pin(...Array(5).fill("spiel"));
  assert.equal(busy.hung(), 1 + 5 - MOST);
  busy.until(() => busy.hung() === 6, 60);
});

test("ohne Bewegung hängt ein neuer Zettel sofort, und niemand geht", () => {
  const office = withBoard(person("spiel"));
  office.pin("spiel");
  office.crew.settle();
  assert.equal(office.hung(), 2);
  assert.ok(office.home("spiel"));
});

test("ohne Bewegung und nach einer Pause ist jeder Gang erledigt und jeder Zettel da", () => {
  const letters = [message("spiel", "tester")];
  const office = opened([person("spiel"), person("grafik"), gone("tester")]);
  office.show([person("spiel"), person("grafik"), gone("tester", { nachrichten: letters })]);
  office.send("spiel", "tester");
  office.send("grafik", "spiel");
  office.run(1.5);
  office.crew.settle();
  assert.ok(office.home("spiel") && office.home("grafik"));
  assert.deepEqual([...office.crew.errands.notes(office.crew.now)], [["tester", 1]]);
  office.run(3, () => assert.ok(office.home("spiel") && office.home("grafik")));
});

test("nach dem Zuhören geht die Arbeit dort weiter, wo sie war", () => {
  const office = opened([person("spiel"), person("grafik", "grafik", { taetigkeit: "fasst_zusammen" })]);
  office.run(3);
  const { began } = office.member("grafik");
  office.send("spiel", "grafik");
  office.until(() => office.member("grafik").act === "hoert_zu", 6);
  office.until(() => office.member("grafik").act === "fasst_zusammen", 12);
  assert.equal(office.member("grafik").began, began);
});

test("zu jedem Platz gibt es einen Ort für Besuch: nah genug zum Reden, aber nicht im Weg", () => {
  for (const { id, at } of PLACES) {
    // Mit einem Helfer spricht nur, wer ihn geschickt hat, und der sitzt schon am Tisch dahinter.
    if (isGuestPlace(id) || isHelperSeat(id) || ["aufgabenwand", "brett", "tuer"].includes(id)) continue;
    const spot = placeOf(GUEST_PLACE.get(id));
    const away = apart(at, spot.at);
    assert.ok(away > 0.6 && away < 1.8, `${id}: ${away}`);
  }
});

/** Zehn Minuten, in denen ständig jemand schreibt, geht und kommt; mit `board` bringt oft jemand auch einen Zettel ans Brett, mit `you` schreibt auch der Nutzer, manchmal allen. */
function restless({ board = false, you = false }) {
  const people = DESKS.map(({ id }) => person(id));
  const places = [{ platz: 1, person: null }, { platz: 2, person: null }];
  const office = opened(people, places);
  const pick = (seed, second) => people[Math.floor(chance(seed, second) * people.length)];
  const since = new Map();
  let before = new Map();
  for (let second = 0; second < 600; second += 1) {
    const [from, to, who] = [pick(3, second), pick(5, second), pick(9, second)];
    if (second < 560 && second % 3 === 0) office.send(from.id, to.id, `${second}`);
    if (board && second < 560 && second % 11 === 0) office.crew.errands.hang(to.id, `Zettel ${second}`);
    if (you && second < 560 && second % 7 === 0) office.send("du", pick(17, second).id, `du ${second}`);
    if (you && second < 560 && second % 90 === 45) for (const { id } of people) office.send("du", id, `alle ${second}`);
    if (second < 560 && second % 4 === 0) {
      const what = chance(13, second);
      for (const place of places) if (place.person === who.id) place.person = null;
      Object.assign(who, { zustand: what < 0.3 ? "weg" : what < 0.5 ? "frei" : "arbeitet", seit: what < 0.5 ? "2026-12-28T10:00:00+01:00" : NOW });
      if (what > 0.75) (places.find((place) => !place.person) ?? {}).person = who.id;
      office.show();
    }
    office.run(1 - FRAME / 2, () => {
      const all = office.crew.visible();
      const now = new Map(all.map((member) => [member.id, office.crew.pose(member).at]));
      for (const [id, at] of now) if (before.has(id)) assert.ok(apart(before.get(id), at) < 0.16, `${id} springt`);
      before = now;
      const standing = all.filter(({ state }) => state === "here").map(({ place }) => place);
      assert.equal(new Set(standing).size, standing.length, `zwei am selben Ort: ${standing}`);
      for (const { id, visit } of all) {
        // Der Nutzer geht von einem Besuch gleich zum nächsten, darum zählt jeder für sich.
        if (since.get(id)?.number !== visit?.number) since.set(id, { number: visit?.number, at: office.crew.now });
        assert.ok(!visit || office.crew.now - since.get(id).at < 75, `${id} hängt fest`);
      }
    });
  }
  office.until(() => !office.member("du"), 90);
  const rest = [...office.crew.members.values()].filter(({ id, goal }) => goal && !office.home(id));
  office.until(() => rest.every(({ id }) => office.home(id)), 60);
  assert.equal(office.crew.errands.carried(office.crew.now).size, 0, "jeder Zettel hängt");
  return office.log.length;
}

test("zehn geschwätzige Minuten: Niemand springt, niemand hängt fest, keine zwei stehen am selben Ort", () => {
  const talks = restless({});
  assert.ok(talks > 80, `${talks} Gespräche`);
});

test("auch wenn dabei ständig jemand ans Brett geht", () => {
  const talks = restless({ board: true });
  assert.ok(talks > 50, `${talks} Gespräche`);
});

test("auch wenn dabei der Nutzer ständig hereinkommt", () => {
  const talks = restless({ you: true });
  assert.ok(talks > 80, `${talks} Gespräche`);
});

const fresh = (values = {}, zeit = NOW) => person("spiel", "spiel", { frisch: { schritt: "frisch", zeit }, ...values });

test("ist der Kontext geleert, räumt die Person auf, holt Kaffee und setzt sich an denselben Tisch", () => {
  const office = opened([person("spiel"), person("grafik")]);
  const [before, spiel] = [office.member("grafik").act, office.member("spiel")];
  office.show([fresh(), person("grafik")]);
  office.until(() => spiel.act === "packt", 2);
  assert.equal(spiel.place, "spiel");
  office.until(() => spiel.act === "kaffee", 15);
  assert.match(spiel.place, /^kaffee_/);
  const drinking = office.until(() => spiel.place !== spiel.visit?.spot, DRINKING + 5);
  assert.ok(drinking >= DRINKING - 0.5);
  office.until(() => office.home("spiel"));
  assert.deepEqual([spiel.place, spiel.act], ["spiel", "schreibt"]);
  assert.equal(office.member("grafik").act, before, "die anderen arbeiten weiter");
  // Derselbe Stand noch einmal ist nichts Neues, das nächste Leeren schon.
  office.show([fresh(), person("grafik")]);
  office.run(3);
  assert.ok(office.home("spiel"));
  office.show([fresh({}, "2026-12-28T16:00:00+01:00"), person("grafik")]);
  office.until(() => spiel.act === "kaffee", 15);
});

test("beim Öffnen der Seite, für jemand Neues und ohne Platz holt niemand Kaffee", () => {
  const office = opened([fresh()]);
  office.run(3);
  assert.ok(office.home("spiel"));
  office.show([fresh(), person("grafik", "grafik", { frisch: { schritt: "frisch", zeit: NOW } })]);
  office.run(20);
  assert.ok(office.home("grafik"));
});

test("zwei holen sich an zwei Plätzen Kaffee, und wer schon dort steht, hat seinen", () => {
  const free = { zustand: "frei", seit: "2026-12-28T14:00:00+01:00" };
  const office = opened([person("spiel"), person("grafik"), person("industrie", "industrie", free)]);
  office.until(() => office.member("industrie").act === "kaffee");
  office.show([fresh(), person("grafik", "grafik", { frisch: { schritt: "frisch", zeit: NOW } }), person("industrie", "industrie", free)]);
  office.until(() => ["spiel", "grafik"].every((id) => office.member(id).act === "kaffee"));
  assert.equal(new Set(["spiel", "grafik", "industrie"].map((id) => office.member(id).place)).size, 3);
});

test("wer etwas meldet, steckt einen Zettel in den Kasten am schwarzen Brett und geht zurück", () => {
  const { crew, ...world } = opened([person("a", "spiel"), person("b", "grafik")]);
  const board = (...von) => ({ beitraege_offen: 0, beitraege: von.map((who, index) => ({ nummer: index + 1, von: who })) });
  const show = (beitraege, wissen = null) => crew.show({ personen: [person("a", "spiel"), person("b", "grafik")], godot: [], board: beitraege, kanban: wissen && { karten: [], fragen: [], wissen } }, NOW);
  show(board("b"));
  world.run(1);
  assert.equal(crew.members.get("b").visit, null, "was beim Öffnen schon da ist, trägt niemand hin");
  show(board("b", "a", "du"));
  world.until(() => crew.members.get("a").act === "legt_hin");
  assert.equal(crew.members.get("a").place, "brett");
  world.until(() => crew.members.get("a").place === "spiel" && crew.members.get("a").state === "here");
  assert.equal(crew.members.get("a").letters.length, 0, "und nur einmal");
});

test("wer für denselben Fund schon einen Zettel ans Brett hängt, geht nicht zweimal", () => {
  const { crew, ...world } = opened([person("a", "spiel")]);
  const state = (beitraege, wissen) => ({ personen: [person("a", "spiel")], godot: [], board: { beitraege_offen: 0, beitraege }, kanban: { karten: [], fragen: [], wissen } });
  crew.show(state([], []), NOW);
  crew.show(state([{ nummer: 1, von: "a" }], [{ nummer: 4, ueberholt: false, von: { id: "a", name: "A", rolle: "Spiel" } }]), NOW);
  world.run(FRAME);
  const { visit, letters } = crew.members.get("a");
  assert.deepEqual([visit, ...letters].filter(Boolean).map(({ pin }) => pin), ["wissen:4"]);
});
