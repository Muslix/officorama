import assert from "node:assert/strict";
import { test } from "node:test";

import { needOf, Reading, stepsOf, Talk } from "../../src/officorama/buero/adapters/static/talk.mjs";

const at = (clock, day = 28) => `2026-12-${day}T${clock}:00+01:00`;
const part = (id, art, more = {}) => ({ id, art, zeit: at("15:00"), bis: null, text: "", anzahl: 0, ...more });
const steps = (id, anzahl, zeit, bis) => part(id, "schritte", { anzahl, zeit: at(zeit), bis: at(bis) });
const page = (teile, aelter, neuer, von_vorn = false) => ({ teile, aelter, neuer, von_vorn });
const ids = (talk) => talk.rows.map(({ id }) => id);

test("Neues kommt unten dazu, Älteres oben", () => {
  const talk = new Talk();
  assert.deepEqual([talk.newer, talk.older, talk.rows], [null, null, []]);
  talk.follow(page([part("c", "du")], "s:3", "s:4"));
  talk.follow(page([part("d", "sitzung")], null, "s:5"));
  assert.deepEqual([ids(talk), talk.older, talk.newer], [["c", "d"], "s:3", "s:5"]);
  talk.precede(page([part("a", "du"), part("b", "sitzung")], null, "s:3"), "s:3");
  assert.deepEqual([ids(talk), talk.older, talk.newer], [["a", "b", "c", "d"], null, "s:5"]);
});

test("nach /clear gilt nur noch, was der Server neu schickt", () => {
  const talk = new Talk();
  talk.follow(page([part("a", "du")], "s:3", "s:4"));
  talk.follow(page([part("x", "neubeginn", { zeit: null }), part("b", "du")], "s:1", "t:9", true));
  assert.deepEqual([ids(talk), talk.older, talk.newer], [["x", "b"], "s:1", "t:9"]);
  // Eine Antwort auf eine Frage von vorher passt nicht mehr davor.
  talk.precede(page([part("alt", "du")], null, "s:3"), "s:3");
  assert.deepEqual(ids(talk), ["x", "b"]);
});

test("Schritte über die Grenze zweier Seiten sind eine Zeile", () => {
  const talk = new Talk();
  talk.follow(page([steps("b", 5, "14:10", "14:12"), part("c", "sitzung")], "s:3", "s:4"));
  talk.precede(page([part("a", "du"), steps("a2", 7, "14:09", "14:10")], null, "s:3"), "s:3");
  talk.follow(page([steps("d", 1, "15:01", "15:01")], null, "s:5"));
  talk.follow(page([steps("e", 2, "15:02", "15:04")], null, "s:6"));
  assert.deepEqual(talk.rows.map(({ id, anzahl, zeit, bis }) => [id, anzahl, zeit, bis]), [
    ["a", 0, at("15:00"), null], ["a2", 12, at("14:09"), at("14:12")], ["c", 0, at("15:00"), null], ["d", 3, at("15:01"), at("15:04")],
  ]);
});

test("zwei Neubeginne hintereinander sind einer", () => {
  const talk = new Talk();
  talk.follow(page([part("a", "neubeginn"), part("b", "neubeginn"), part("c", "du"), part("d", "neubeginn")], null, "s:1"));
  assert.deepEqual(ids(talk), ["a", "c", "d"]);
});

test("spricht die Sitzung nach ihren Schritten weiter, steht ihr Name nur einmal da", () => {
  const talk = new Talk();
  talk.follow(page([part("a", "du"), part("b", "sitzung"), steps("c", 2, "15:00", "15:01"), part("d", "sitzung"), part("e", "abgebrochen"), part("f", "sitzung")], null, "s:1"));
  assert.deepEqual(talk.rows.filter(({ follows }) => follows).map(({ id }) => id), ["d"]);
});

test("Schritte sagen, wie viele und wie lange", () => {
  const words = (...how) => stepsOf(steps("a", ...how)).replaceAll("\u00a0", " ");
  assert.equal(words(12, "15:00", "15:03"), "12 Schritte, 3 min");
  assert.equal(words(1, "15:00", "15:00"), "1 Schritt");
  assert.equal(stepsOf({ anzahl: 2, zeit: null, bis: null }), "2 Schritte");
});

test("nur wer wartet, braucht den Nutzer im Fenster", () => {
  const state = { fuer_dich: [{ art: "freigabe", person: "a" }, { art: "warnung", person: "b" }] };
  assert.equal(needOf(state, { id: "a", zustand: "arbeitet" }), null);
  assert.match(needOf(state, { id: "a", zustand: "wartet_auf_dich" }), /Freigabe/);
  assert.match(needOf(state, { id: "b", zustand: "wartet_auf_dich" }), /Antwort/);
  assert.equal(needOf(state, { id: "a", zustand: "wartet_auf_dich", terminal: "versteckt" }), null, "der Knopf steht schon oben");
  // Ihre Antworten stehen als Knöpfe in der Karte (Spec 8).
  assert.equal(needOf(state, { id: "b", zustand: "wartet_auf_dich", rueckfrage: { id: "r1", fragen: [] } }), null);
});

function shelf(value = null) {
  return {
    value,
    set(next) {
      this.value = next;
    },
  };
}
const stand = (zeit, answered) => ({ zeit, bueros: [{ personen: Object.entries(answered).map(([id, geantwortet]) => ({ id, geantwortet })) }] });

test("eine Antwort ist neu, bis der Nutzer sie gesehen hat, auch nach dem Neuladen", () => {
  const kept = shelf();
  const reading = new Reading(kept);
  // Was vor dem ersten Öffnen da war, ist keine Neuigkeit.
  assert.deepEqual([...reading.unread(stand(at("15:00"), { a: at("14:00"), b: null }))], []);
  const later = stand(at("15:05"), { a: at("15:04"), b: at("15:03") });
  assert.deepEqual([...reading.unread(later)], ["a", "b"]);
  reading.see({ id: "a", geantwortet: at("15:04") });
  assert.deepEqual([...reading.unread(later)], ["b"]);
  const reloaded = new Reading(shelf(kept.value));
  assert.deepEqual([...reloaded.unread(later)], ["b"]);
  assert.deepEqual([...reloaded.unread(stand(at("15:10"), { a: at("15:09"), b: null }))], ["a"]);
});

test("geht die Uhr zurück, beginnt es von vorn", () => {
  const reading = new Reading(shelf());
  reading.unread(stand(at("20:00"), {}));
  reading.see({ id: "a", geantwortet: at("19:00") });
  assert.deepEqual([...reading.unread(stand(at("08:00"), { a: at("07:00") }))], []);
  assert.deepEqual([...reading.unread(stand(at("08:10"), { a: at("08:05") }))], ["a"]);
});

test("Unlesbares im Speicher stört nicht, und er wächst nicht ohne Ende", () => {
  for (const value of ["", "{", "null", '{"begin":"nie","seen":[]}', '{"begin":"2026-12-28T15:00:00+01:00","seen":3}']) {
    assert.deepEqual([...new Reading(shelf(value)).unread(stand(at("15:00"), { a: at("14:00") }))], [], value);
  }
  const kept = shelf();
  const reading = new Reading(kept);
  reading.unread(stand(at("15:00"), {}));
  for (let index = 0; index < 300; index += 1) reading.see({ id: `p${index}`, geantwortet: at("15:01") });
  assert.equal(JSON.parse(kept.value).seen.length, 200);
  assert.equal(JSON.parse(kept.value).seen.at(-1)[0], "p299");
});
