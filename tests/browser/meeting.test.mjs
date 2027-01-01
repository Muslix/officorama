import assert from "node:assert/strict";
import { test } from "node:test";

import { Crew } from "../../src/officorama/buero/adapters/static/room/crew.mjs";
import { DESKS, MEETING_SEATS } from "../../src/officorama/buero/adapters/static/room/floorplan.mjs";
import { BREATH, GATHERING, LONGEST, programme, readingTime, SHAKE } from "../../src/officorama/buero/adapters/static/room/meeting.mjs";

const NOW = "2026-12-28T15:00:00+01:00";
const FRAME = 1 / 60;
const ROLES = ["leitung", "spiel", "grafik", "tester"];
const person = (id, tisch = id, values = {}) => ({ id, tisch, zustand: "arbeitet", taetigkeit: "schreibt", seit: NOW, nachrichten: [], ...values });
const speech = (rolle, text, art = "rueckblick", id = rolle) => ({ rolle, person: id, art, text });
const VERDICT = speech("Prüfer", "Die letzte Änderung wirkt.", "urteil", null);
const DECISION = speech("leitung", "Fertig ist erst, was nach dem Laden noch geht.", "aenderung");
const review = (beitraege, values = {}) => ({ nummer: 2, datum: "28.12.2026", aenderung: DECISION.text, lief_gut: "", lief_schlecht: "", beitraege, ...values });
const WHOLE = review([VERDICT, speech("spiel", "Ich habe den Kran zu früh fertig gemeldet."), speech("grafik", "Ich frage nächstes Mal früher."), speech("tester", null), DECISION]);
const STOOLS = MEETING_SEATS.map(({ id }) => id);

/** Ein Büro mit einem Rückblick; `log` sagt, was wann gesagt wurde, `turns`, wer laut Leiste dran war. */
function opened(rueckblick = WHOLE, personen = ROLES.map((id) => person(id))) {
  const crew = new Crew();
  const world = {
    crew,
    log: [],
    turns: [],
    team: { rueckblick: null },
    member: (id) => crew.members.get(id),
    show(people = personen) {
      personen = people;
      crew.show({ personen: people, godot: [], team: world.team }, NOW);
    },
    /** Der Stand mit dem neuen Rückblick kommt kurz vor dem Ereignis, wie vom Server. */
    begin(fresh = true) {
      world.team = { ...world.team, rueckblick };
      world.show();
      crew.meet(rueckblick, fresh);
    },
    step() {
      crew.step(FRAME);
      const [said] = crew.speeches();
      const last = world.log.at(-1);
      if (said && (last?.text !== said[1] || last.until)) world.log.push({ id: said[0], text: said[1], at: crew.now });
      else if (!said && last && !last.until) last.until = crew.now;
      const role = crew.meeting?.status().role;
      if (role && world.turns.at(-1) !== role) world.turns.push(role);
    },
    run(seconds, each = () => {}) {
      for (let time = 0; time < seconds; time += FRAME) {
        world.step();
        each();
      }
    },
    until(what, most = LONGEST) {
      const start = crew.now;
      while (!what()) {
        assert.ok(crew.now - start < most, `nach ${most} s noch nicht: ${what}`);
        world.step();
      }
      return crew.now - start;
    },
    pins: () => crew.pinned.visible(crew.now).map(({ key }) => key),
    home: (id) => world.member(id).state === "here" && world.member(id).place === id,
  };
  world.show();
  return world;
}
const over = ({ crew }) => crew.meeting === null;
const said = ({ log }) => log.map(({ id, text }) => [id, text]);

test("alle kommen an den Tisch und sprechen der Reihe nach, zuletzt die Leitung; dann geht jeder an seinen Platz", () => {
  const office = opened();
  office.begin();
  assert.deepEqual(office.crew.meeting.status(), { number: 2, turn: 0, turns: 5, role: "", person: null, paused: false });
  office.until(() => office.crew.meeting.status().turn === 1, GATHERING + 1);
  for (const id of ROLES) assert.ok(STOOLS.includes(office.member(id).place), `${id} sitzt am Tisch`);
  assert.equal(new Set(ROLES.map((id) => office.member(id).place)).size, 4, "jeder auf einem eigenen Hocker");
  office.until(() => over(office));
  assert.deepEqual(said(office), [
    ["leitung", "Prüfer lässt ausrichten: Die letzte Änderung wirkt."], ["spiel", "Ich habe den Kran zu früh fertig gemeldet."],
    ["grafik", "Ich frage nächstes Mal früher."], ["leitung", DECISION.text],
  ]);
  assert.deepEqual(office.turns, ["Prüfer", "spiel", "grafik", "tester", "leitung"]);
  office.until(() => ROLES.every(office.home), 20);
});

test("jeder Satz steht so lange, wie man zum Lesen braucht", () => {
  const office = opened();
  office.begin();
  office.until(() => over(office));
  for (const { text, at, until } of office.log) {
    const written = text.replace("Prüfer lässt ausrichten: ", "");
    assert.ok(Math.abs(until - at - readingTime(written)) < 0.1, `${text}: ${until - at}`);
  }
  assert.ok(readingTime("Kurz.") >= 1.5 && readingTime("x".repeat(170)) > 11);
});

test("auch bei vielen langen Sätzen dauert alles zusammen höchstens 90 Sekunden", () => {
  const long = review([VERDICT, ...DESKS.flatMap(({ id }) => [speech(id, "Das war ein langer Tag. ".repeat(12))]), DECISION]);
  const office = opened(long, DESKS.map(({ id }) => person(id)));
  office.begin();
  const start = office.crew.now;
  office.until(() => over(office));
  office.until(() => DESKS.every(({ id }) => office.home(id)), GATHERING + 3);
  assert.ok(office.crew.now - start <= LONGEST, `${office.crew.now - start} s`);
  assert.equal(new Set(office.turns).size, DESKS.length + 1, "trotzdem kommt jeder dran");
  assert.ok(programme(WHOLE).every(({ text, lasts }) => lasts === (text ? readingTime(text) : SHAKE) + BREATH), "ein kurzes wird nicht gestreckt");
});

test("wer nichts Neues hat, schüttelt den Kopf; die anderen schauen zu dem, der dran ist", () => {
  const office = opened();
  office.begin();
  office.until(() => office.crew.meeting.status().role === "tester");
  office.run(0.5);
  assert.equal(office.member("tester").act, "verneint");
  assert.equal(office.crew.speeches().size, 0);
  assert.deepEqual([office.member("spiel").act, office.member("spiel").towards], ["hoert_zu", office.member("tester").place]);
});

test("hat niemand etwas zu sagen, ist es kurz und trotzdem vollständig", () => {
  const office = opened(review(ROLES.map((id) => speech(id, null)), { aenderung: "" }));
  office.begin();
  const took = office.until(() => over(office));
  assert.ok(took < GATHERING + 4 * (SHAKE + BREATH) + 0.5, `${took} s`);
  assert.deepEqual([office.log, office.turns, office.pins()], [[], ROLES, []]);
});

test("ohne einen einzigen Beitrag ist es gleich wieder vorbei", () => {
  assert.deepEqual(programme(null), []);
  const office = opened(review([], { aenderung: "" }));
  office.begin();
  assert.ok(office.until(() => over(office)) <= GATHERING + 0.1);
  office.until(() => ROLES.every(office.home), 20);
});

test("fehlt eine Rolle, liest die Leitung ihren Satz vor; hatte sie nichts zu sagen, fällt sie weg", () => {
  const office = opened(WHOLE, ["leitung", "spiel"].map((id) => person(id)));
  office.begin();
  office.until(() => over(office));
  assert.deepEqual(said(office)[2], ["leitung", "grafik lässt ausrichten: Ich frage nächstes Mal früher."]);
  assert.ok(!office.turns.includes("tester"));
});

test("leitet es der Prüfer, liest er für Fehlende vor und nicht, wer die Änderung sonst ansagt", () => {
  const chair = speech("Prüfer", "Drei Konflikte beim Pushen.", "zusammenfassung", "tester");
  const office = opened(review([speech("grafik", "Ich frage nächstes Mal früher."), chair, DECISION]), ["leitung", "tester"].map((id) => person(id)));
  office.begin();
  office.until(() => over(office));
  assert.deepEqual(said(office)[0], ["tester", "grafik lässt ausrichten: Ich frage nächstes Mal früher."]);
});

test("fehlt auch die Leitung, liest jemand am Tisch vor; ist niemand da, fällt es aus", () => {
  const office = opened(WHOLE, [person("spiel")]);
  office.begin();
  office.until(() => over(office));
  assert.deepEqual(said(office).at(-1), ["spiel", `leitung lässt ausrichten: ${DECISION.text}`]);
  const empty = opened(WHOLE, [person("spiel", "spiel", { zustand: "weg", taetigkeit: "nichts" })]);
  empty.begin();
  empty.step();
  assert.ok(over(empty));
});

test("das Urteil „nicht messbar“ wird gesagt wie jedes andere", () => {
  const office = opened(review([speech("Prüfer", "Ob die letzte Änderung wirkt, ist nicht messbar: Es gab zu wenig Fälle.", "urteil", "tester"), DECISION]));
  office.begin();
  office.until(() => over(office));
  assert.deepEqual(said(office)[0], ["tester", "Ob die letzte Änderung wirkt, ist nicht messbar: Es gab zu wenig Fälle."]);
});

test("eine Nachricht während des Meetings unterbricht es nicht; hingegangen wird danach", () => {
  const office = opened();
  office.begin();
  office.until(() => office.crew.meeting.status().role === "spiel");
  office.crew.errands.send({ art: "nachricht", von: "grafik", an: "spiel", text: "Der Leuchtturm ist blau", zeit: NOW });
  office.until(() => over(office));
  assert.ok(!said(office).some(([, text]) => text === "Der Leuchtturm ist blau"));
  assert.equal(office.log.length, 4, "gesagt wurde alles");
  office.until(() => office.crew.speeches().get("grafik") === "Der Leuchtturm ist blau", 20);
  assert.equal(office.member("grafik").place, "besuch_spiel");
});

test("wer weiterarbeitet, sitzt trotzdem am Tisch; wer sich beim Nutzer meldet, meldet sich auch dort", () => {
  const office = opened();
  office.begin();
  office.until(() => office.crew.meeting.status().turn === 1, GATHERING + 1);
  const stool = office.member("spiel").place;
  office.show(ROLES.map((id) => person(id, id, id === "spiel" ? { taetigkeit: "liest" } : id === "grafik" ? { zustand: "wartet_auf_dich", taetigkeit: "wartet" } : {})));
  office.run(2);
  assert.equal(office.member("spiel").place, stool);
  assert.equal(office.member("grafik").act, "meldet");
  office.until(() => over(office));
  office.until(() => office.home("spiel") && office.member("spiel").act === "liest", 20);
});

test("wer später kommt, setzt sich dazu; wer Feierabend macht, geht, und der Hocker wird frei", () => {
  const office = opened(WHOLE, ["leitung", "spiel", "grafik"].map((id) => person(id)));
  office.begin();
  office.until(() => office.crew.meeting.status().role === "spiel");
  office.show(["leitung", "grafik", "tester"].map((id) => person(id)));
  assert.equal(office.crew.meeting.place("spiel"), null);
  office.until(() => over(office));
  assert.ok(!office.member("spiel"));
  assert.ok(office.turns.includes("tester"));
});

test("mehr als zehn: Wer keinen Hocker bekommt, hört von seinem Platz aus zu", () => {
  const extra = Array.from({ length: 4 }, (_, i) => person(`gast_${i}`, null));
  const office = opened(WHOLE, [...DESKS.map(({ id }) => person(id)), ...extra]);
  office.begin();
  const seats = [...office.crew.members.keys()].map((id) => office.crew.meeting.place(id));
  assert.equal(seats.filter(Boolean).length, 10);
  assert.equal(new Set(seats.filter(Boolean)).size, 10);
  for (const id of ROLES) assert.ok(office.crew.meeting.place(id), `${id} hat etwas zu sagen und sitzt am Tisch`);
  const others = [...office.crew.members.values()].filter(({ id }) => !office.crew.meeting.place(id));
  assert.ok(others.length > 0);
  office.run(1);
  for (const { act, goal } of others) assert.equal(act, goal.act, "solange noch alle kommen, geht die Arbeit weiter");
  office.until(() => office.crew.speeches().has("spiel"));
  office.run(1);
  for (const { id, act, towards, place, goal } of others) {
    assert.deepEqual([act, towards, place], ["hoert_zu", office.member("spiel").place, goal.place], id);
    assert.ok(Math.abs(office.crew.pose(office.member(id)).turn) < 1.35, `${id} dreht den Kopf zu weit`);
  }
  office.until(() => over(office));
  office.run(1);
  for (const { act, goal } of others) assert.equal(act, goal.act);
});

/** Zehn Leute am Tisch, neun davon mit eigenem Platz im Büro; der elfte hat keinen und kommt, wenn alle Hocker vergeben sind. */
function crowded(rueckblick = WHOLE) {
  const ten = [...DESKS.map(({ id }) => person(id)), person("gast", null)];
  const office = opened(rueckblick, ten);
  office.begin();
  office.until(() => office.crew.speeches().has("spiel"));
  office.show([...ten, person("spaet", null)]);
  return { office, ten };
}
function alone({ crew }) {
  const places = crew.visible().filter(({ state }) => state === "here").map(({ place }) => place);
  assert.equal(new Set(places).size, places.length, `zwei auf einem Platz: ${places}`);
}
const seen = ({ crew }, id) => crew.visible().some((member) => member.id === id);

test("wer ohne eigenen Tisch kommt, wenn alle Hocker vergeben sind, wartet bis zum Ende vor der Tür", () => {
  const { office } = crowded();
  office.until(() => {
    alone(office);
    if (!over(office)) assert.ok(!seen(office, "spaet"));
    return over(office);
  });
  office.run(20, () => alone(office));
  assert.ok(STOOLS.includes(office.member("spaet").place));
});

test("wird während des Meetings ein Hocker frei, kommt herein, wer davor wartet", () => {
  const { office, ten } = crowded();
  office.run(3, () => alone(office));
  assert.ok(!seen(office, "spaet"));
  office.show([...ten.filter(({ id }) => id !== "tester"), person("spaet", null)]);
  office.until(() => STOOLS.includes(office.member("spaet").place));
  assert.equal(office.crew.meeting.place("spaet"), office.member("spaet").place);
});

test("wer vor der Tür wartet, spricht nicht von dort: Die Leitung liest seinen Satz vor", () => {
  const { office } = crowded(review([speech("spiel", "Ich habe den Kran zu früh fertig gemeldet."), speech("Ton", "Es war zu laut.", "rueckblick", "spaet"), DECISION]));
  office.until(() => over(office));
  assert.deepEqual(said(office)[1], ["leitung", "Ton lässt ausrichten: Es war zu laut."]);
});

test("auch nach einer Unterbrechung sitzt niemand auf dem Schoß eines anderen", () => {
  const { office } = crowded();
  office.crew.settle();
  alone(office);
  office.run(2, () => alone(office));
  assert.ok(!seen(office, "spaet"));
  office.crew.adjourn();
  office.crew.settle();
  alone(office);
  assert.ok(STOOLS.includes(office.member("spaet").place));
});

test("wer ohne Hocker auf den Nutzer wartet, meldet sich weiter, auch wenn jemand spricht", () => {
  const waiting = { zustand: "wartet_auf_dich", taetigkeit: "wartet" };
  const office = opened(WHOLE, [...DESKS.map(({ id }) => person(id)), ...["x", "y", "z", "w"].map((id) => person(id, null))]);
  office.begin();
  const [id] = [...office.crew.members.keys()].filter((one) => !office.crew.meeting.place(one));
  office.show([...office.crew.members.values()].map((one) => person(one.id, DESKS.some((desk) => desk.id === one.id) ? one.id : null, one.id === id ? waiting : {})));
  office.until(() => office.crew.speeches().has("spiel"));
  office.run(1);
  assert.equal(office.member(id).act, "meldet");
});

test("Pause hält alles an, Weiter macht im selben Satz weiter", () => {
  const office = opened();
  office.begin();
  office.until(() => office.crew.speeches().has("spiel"));
  office.crew.meeting.paused = true;
  office.run(30);
  assert.deepEqual([office.crew.meeting.status().turn, office.crew.speeches().has("spiel")], [2, true]);
  assert.equal(office.member("spiel").act, "ruht", "wer Pause hat, redet nicht weiter");
  office.crew.meeting.paused = false;
  office.until(() => over(office));
  assert.equal(office.log.length, 4);
});

test("wer mit der Maus auf der Sprechblase bleibt, liest in Ruhe zu Ende", () => {
  const office = opened();
  office.begin();
  office.until(() => office.crew.speeches().has("spiel"));
  office.crew.errands.reading = "spiel";
  office.run(20);
  assert.ok(office.crew.speeches().has("spiel"));
  office.crew.errands.reading = null;
  office.until(() => over(office));
});

test("Überspringen: Alle gehen gleich an ihren Platz, und die Änderung kommt trotzdem ans Brett", () => {
  const office = opened();
  office.begin();
  office.until(() => office.crew.speeches().has("spiel"));
  office.crew.adjourn();
  assert.deepEqual([over(office), office.crew.speeches().size], [true, 0]);
  office.until(() => office.pins().includes("aenderung:2"), 20);
  office.until(() => ROLES.every(office.home), 20);
});

test("die Änderung hängt die Leitung nach dem Meeting ans Brett, vorher hängt sie nicht", () => {
  const office = opened();
  office.begin();
  assert.deepEqual(office.pins(), []);
  let seen = false;
  office.until(() => {
    seen ||= office.pins().length > 0;
    return over(office);
  });
  assert.ok(!seen, "während des Meetings hängt sie noch nicht");
  office.until(() => office.member("leitung").act === "haengt_auf", 20);
  office.until(() => office.pins().includes("aenderung:2"), 5);
});

test("noch einmal ansehen: dieselben Sätze, aber die Karte hängt schon und bleibt", () => {
  const office = opened();
  office.begin();
  office.until(() => over(office));
  office.until(() => ROLES.every(office.home), 30);
  const first = said(office);
  office.log.length = 0;
  office.begin(false);
  office.until(() => {
    assert.deepEqual(office.pins(), ["aenderung:2"]);
    return over(office);
  });
  assert.deepEqual(said(office), first);
  office.until(() => ROLES.every(office.home), 20);
});

test("noch einmal ansehen mitten im Meeting beginnt von vorn", () => {
  const office = opened();
  office.begin();
  office.until(() => office.crew.meeting.status().role === "grafik");
  office.crew.meet(WHOLE, false);
  assert.equal(office.crew.meeting.status().turn, 0);
  office.until(() => over(office));
  office.until(() => office.pins().includes("aenderung:2"), 20);
});

test("nach einer Unterbrechung hängt die Änderung weiter erst nach dem Meeting, und die Leitung hängt sie auf", () => {
  const office = opened();
  office.begin();
  for (const role of ["spiel", "grafik"]) {
    office.until(() => office.crew.meeting.status().role === role);
    office.crew.settle();
    assert.deepEqual(office.pins(), [], "sie blitzt auch nicht für ein Bild auf");
  }
  office.until(() => {
    assert.deepEqual(office.pins(), []);
    return over(office);
  });
  office.until(() => {
    if (office.member("leitung").act !== "haengt_auf") assert.deepEqual(office.pins(), []);
    return office.pins().length > 0;
  }, 20);
  assert.deepEqual([office.pins(), office.member("leitung").act], [["aenderung:2"], "haengt_auf"]);
  office.until(() => ROLES.every(office.home), 20);
});

test("nach einer Unterbrechung sitzen gleich alle am Tisch, nach dem Ende gleich an ihrem Platz", () => {
  const office = opened();
  office.begin();
  office.crew.settle();
  for (const id of ROLES) assert.ok(STOOLS.includes(office.member(id).place));
  office.crew.adjourn();
  office.crew.settle();
  assert.ok(ROLES.every(office.home));
  assert.ok(office.pins().includes("aenderung:2"));
});
