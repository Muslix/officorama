import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { absenceView, awaySince, Presence } from "../../src/officorama/buero/adapters/static/absence.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

afterEach(() => speak("de"));

const at = (clock, day = "2026-12-28") => `${day}T${clock}:00+01:00`;

/** Ein Fenster, das zuletzt `value` gemerkt hat, und wie oft es schrieb. */
function page(value = null) {
  const last = { value, written: 0, set: (time) => Object.assign(last, { value: time, written: last.written + 1 }) };
  return { last, presence: new Presence(last) };
}

test("wer zum ersten Mal kommt oder nur kurz weg war, liest nichts", () => {
  const { last, presence } = page();
  assert.equal(presence.look(at("14:00"), true, 0), null);
  assert.equal(last.value, at("14:00"));
  assert.equal(page(at("14:00")).presence.look(at("14:30"), true, 0), null);
});

test("nach mehr als 30 Minuten steht da, seit wann, auch nach dem Neuladen, bis er es gelesen hat", () => {
  const { last, presence } = page(at("14:00"));
  assert.equal(presence.look(at("14:31"), true, 0), at("14:00"));
  assert.equal(presence.look(at("14:35"), true, 500), at("14:00"));
  assert.equal(last.value, at("14:00"));
  assert.equal(new Presence(last).look(at("14:36"), true, 0), at("14:00"));
  presence.read(at("14:36"));
  assert.equal(presence.look(at("14:37"), true, 1000), null);
  assert.equal(last.value, at("14:37"));
});

test("ein verborgenes Fenster zählt als weg, und wer wieder geht, behält den ersten Zeitpunkt", () => {
  const { presence } = page();
  presence.look(at("14:00"), true, 0);
  assert.equal(presence.look(at("14:50"), false, 500), null);
  assert.equal(presence.look(at("14:50"), true, 1000), at("14:00"));
  presence.look(at("16:00"), false, 1500);
  assert.equal(presence.look(at("16:00"), true, 2000), at("14:00"));
});

test("war der Server weg oder schlief der PC, wird neu verglichen", () => {
  const lost = page().presence;
  lost.look(at("14:00"), true, 0);
  lost.leave();
  assert.equal(lost.look(at("15:00"), true, 500), at("14:00"));
  const asleep = page().presence;
  asleep.look(at("22:00"), true, 0);
  assert.equal(asleep.look(at("08:00", "2026-12-29"), true, 36_000_000), at("22:00"));
});

test("springt nur die Zeit des Servers, war niemand weg: So beginnt in der Vorführung der nächste Tag", () => {
  const { presence } = page();
  presence.look(at("17:00"), true, 0);
  assert.equal(presence.look(at("14:00", "2026-12-29"), true, 1000), null);
});

test("geschrieben wird höchstens alle zehn Sekunden; Unlesbares und Künftiges wird ersetzt", () => {
  const { last, presence } = page("Unsinn");
  for (const second of ["00", "05", "09", "10"]) assert.equal(presence.look(`2026-12-28T14:00:${second}+01:00`, true, 0), null);
  assert.equal(last.written, 2);
  const early = page(at("20:00"));
  assert.equal(early.presence.look(at("14:00"), true, 0), null);
  assert.equal(early.last.value, at("14:00"));
});

test("seit wann, an einem anderen Tag mit Datum", () => {
  assert.equal(awaySince(at("12:22"), at("15:02")), "seit 12:22 Uhr, 2\u00a0h 40\u00a0min");
  assert.equal(awaySince(at("18:05", "2026-12-25"), at("18:10")), "seit 25.12. 18:05 Uhr, 3 Tage");
  assert.equal(awaySince(at("18:05", "2026-12-27"), at("18:10")), "seit 27.12. 18:05 Uhr, 1 Tag");
});

const known = new Map([["a", "Leitung"]]);
const offices = [{ id: "hafen", name: "Mondhafen" }, { id: "verein", name: "Vereinsseite" }];
const nothing = { fertig: [], fragen: [], warnungen: [], verbrauch: null, namen: {} };

test("fertige Aufgaben, neue Fragen und Warnungen, je mit Person und Büro", () => {
  const { columns, nothing: empty, spent } = absenceView({
    fertig: [{ buero: "hafen", person: "a", titel: "Tor", zeit: at("14:20") }],
    fragen: [
      { art: "frage", buero: "verein", person: "x", text: "Welches Foto?", seit: at("14:30") },
      { art: "freigabe", buero: "hafen", person: "a", text: "git push", seit: at("14:31") },
      { art: "freigabe", buero: "hafen", person: "a", text: "", seit: at("14:32") },
      { art: "aufgabe", buero: "hafen", person: null, text: "", seit: at("14:33") },
    ],
    warnungen: [
      { buero: null, person: null, text: "Mehr als vier arbeiten zugleich", zeit: at("14:40"), vorbei: true },
      { buero: "hafen", person: "a", text: "Dreht sich im Kreis", zeit: at("14:41"), vorbei: false },
    ],
    verbrauch: { gewichtet: 17_031_600, antworten: 540 },
    namen: {},
  }, { bueros: offices }, known);
  assert.deepEqual(columns.map(({ title }) => title), ["1 Aufgabe fertig", "4 neue Fragen an dich", "2 Warnungen"]);
  const [[done], asked, warned] = columns.map(({ rows }) => rows);
  assert.deepEqual([done.text, done.from, done.person, done.office], ["Tor", "14:20 Uhr, Leitung, Mondhafen", "a", "hafen"]);
  assert.deepEqual(asked.map(({ text }) => text), ["Welches Foto?", "Freigabe: git push", "Freigabe: siehe Terminal", "Antwort im Terminal"]);
  assert.deepEqual([asked[0].from, asked[0].person], ["Vereinsseite", null]);
  assert.deepEqual(warned.map(({ from, office }) => [from, office]), [["erledigt", null], ["Leitung, Mondhafen", "hafen"]]);
  assert.equal(empty, "");
  assert.equal(spent, "Verbrauch seitdem: 17,0\u00a0Mio. in 540 Antworten");
});

test("wer inzwischen gegangen ist, hat noch einen Namen; ein Klick führt dann in sein Büro", () => {
  const tor = { buero: "hafen", person: "fort", titel: "Tor", zeit: at("23:00", "2026-12-27") };
  const { columns: [{ rows: [gone, here] }] } = absenceView({ ...nothing, fertig: [tor, { ...tor, person: "a" }], namen: { fort: "Grafik", a: "Früher so genannt" } }, { bueros: offices }, known);
  assert.deepEqual([gone.from, gone.person, gone.office], ["23:00 Uhr, Grafik, Mondhafen", null, "hafen"]);
  assert.deepEqual([here.from, here.person], ["23:00 Uhr, Leitung, Mondhafen", "a"]);
});

test("geschah nichts, steht das da; was unbekannt ist, ist nicht 0", () => {
  const view = absenceView(nothing, { bueros: offices.slice(0, 1) }, known);
  assert.deepEqual(view.columns, []);
  assert.match(view.nothing, /Keine Aufgabe wurde fertig/);
  assert.equal(view.spent, "Verbrauch seitdem: noch unbekannt");
  const alone = absenceView({ ...nothing, fertig: [{ buero: "hafen", person: "a", titel: "Tor", zeit: at("14:20") }, { buero: "hafen", person: null, titel: "Rad", zeit: at("14:21") }], verbrauch: { gewichtet: 5, antworten: 1 } }, { bueros: offices.slice(0, 1) }, known);
  assert.deepEqual(alone.columns[0].rows.map(({ from }) => from), ["14:20 Uhr, Leitung", "14:21 Uhr"]);
  assert.equal(alone.columns[0].title, "2 Aufgaben fertig");
  const twice = { buero: "hafen", person: "a", titel: "Tor", zeit: at("14:20") };
  const { columns: [{ rows }] } = absenceView({ ...nothing, fertig: [twice, twice] }, { bueros: offices }, known);
  assert.notEqual(rows[0].id, rows[1].id);
  assert.equal(alone.spent, "Verbrauch seitdem: 5 in 1 Antwort");
});

test("auf Englisch, was jemand fragt und die Titel der Aufgaben bleiben", () => {
  speak("en");
  assert.equal(awaySince(at("18:05", "2026-12-27"), at("18:10")), "since 27 Dec, 18:05, 1 day");
  const { columns, spent } = absenceView({
    ...nothing,
    fertig: [{ buero: "hafen", person: "a", titel: "Tor bauen", zeit: at("14:20") }],
    fragen: [{ art: "freigabe", buero: "hafen", person: "a", text: "", seit: at("14:32") }, { art: "frage", buero: "hafen", person: "a", text: "Welches Foto?", seit: at("14:33") }],
    warnungen: [{ buero: null, person: null, text: "Mehr als vier", zeit: at("14:40"), vorbei: true }],
    verbrauch: { gewichtet: 17_031_600, antworten: 1 },
  }, { bueros: offices }, known);
  assert.deepEqual(columns.map(({ title }) => title), ["1 task done", "2 new questions for you", "1 warning"]);
  assert.deepEqual(columns.map(({ rows: [{ text, from }] }) => [text, from]), [["Tor bauen", "14:20, Leitung, Mondhafen"], ["Approval: see the terminal", "Leitung, Mondhafen"], ["Mehr als vier", "resolved"]]);
  assert.equal(columns[1].rows[1].text, "Welches Foto?");
  assert.equal(spent, "Usage since then: 17.0m in 1 reply");
  assert.match(absenceView(nothing, { bueros: offices }, known).nothing, /^No task was finished/);
});

test("eine Karte, die der Nutzer selbst gebaut hat, führt ins Büro", () => {
  const mine = { ...nothing, fertig: [{ buero: "hafen", person: "du", titel: "Boje", zeit: at("14:20") }] };
  const { columns: [{ rows: [row] }] } = absenceView(mine, { bueros: offices }, new Map([["du", "Du"], ...known]));
  assert.deepEqual([row.from, row.person, row.office], ["14:20 Uhr, Du, Mondhafen", null, "hafen"]);
});
