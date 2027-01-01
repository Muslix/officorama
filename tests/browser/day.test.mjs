import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { bundled, bundleLabel, dayTitle, dayView, finding, markText, neighbours, shifted, stretchAt, textRows } from "../../src/officorama/buero/adapters/static/day.mjs";
import { speak } from "../../src/officorama/buero/adapters/static/texts.mjs";

afterEach(() => speak("de"));

const at = (clock, day = "2026-12-28") => `${day}T${clock}:00+01:00`;
const known = new Map([["du", "Du"], ["a", "Leitung"], ["b", "Grafik"]]);
const state = {
  zeit: at("16:20"),
  bueros: [
    { id: "hafen", name: "Mondhafen", personen: [{ id: "b" }, { id: "a" }] },
    { id: "verein", name: "Vereinsseite", personen: [] },
  ],
};
const span = (von, bis) => ({ von: at(von), bis: at(bis) });

function record(changes = {}) {
  return {
    tag: "2026-12-28",
    aufgezeichnet: [span("12:30", "13:15"), span("14:00", "16:20")],
    bueros: [
      {
        id: "hafen",
        personen: [
          { id: "a", zeiten: [{ zustand: "arbeitet", ...span("12:30", "13:15") }, { zustand: "hold", ...span("14:00", "14:10") }, { zustand: "arbeitet", ...span("14:10", "16:20") }] },
          { id: "b", zeiten: [{ zustand: "wartet_auf_dich", ...span("15:00", "15:30") }] },
        ],
        marken: [
          { art: "commit", zeit: at("13:30"), person: null, text: "Start" },
          { art: "nachricht", zeit: at("14:05"), von: "a", an: "b", text: "Bitte prüfen" },
          { art: "nachricht", zeit: at("14:06"), von: "du", an: "b", text: "Danke" },
          { art: "commit", zeit: at("15:00"), person: "a", text: "Tor gebaut" },
          { art: "zusammenfassung", zeit: at("15:10"), person: "a", text: "3" },
          { art: "meeting", zeit: at("16:00"), person: null, text: "Meeting" },
        ],
      },
      { id: "verein", personen: [], marken: [] },
    ],
    ...changes,
  };
}
const view = (changes, offices = ["hafen"], now = state) => dayView(record(changes), now, offices, known);
const only = (von, bis) => ({ aufgezeichnet: [span(von, bis)], bueros: [] });

test("die Achse reicht über volle Stunden, und wo das Büro zu war, ist eine Lücke", () => {
  const { hours, gaps, now } = view();
  assert.deepEqual(hours.map(({ text }) => text), ["12:00", "13:00", "14:00", "15:00", "16:00", "17:00"]);
  assert.deepEqual([hours[0].x, hours[5].x], [0, 1]);
  assert.deepEqual(gaps.map(({ x, width }) => [x * 300, width * 300].map(Math.round)), [[0, 30], [75, 45]]);
  assert.equal(Math.round(now * 300), 260);
});

test("ein kurzer Tag zeigt drei Stunden, auch kurz vor Mitternacht", () => {
  const texts = (changes) => view(changes).hours.map(({ text }) => text);
  assert.deepEqual(texts(only("09:10", "09:20")), ["09:00", "10:00", "11:00", "12:00"]);
  assert.deepEqual(texts(only("23:10", "23:20")), ["21:00", "22:00", "23:00", "24:00"]);
});

test("an einem langen Tag trägt nicht jede Stunde ihre Zahl", () => {
  const { hours } = view(only("00:10", "23:20"));
  assert.equal(hours.length, 25);
  assert.deepEqual(hours.slice(0, 5).map(({ text }) => text), ["00:00", "", "02:00", "", "04:00"]);
});

test("ein vergangener Tag hat kein Jetzt, und nach dem letzten Blick kommt eine Lücke bis zum Ende der Achse", () => {
  const { now, gaps } = view(only("09:00", "11:30"), [], { ...state, zeit: at("08:00", "2026-12-29") });
  assert.equal(now, null);
  assert.deepEqual(gaps.map(({ x, width }) => [x * 180, width * 180].map(Math.round)), [[150, 30]]);
});

test("ein Zustand über Mitternacht endet am Rand des Tages", () => {
  const { hours, gaps } = view({ aufgezeichnet: [{ von: at("23:50", "2026-12-27"), bis: at("00:00", "2026-12-29") }], bueros: [] });
  assert.deepEqual([hours[0].text, hours.at(-1).text], ["00:00", "24:00"]);
  assert.deepEqual(gaps, []);
});

test("ein Tag ohne Daten hat keine Ansicht, ein Tag nur mit Commits schon", () => {
  assert.equal(view({ aufgezeichnet: [], bueros: [] }), null);
  const { offices, gaps } = view({ aufgezeichnet: [] });
  assert.equal(offices.length, 1);
  assert.equal(gaps.length, 1);
});

test("Personen stehen wie im Büro, jede mit ihren Marken; was keinem gehört, steht beim Team", () => {
  const [{ name, people, team, meetings }] = view().offices;
  assert.equal(name, "Mondhafen");
  assert.deepEqual(people.map((each) => each.name), ["Grafik", "Leitung"]);
  const [grafik, leitung] = people;
  assert.deepEqual(leitung.signs.map(({ kind }) => kind), ["hold", "commit", "zusammenfassung"]);
  assert.equal(leitung.signs[0].text, "Leitung angehalten bis 14:10 Uhr");
  assert.deepEqual(leitung.messages.map(({ text }) => text), ["Leitung an Grafik: „Bitte prüfen“"]);
  assert.deepEqual(grafik.messages.map(({ text }) => text), ["Du an Grafik: „Danke“"]);
  assert.deepEqual(team.map(({ kind }) => kind), ["commit", "meeting"]);
  assert.equal(meetings.length, 1);
});

test("neben dem Namen steht, wie lange jemand arbeitete, und vorgelesen wird alles", () => {
  const [{ people: [grafik, leitung] }] = view().offices;
  assert.equal(leitung.worked, "2\u00a0h 55\u00a0min gearbeitet");
  assert.equal(leitung.spoken, "arbeitet 2\u00a0h 55\u00a0min, angehalten 10\u00a0min");
  assert.equal(grafik.spoken, "wartet auf dich 30\u00a0min");
  assert.equal(leitung.bands.find((band) => band.state === "arbeitet").pieces.length, 2);
});

test("was unbekannt blieb, hat ein eigenes Band und macht die Arbeitszeit nicht kürzer", () => {
  const people = (...zeiten) => view({ bueros: [{ id: "hafen", personen: [{ id: "a", zeiten }], marken: [] }] }).offices[0].people;
  const [partly] = people({ zustand: "arbeitet", ...span("12:30", "13:15") }, { zustand: "unbekannt", ...span("14:00", "16:20") });
  assert.equal(partly.worked, "45\u00a0min gearbeitet, 2\u00a0h 20\u00a0min unbekannt");
  assert.equal(partly.spoken, "arbeitet 45\u00a0min, Zustand unbekannt 2\u00a0h 20\u00a0min");
  assert.equal(partly.bands.find((band) => band.state === "unbekannt").pieces.length, 1);
  assert.equal(stretchAt(partly, 15 * 3600), "14:00 bis 16:20 Uhr Zustand unbekannt, 2\u00a0h 20\u00a0min");
  const [never] = people({ zustand: "unbekannt", ...span("14:00", "16:20") });
  assert.deepEqual([never.worked, never.spoken], ["–", "Zustand unbekannt 2\u00a0h 20\u00a0min"]);
  const [idle] = people({ zustand: "frei", ...span("14:00", "15:00") }, { zustand: "unbekannt", ...span("15:00", "16:00") });
  assert.equal(idle.worked, "unter 1\u00a0min gearbeitet, 1\u00a0h unbekannt");
});

test("wer nicht mehr da ist oder nur eine Nachricht schrieb, hat trotzdem eine Zeile", () => {
  const marken = [{ art: "nachricht", zeit: at("14:05"), von: "fremd", an: "a", text: "Hallo" }];
  const personen = [{ id: "weg", zeiten: [{ zustand: "neu", ...span("14:00", "14:30") }, { zustand: "hold", ...span("14:30", "14:31") }] }];
  const [{ people }] = view({ bueros: [{ id: "hafen", personen, marken }] }).offices;
  assert.deepEqual(people.map(({ name, person, worked }) => [name, person, worked]), [["Jemand", null, "unter 1\u00a0min gearbeitet"], ["Jemand", null, "–"]]);
  assert.equal(people[0].signs[0].text, "Jemand angehalten bis 14:31 Uhr");
  assert.equal(people[1].spoken, "nicht aufgezeichnet");
  assert.equal(stretchAt(people[0], 14 * 3600 + 60), "14:00 bis 14:30 Uhr neu, 30\u00a0min");
});

test("ein Büro, das es nicht mehr gibt, hat keinen Namen mehr", () => {
  const [{ name, people }] = view({ bueros: [{ id: "alt", personen: [], marken: [] }] }, ["alt"]).offices;
  assert.deepEqual([name, people], ["", []]);
});

test("der Zeiger auf dem Band nennt Zustand und Dauer, in einer Lücke nichts", () => {
  const { offices: [{ people }], second } = view();
  assert.equal(stretchAt(people[0], second((3 * 60 + 15) / 300)), "15:00 bis 15:30 Uhr wartet auf dich, 30\u00a0min");
  assert.equal(stretchAt(people[1], second(90 / 300)), null);
});

test("Marken als Sätze", () => {
  const text = (mark) => markText(mark, known);
  assert.equal(text({ art: "commit", person: "a", text: "Tor" }), "Commit von Leitung: Tor");
  assert.equal(text({ art: "commit", person: null, text: "Tor" }), "Commit: Tor");
  assert.equal(text({ art: "commit", person: "x", text: "Tor" }), "Commit von Jemand: Tor");
  assert.equal(text({ art: "zusammenfassung", person: "b", text: "2" }), "Grafik: Zusammenfassung 2 des Kontexts");
  assert.equal(text({ art: "zusammenfassung", person: null, text: "2" }), "Jemand: Zusammenfassung 2 des Kontexts");
  assert.equal(text({ art: "meeting", person: null, text: "Meeting" }), "Das Meeting beginnt");
  assert.equal(text({ art: "nachricht", von: "a", an: "b", text: "Danke" }), "Leitung an Grafik: „Danke“");
  assert.equal(text({ art: "nachricht", von: "du", an: "b", text: "" }), "Du an Grafik: ohne Text, mit Anhang");
});

test("was enger beieinander liegt als der Abstand, wird eine Marke, und keine zwei überdecken sich", () => {
  const marks = [0, 0.05, 0.09, 0.1, 0.5].map((x) => ({ x, kind: "commit", time: at("14:00"), text: `${x}` }));
  const bundles = bundled(marks, 0.1);
  assert.deepEqual(bundles.map(({ x, marks: inside }) => [x, inside.length]), [[0, 3], [0.1, 1], [0.5, 1]]);
  assert.equal(new Set(bundles.map(({ id }) => id)).size, 3);
  assert.equal(bundled(marks, 0).length, 5);
  assert.equal(bundleLabel(marks.slice(0, 1)), "14:00 Uhr, 0");
  assert.equal(bundleLabel(marks.slice(0, 2)), "2 Marken: 14:00 Uhr, 0; 14:00 Uhr, 0.05");
});

test("aufklappen lässt sich nur eine Nachricht, von der etwas fehlt, und sie behält ihre Kennung", () => {
  const message = { art: "nachricht", zeit: at("14:05"), von: "a", an: "b" };
  const marken = [
    { ...message, id: "1-a", text: "Bitte prüfen, ob…", gekuerzt: true },
    { ...message, id: "2-b", text: "Danke", gekuerzt: false },
    { ...message, id: "3-c", text: "", gekuerzt: false },
    { art: "commit", zeit: at("14:06"), person: "a", text: "Tor gebaut…" },
  ];
  const [{ people: [lead] }] = view({ bueros: [{ id: "hafen", personen: [{ id: "a", zeiten: [{ zustand: "hold", ...span("14:00", "14:10") }] }], marken }] }).offices;
  const facts = (rows) => rows.map(({ id, who, text, folds }) => [id, who, text, folds]);
  assert.deepEqual(facts(textRows(lead.messages)), [
    ["1-a", "Leitung an Grafik", "Bitte prüfen, ob…", true],
    ["1", "Leitung an Grafik", "Danke", false],
    ["2", undefined, "Leitung an Grafik: ohne Text, mit Anhang", false],
  ]);
  assert.deepEqual(facts(textRows(lead.signs)), [
    ["0", undefined, "Leitung angehalten bis 14:10 Uhr", false],
    ["1", undefined, "Commit von Leitung: Tor gebaut…", false],
  ]);
  const [row] = textRows([finding({ ...marken[0], buero: "hafen" }, state, known)]);
  assert.deepEqual([row.id, row.cut, row.mark.office], ["1-a", true, "hafen"]);
});

test("Tage blättern über Monat, Jahr und Zeitumstellung", () => {
  assert.equal(shifted("2027-01-01", -1), "2026-12-31");
  assert.equal(shifted("2026-10-25", 1), "2026-10-26");
  assert.deepEqual(dayTitle("2026-12-28", "2026-12-28"), { name: "Montag, 28. Dezember", near: "heute" });
  assert.equal(dayTitle("2026-12-27", "2026-12-28").near, "gestern");
  assert.equal(dayTitle("2026-12-26", "2026-12-28").near, "");
});

test("es geht nicht weiter zurück als bis zum ersten Tag und nie nach morgen", () => {
  assert.deepEqual(neighbours("2026-12-28", "2026-12-28", "2026-12-27"), { before: "2026-12-27", after: null });
  assert.deepEqual(neighbours("2026-12-27", "2026-12-28", "2026-12-27"), { before: null, after: "2026-12-28" });
  assert.deepEqual(neighbours("2026-12-28", "2026-12-28", null), { before: null, after: null });
});

test("ein Treffer nennt Tag, Zeit und Satz, das Büro nur bei mehreren", () => {
  const hit = { buero: "verein", art: "commit", zeit: at("14:05", "2026-12-03"), person: "a", text: "Tor" };
  const { when, where, text, day, office } = finding(hit, state, known);
  assert.deepEqual([when, where, text, day, office], ["03.12. 14:05", "Vereinsseite", "Commit von Leitung: Tor", "2026-12-03", "verein"]);
  assert.equal(finding(hit, { bueros: state.bueros.slice(0, 1) }, known).where, "");
  assert.equal(finding({ ...hit, buero: "alt" }, state, known).where, "");
});

test("auf Englisch: Tag, Bänder, Marken und Treffer; was Menschen schrieben, bleibt", () => {
  speak("en");
  assert.deepEqual(dayTitle("2026-12-27", "2026-12-28"), { name: "Sunday 27 December", near: "yesterday" });
  const [office] = view().offices;
  const lead = office.people.find(({ id }) => id === "a");
  assert.equal(lead.worked, "2\u00a0h 55\u00a0min of work");
  assert.equal(lead.spoken, "working 2\u00a0h 55\u00a0min, on hold 10\u00a0min");
  assert.equal(stretchAt(lead, 12.5 * 3600), "12:30 to 13:15: working, 45\u00a0min");
  assert.deepEqual(lead.signs.map(({ text }) => text), ["Leitung on hold until 14:10", "Commit by Leitung: Tor gebaut", "Leitung: context summary 3"]);
  assert.equal(bundleLabel(lead.signs.slice(0, 2)), "2 marks: 14:00, Leitung on hold until 14:10; 15:00, Commit by Leitung: Tor gebaut");
  const hit = finding({ art: "nachricht", buero: "hafen", zeit: at("09:05"), von: "a", an: "b", text: "Bitte prüfen" }, state, known);
  assert.deepEqual([hit.when, hit.text], ["28 Dec, 09:05", "Leitung to Grafik: “Bitte prüfen”"]);
});
