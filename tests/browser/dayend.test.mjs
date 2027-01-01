import assert from "node:assert/strict";
import { test } from "node:test";

import { carryOnNote, dayName, edition, invitation, page, returning } from "../../src/officorama/buero/adapters/static/dayend.mjs";

const TODAY = "2026-12-28";
const plain = (words) => words.replaceAll("\u00a0", " ");
const row = (person, more = {}) => ({
  person, name: person, rolle: person, aufgabe: null, schritt: "50 Kisten verladen.", uebergabe: `${TODAY}T16:20:00+01:00`, fehlt: false, ...more,
});
const summary = (more = {}) => ({
  tag: TODAY, seit: `${TODAY}T15:50:00+01:00`, stand: `${TODAY}T16:55:00+01:00`, fertig: true,
  geschafft: [{ zeit: `${TODAY}T14:10:00+01:00`, text: "13: Kran", wer: "Spiel" }, { zeit: `${TODAY}T15:00:00+01:00`, text: "14: Halle", wer: null }],
  weiter: [row("Spiel")], fragen: ["Rot oder weiß?"], meeting: { stufe: "gehalten", aenderung: "Erst laden, dann melden.", warum: null },
  pc_kann_aus: true, laeuft: [], verbrauch: 1_200_000, ...more,
});
const person = (zustand, stufe) => ({ zustand, heimweg: stufe ? { stufe } : null });
const office = (more = {}) => ({
  gefunden: true, feierabend: { seit: "x", vorbei: "x" }, tagesabschluss: { tag: TODAY, fertig: true, weiter: ["Leitung", "Spiel"], modelle: [] }, personen: [person("weg")],
  modelle: { alle: { modell: "opus", aufwand: "xhigh" }, rollen: [] }, ...more,
});
const state = (feierabend = { bereit: true, offen: [] }) => ({ bueros: [{ id: "x", name: "Hafen" }], feierabend });
const read = (more, place = office(), stand = state()) => page(summary(more), stand, place);

test("weitermachen geht nach dem Feierabend, solange noch jemand von gestern fehlt", () => {
  assert.deepEqual(returning(office()), ["Leitung", "Spiel"]);
  assert.deepEqual(returning(office({ feierabend: null })), ["Leitung", "Spiel"]);
  for (const nobody of [null, office({ feierabend: { seit: "x", vorbei: null } }), office({ gefunden: false }), office({ tagesabschluss: null })]) {
    assert.deepEqual(returning(nobody), []);
  }
  assert.deepEqual(invitation(office()), { middle: "Weitermachen", note: "Mit frischen Sitzungen und ihrem nächsten Schritt: Leitung und Spiel" });
  assert.equal(invitation(office({ personen: [person("frei")] })), null, "der große Knopf steht nur im leeren Büro");
  assert.equal(invitation(office({ tagesabschluss: { tag: TODAY, fertig: true, weiter: [] } })), null);
});

test("die Seite nennt alles, was belegt ist", () => {
  const { light, standing, done, doneEmpty, steps, stepsEmpty, questions, questionsEmpty, meeting, spent } = read();
  assert.deepEqual([light.ready, light.words, light.lines], [true, "PC kann aus", []]);
  assert.equal(standing, "So war es am Schluss, um 16:55.");
  assert.deepEqual(done.map(({ time, words, who }) => [time, words, who]), [["14:10", "13: Kran", "Spiel"], ["15:00", "14: Halle", ""]]);
  assert.deepEqual(steps, [{ id: "Spiel", name: "Spiel", task: "", words: "50 Kisten verladen.", known: true, model: "", lacks: "" }]);
  assert.deepEqual(questions, ["Rot oder weiß?"]);
  assert.deepEqual(meeting, { words: "Ab jetzt gilt: Erst laden, dann melden.", why: "" });
  assert.match(plain(spent), /Tokens an diesem Tag/);
  assert.deepEqual([doneEmpty, stepsEmpty, questionsEmpty], ["", "", ""]);
});

test("wer mit dem Modell vom Abend kommt statt mit dem der Rolle, bei dem steht es vor dem Klick", () => {
  const modelle = [{ person: "kran", rolle: "Spiel", modell: "claude-fable-5-2", aufwand: "high" }];
  const place = office({ tagesabschluss: { tag: TODAY, fertig: true, weiter: ["Leitung", "Spiel"], modelle } });
  assert.equal(carryOnNote(place), "Mit frischen Sitzungen und ihrem nächsten Schritt: Leitung und Spiel (Fable 5.2, high)");
  assert.equal(invitation(place).note, carryOnNote(place));
  const weiter = [row("Leitung"), row("kran", { rolle: "Spiel" })];
  const words = "Macht mit Fable 5.2, high weiter, wie an diesem Abend. Für die Rolle gewählt ist Opus, xhigh.";
  assert.deepEqual(read({ weiter }, place).steps.map(({ model }) => model), ["", words]);
  assert.deepEqual(read({ weiter, tag: "2026-12-27" }, place).steps.map(({ model }) => model), ["", ""], "ein früherer Tag");
});

test("was fehlt, steht als fehlend da und nie als erledigt", () => {
  const empty = read({ geschafft: null, weiter: [], fragen: [], meeting: null, verbrauch: null });
  assert.equal(empty.doneEmpty, "Nicht bekannt: Der Verlauf war nicht zu lesen.");
  assert.equal(read({ geschafft: [] }).doneEmpty, "Keine Aufgabe ist fertig geworden.");
  assert.equal(empty.stepsEmpty, "Niemand hat vom Feierabend gehört.");
  assert.equal(empty.questionsEmpty, "Keine offen.");
  assert.equal(empty.meeting.words, "An diesem Abend war keines.");
  assert.equal(empty.spent, "Für diesen Tag nicht bekannt.");

  const step = (more) => read({ weiter: [row("Spiel", more)] }).steps[0];
  assert.deepEqual([step({ schritt: null }).words, step({ schritt: null }).known], ["Kein nächster Schritt bekannt", false]);
  assert.equal(step({ schritt: null, uebergabe: null, fehlt: true }).lacks, "Die Übergabe von diesem Abend fehlt.");
  assert.equal(
    step({ uebergabe: "2026-12-27T17:00:00+01:00", fehlt: true }).lacks,
    "Die Übergabe von diesem Abend fehlt. Der Schritt stammt aus einer früheren: Sonntag, 27. Dezember.",
  );
  assert.match(step({ uebergabe: `${TODAY}T09:30:00+01:00`, fehlt: true }).lacks, /früheren: 09:30\.$/);
  assert.equal(step({ name: "Kran", aufgabe: "13" }).name, "Spiel: Kran");
  assert.deepEqual([step({ name: "Kran", rolle: null }).name, step({ aufgabe: "13" }).task], ["Kran", "13"]);
});

test("das Meeting sagt, wie es ausging", () => {
  const held = (stufe, more = {}) => read({ meeting: { stufe, aenderung: null, warum: null, ...more } }).meeting;
  assert.equal(held("gehalten").words, "Es war Meeting. Neues gilt noch nicht.");
  assert.equal(held("ausgefallen").words, "Es ist ausgefallen.");
  assert.deepEqual(held("gescheitert", { warum: "Der Prüfer kam nicht." }), { words: "Es kam nicht zustande.", why: "Der Prüfer kam nicht." });
  assert.deepEqual(held("ausgefallen", { aenderung: "Kürzer." }), { words: "Es ist ausgefallen.", why: "Aus dem Meeting davor gilt: Kürzer." });
  assert.equal(held("gescheitert", { aenderung: "Kürzer.", warum: "Der Prüfer kam nicht." }).why, "Der Prüfer kam nicht. Aus dem Meeting davor gilt: Kürzer.");
  assert.deepEqual(held("prueft"), { words: "Es war noch nicht zu Ende.", why: "" });
});

test("die Ampel gilt nur an dem Abend, der gerade ist; später steht da, wie es am Schluss war", () => {
  const busy = state({ bereit: false, offen: [{ buero: "x", person: null, grund: "Ein Prozess läuft." }] });
  const now = read({}, office(), busy).light;
  assert.deepEqual([now.ready, now.lines], [false, ["Ein Prozess läuft."]]);
  const two = { ...busy, bueros: [...busy.bueros, { id: "y", name: "Werft" }] };
  assert.deepEqual(read({}, office(), two).light.lines, ["Hafen: Ein Prozess läuft."]);

  const tomorrow = office({ feierabend: null });
  assert.deepEqual(read({}, tomorrow, busy).light, { ready: true, words: "Alles war gesichert, der PC konnte aus", lines: [] });
  assert.deepEqual(read({ pc_kann_aus: false, laeuft: ["Grafik ist noch da."] }, tomorrow).light, { ready: false, words: "Am Schluss lief noch etwas", lines: ["Grafik ist noch da."] });
  assert.equal(read({ tag: "2026-12-27" }, office(), busy).light.ready, true, "ein früherer Tag");
});

test("ob der Abend noch läuft oder abbrach, steht dabei", () => {
  assert.equal(read({ fertig: false }, office({ feierabend: { seit: "x", vorbei: null } })).standing, "Der Feierabend läuft noch. Stand 16:55.");
  assert.equal(read({ fertig: false }, office({ feierabend: null })).standing, "Der Feierabend kam nicht bis zum Ende. So war es um 16:55.");
});

test("neu gelesen wird, wenn sich am Abend etwas ändert, sonst nicht", () => {
  const seen = edition(office());
  assert.equal(edition(office({ satz: "Baut den Kran" })), seen);
  assert.notEqual(edition(office({ personen: [person("frei", "geht")] })), seen);
  assert.notEqual(edition(office({ tagesabschluss: { tag: TODAY, fertig: false, weiter: [] } })), seen);
  assert.equal(dayName(TODAY), "Montag, 28. Dezember");
});
