import assert from "node:assert/strict";
import { test } from "node:test";

import { DESKS } from "../../src/officorama/buero/adapters/static/room/floorplan.mjs";
import { added, inFront, leaderOf, meetingWords, toFront, vacancies } from "../../src/officorama/buero/adapters/static/starting.mjs";

const person = (id, rolle, tisch, more = {}) => ({ id, rolle, tisch, zustand: "arbeitet", steuerbar: true, ...more });
const offer = (name, tisch = null, ausstattung = null) => ({ name, aufgabe: null, tisch, ausstattung });
/** Das Team eines Spiels. */
const BUILT_IN = [...["Leitung", "Spiel", "Grafik", "Industrie", "Performance", "Tester"].map((role) => offer(role, role.toLowerCase())), offer("Prüfer")];
const office = (...personen) => ({ gefunden: true, team: { ablauf: true }, rollen: BUILT_IN, personen });

test("jeder leere Tisch bietet seine Rolle an, ein freier zuerst den Prüfer", () => {
  const all = vacancies(office());
  assert.deepEqual(all.map(({ desk }) => desk), DESKS.map(({ id }) => id));
  assert.deepEqual(all.slice(0, 6).map(({ role }) => role), BUILT_IN.slice(0, 6).map(({ name }) => name));
  assert.deepEqual(all.slice(6).map(({ role }) => role), ["Prüfer", "Prüfer", "Prüfer"]);
  assert.match(all[0].title, /Leitung/);
  const taken = vacancies(office(person("a", "Prüfer", "frei_1"), person("b", "Leitung", "leitung"), person("c", "Spiel", "spiel", { zustand: "weg" })));
  // Wer weg ist, behält seinen Tisch. Seine Rolle ist trotzdem zu haben.
  assert.deepEqual(taken.map(({ desk }) => desk), ["grafik", "industrie", "performance", "tester", "frei_2", "frei_3"]);
  assert.equal(taken.at(-1).role, "Spiel");
});

test("sind alle Rollen da, bietet ein freier Tisch wieder den Prüfer an", () => {
  const everybody = BUILT_IN.map(({ name }, index) => person(name, name, DESKS[index].id));
  assert.deepEqual(vacancies(office(...everybody)).map(({ role }) => role), ["Prüfer", "Prüfer"]);
});

test("am leeren Tisch wird die Rolle vorgeschlagen, die in diesem Team dort sitzt", () => {
  const rollen = [offer("Leitung", "leitung"), offer("Programmierung", "spiel"), offer("Gestaltung", "grafik"), offer("Test", "tester"), offer("Ton", null, "ton"), offer("Prüfer")];
  const team = { ...office(), rollen };
  const all = vacancies(team);
  assert.deepEqual(all.map(({ role }) => role), ["Leitung", "Programmierung", "Gestaltung", "Prüfer", "Prüfer", "Test", "Prüfer", "Prüfer", "Prüfer"]);
  assert.match(all[1].title, /Programmierung/);
  // Wo in diesem Team niemand sitzt, nennt der Tisch auch keine Rolle.
  assert.equal(all[3].title, "Hier jemanden starten");
  const later = vacancies({ ...team, personen: [person("a", "Prüfer", "frei_1")] });
  assert.equal(later.at(-1).role, "Ton");
});

test("ohne Team schlägt ein Tisch die erste Rolle vor, die fehlt, und nennt sie nicht", () => {
  const rollen = [offer("Leitung", "leitung"), ...BUILT_IN.slice(1).map(({ name }) => offer(name))];
  const all = vacancies({ ...office(person("a", "Leitung", "leitung")), team: null, rollen });
  assert.ok(all.every(({ role, title }) => role === "Spiel" && title === "Hier jemanden starten"));
});

test("ein Team ohne freie Rolle bekommt trotzdem einen Vorschlag", () => {
  const rollen = [offer("Leitung", "leitung")];
  assert.ok(vacancies({ ...office(person("a", "Leitung", "leitung")), rollen }).every(({ role }) => role === "Leitung"));
});

test("wo der Ordner fehlt, startet niemand", () => assert.deepEqual(vacancies({ ...office(), gefunden: false }), []));

test("die Leitung ist, wer da ist, zuerst eine, der das Büro schreiben kann", () => {
  const [byHand, ours] = [person("a", "Leitung", "leitung", { steuerbar: false }), person("b", "Leitung", "frei_1")];
  assert.equal(leaderOf(office(byHand, ours)), ours);
  assert.equal(leaderOf(office(byHand)), byHand);
  assert.equal(leaderOf(office({ ...ours, zustand: "weg" }, person("c", "Spiel", "spiel"))), null);
});

test("die Leitung erkennt die Seite an denselben Namen wie der Server", () => {
  for (const [rolle, sprache] of [["Lead", "en"], ["lead", "en"], ["Leitung", "en"], ["LEAD", "de"], ["Leitung", "de"]]) {
    const lead = person("a", rolle, "leitung");
    const place = { ...office(person("b", "Backend", "spiel"), person("c", null, "frei_1"), lead), sprache, rollen: [offer("Backend"), offer(rolle)] };
    assert.equal(leaderOf(place), lead, `${rolle}, ${sprache}`);
    // Auch wenn die Tabelle im Projekt keine nennt.
    assert.equal(leaderOf({ ...place, rollen: [offer("Backend")] }), lead, `${rolle}, ${sprache}, nicht in der Tabelle`);
  }
  // Zwei Namen für dieselbe Aufgabe: Es zählt, wem das Büro schreiben kann.
  const [byHand, ours] = [person("a", "Lead", "leitung", { steuerbar: false }), person("b", "Leitung", "frei_1")];
  assert.equal(leaderOf(office(byHand, ours)), ours);
  assert.equal(leaderOf(office(person("a", "Lead developer", "leitung"))), null);
});

test("ohne Ablauf fragt die Leitung herum, und von Team-Dateien steht dort nichts", () => {
  assert.match(meetingWords({ team: null }), /Meeting/);
  assert.doesNotMatch(meetingWords({ team: null }), /\.md/);
});

test("Vorbereitetes ersetzt keinen Entwurf und steht nie doppelt da", () => {
  assert.equal(added("", "Feierabend"), "Feierabend");
  assert.equal(added("  ", "Feierabend"), "Feierabend");
  assert.equal(added("Noch etwas ", "Feierabend"), "Noch etwas\n\nFeierabend");
  assert.equal(added(added("Noch etwas", "Feierabend"), "Feierabend"), "Noch etwas\n\nFeierabend");
});

test("liegt das Fenster vorn, steht da, welcher Reiter gemeint ist und was mit dem Text ist", () => {
  assert.equal(inFront(null, false), "Das Fenster ist vorn.");
  assert.match(inFront("Tester", false), /mehrere Reiter.*„Tester“\.$/);
  assert.match(inFront(null, true), /Strg\+V/);
  assert.match(inFront(null, false, true), /vorn\. Das X geht dort nicht\. Mit \/exit/);
});

test("der Text wird kopiert, bevor das Fenster kommt, und bleibt es auch ohne Fenster", async () => {
  const done = [];
  const actions = {
    copy: async (text) => void done.push(`kopiert ${text}`),
    showWindow: async (person) => (done.push(`Fenster ${person}`), { answer: { reiter: null }, trouble: null }),
  };
  assert.match((await toFront(actions, "p-1", "Schau nach")).said, /Fenster ist vorn.*Strg\+V/);
  assert.deepEqual(done.splice(0), ["kopiert Schau nach", "Fenster p-1"]);
  assert.deepEqual(await toFront(actions, "p-1", ""), { said: "Das Fenster ist vorn." });
  assert.deepEqual(done.splice(0), ["Fenster p-1"]);

  assert.match((await toFront({ ...actions, isOwn: (person) => person === "p-1" }, "p-1", "")).said, /\/exit/);
  done.length = 0;

  const lost = { ...actions, showWindow: async () => ({ answer: null, trouble: "Nicht zu finden." }) };
  assert.deepEqual(await toFront(lost, "p-1", "Schau nach"), { trouble: "Nicht zu finden. Der Text ist trotzdem kopiert." });
  assert.deepEqual(await toFront(lost, "p-1", ""), { trouble: "Nicht zu finden." });
});

test("lässt sich der Text nicht kopieren, bleibt der Nutzer hier und erfährt es", async () => {
  const refused = { copy: () => Promise.reject(new Error("verboten")), showWindow: () => assert.fail("Das Fenster darf nicht kommen.") };
  assert.deepEqual(await toFront(refused, "p-1", "Schau nach"), { trouble: "Der Text ließ sich nicht kopieren." });
});
