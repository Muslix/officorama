import assert from "node:assert/strict";
import { test } from "node:test";

import {
  entities, history, layerAt, METRICS, nearest, position, readHour, resorted, stack, summary, table, ticks, when,
} from "../../src/officorama/buero/adapters/static/hour.mjs";
import { deskColour, REST } from "../../src/officorama/buero/adapters/static/room/colours.mjs";

const MACHINE = { ram_gesamt_mb: 32_768, vram_gesamt_mb: 12_288 };
const [CPU, RAM, GPU, VRAM] = METRICS;
const at = (time) => `2026-12-28T${time.length === 5 ? `${time}:00` : time}+01:00`;
const ms = (time) => Date.parse(at(time));
const program = (name, values = {}) => ({ name, anzahl: 1, cpu: 0, ram_mb: 0, gpu: 0, vram_mb: 0, ...values });
const load = (cpu, values = {}) => ({ cpu, ram_mb: 0, gpu: 0, vram_mb: 0, programme: [program("Claude", { cpu })], ...values });
const other = (name, values, sitzung = null) => ({ name, sitzung, ...values });
const machine = (values = {}) => ({ cpu: 0, ram_mb: 0, gpu: 0, vram_mb: 0, ...values });
const person = (id, tisch, last = null) => ({ id, name: `Name ${id}`, tisch, rolle: null, last });
const office = (id, ...personen) => ({ id, name: `Büro ${id}`, personen });
const plain = (value) => JSON.parse(JSON.stringify(value).replaceAll("\u00a0", " "));

/** Ein Stand um 15:00 Uhr. Ohne `values` ist nichts gemessen. */
const stand = (bueros, values = {}) => ({
  zeit: at("15:00"), bueros, rechner: null, andere_last: [], quellen: [{ name: "Last", ok: true, hinweis: "", zuletzt: null }], ...values,
});
const measured = (values = {}) => ({ rechner: { ...MACHINE, ...machine(values) } });
const hour = (...momente) =>
  readHour({ momente: momente.map(([time, personen, andere_last = [], rechner = machine()]) => ({ zeit: at(time), rechner, personen, andere_last })) });

test("die Stunde endet mit dem Stand und lässt weg, was älter ist oder doppelt käme", () => {
  const past = hour(["13:50", {}], ["14:00", {}], ["14:30", {}], ["15:00", {}]);
  const state = stand([office("x", person("a", "spiel", load(7)))], measured({ cpu: 7 }));
  const { moments, fresh, end } = history(past, state);
  assert.deepEqual(moments.map((each) => each.at), [ms("14:00"), ms("14:30"), ms("15:00")]);
  assert.equal(moments.at(-1).rows.get("a").cpu, 7);
  assert.equal(fresh, true);
  assert.equal(end, ms("15:00"));
});

test("fällt die Messung aus, steht der letzte Wert dort, wo er gemessen wurde, und heißt nicht „Jetzt“", () => {
  const broken = { quellen: [{ name: "Last", ok: false, hinweis: "", zuletzt: at("14:40") }] };
  const state = stand([office("x", person("a", "spiel", load(7)))], { ...measured(), ...broken });
  const record = history(hour(["14:30", {}], ["14:40", {}]), state);
  assert.deepEqual(record.moments.map((each) => each.at), [ms("14:30"), ms("14:40")]);
  assert.deepEqual(when(record, 1, state), { time: "14:40 Uhr", ago: "vor 20 min" });
  const longAgo = { ...state, quellen: [{ name: "Last", ok: false, hinweis: "", zuletzt: at("13:30") }] };
  assert.deepEqual(history([], longAgo).moments, []);
});

test("ohne Messung ist die Stunde leer", () => {
  assert.deepEqual(history([], stand([])).moments, []);
});

test("gestapelt wird nach Büro und Tisch, dann Sessions ohne Büro, WSL und ganz oben Übriges", () => {
  const people = [office("x", person("b", "tester"), person("a", "leitung"), person("frei", null)), office("y", person("c", "leitung"))];
  const others = [other("Übriges", load(90)), other("WSL", load(5)), other("Rezepte", load(3), "s-1")];
  const record = history(hour(["14:20", { c: load(50), b: load(1), frei: load(1), a: load(1), fort: load(9) }, others]), stand(people));
  const all = entities(record, stand(people), "x");
  assert.deepEqual(all.map(({ name }) => name), ["Name a", "Name b", "Name frei", "Name c (Büro y)", "Nicht mehr da", "Rezepte", "WSL", "Übriges"]);
  assert.deepEqual(all.map(({ person: id }) => id), ["a", "b", "frei", "c", null, null, null, null]);
  assert.deepEqual(all.map(({ rest }) => rest), [false, false, false, false, false, false, true, true]);
  // Ohne Tisch in diesem Büro ist die Farbe vielleicht schon vergeben, deshalb gestreift. Grau ist es nie.
  assert.deepEqual(all.map(({ striped }) => striped), [false, false, true, true, true, true, false, false]);
  // Dieselbe Farbe wie am Tisch, was keiner Sitzung gehört, ist grau.
  assert.deepEqual(all.slice(0, 2).map(({ colour }) => colour), [deskColour("leitung"), deskColour("tester")]);
  assert.deepEqual(all.slice(-2).map(({ colour }) => colour), [REST.wsl, REST.others]);
});

test("nur der Posten WSL sagt dazu, was er ist, auch wenn eine Session so heißt", () => {
  const others = [other("WSL", load(3), "s-1"), other("WSL", load(5)), other("Übriges", load(90))];
  const record = history(hour(["14:20", {}, others]), stand([]));
  const all = entities(record, stand([]));
  const linux = "Alles, was in Linux auf diesem PC läuft";
  assert.deepEqual(all.map(({ name, about }) => [name, about]), [["WSL", ""], ["WSL", linux], ["Übriges", ""]]);
  const rows = table(record.moments[0], all, MACHINE, { by: "cpu", down: false });
  assert.deepEqual(rows.map(({ name, about }) => [name, about]), [["WSL", ""], ["WSL", linux], ["Übriges", ""]]);
});

test("wer hinzukommt, ändert weder Reihenfolge noch Farbe der anderen", () => {
  const people = [office("x", ...["leitung", "spiel", "grafik", "frei_1", "frei_2"].map((desk) => person(desk, desk)))];
  const of = (...ids) => entities(history(hour(["14:20", Object.fromEntries(ids.map((id) => [id, load(1)]))]), stand(people)), stand(people), "x");
  const all = of("frei_2", "grafik", "leitung", "frei_1", "spiel");
  const some = of("frei_2", "leitung", "grafik");
  assert.deepEqual(some, all.filter(({ id }) => some.some((each) => each.id === id)));
});

const TWO = [office("x", person("a", "leitung"), person("b", "spiel"))];
const drawn = (past, metric = CPU, state = stand(TWO)) => {
  const record = history(past, state);
  return stack(record, entities(record, state, "x"), metric, MACHINE);
};

test("die Flächen liegen lückenlos aufeinander und ergeben zusammen den Rechner", () => {
  const { layers, total } = drawn(hour(["14:00", { a: load(10), b: load(20) }], ["14:01", { a: load(30), b: load(20) }]));
  const [[a], [b]] = layers.map(({ areas }) => areas);
  assert.deepEqual(a.map(([, low, high]) => [low, high]), [[0, 0.1], [0, 0.3], [0, 0.3]]);
  assert.deepEqual(b.map(([, low]) => low), a.map(([, , high]) => high));
  assert.deepEqual(total, [b.map(([x, , high]) => [x, high])]);
  // Ein Augenblick gilt 15 Sekunden, so weit reicht die Fläche.
  assert.deepEqual(a.map(([x]) => Math.round(x * 3600)), [0, 60, 75]);
});

test("RAM und Kartenspeicher messen sich am ganzen Rechner, und nichts ragt oben hinaus", () => {
  const some = { a: load(0, { ram_mb: 16_384, vram_mb: 6144 }), b: load(0, { ram_mb: 24_576, vram_mb: 3072 }) };
  assert.deepEqual(drawn(hour(["14:00", some]), RAM).total[0][0], [0, 1]);
  assert.deepEqual(drawn(hour(["14:00", some]), VRAM).total[0][0], [0, 0.75]);
  // Ohne eigene Karte gibt es dort nichts zu teilen.
  const record = history(hour(["14:00", some]), stand(TWO));
  assert.deepEqual(stack(record, entities(record, stand(TWO)), VRAM, { ...MACHINE, vram_gesamt_mb: 0 }).total[0][0], [0, 0]);
});

test("wo nicht gemessen wurde, bleibt eine Lücke, und wer nichts braucht, hat keine Fläche", () => {
  const { layers, total } = drawn(hour(["14:00", { a: load(5) }], ["14:01", { a: load(5) }], ["14:10", { a: load(5) }], ["14:11", { a: load(5), b: load(1) }], ["14:12", { a: load(5) }]));
  assert.equal(total.length, 2);
  assert.equal(layers[0].areas.length, 2);
  // `b` beginnt und endet auf der Kante darunter, statt mitten im Verlauf zu springen.
  const [[...rise]] = layers[1].areas;
  assert.deepEqual(rise.map(([, low, high]) => high > low), [false, true, false]);
  assert.equal(layers[1].areas.length, 1);
});

test("der Zeiger trifft den nächsten Augenblick und dessen Fläche", () => {
  const record = history(hour(["14:00", {}], ["14:30", { a: load(20), b: load(30) }], ["14:45", {}]), stand(TWO));
  assert.deepEqual([0, 0.2, 0.3, 0.5, 0.62, 0.64, 1].map((x) => nearest(record, x)), [0, 0, 1, 1, 1, 2, 2]);
  assert.deepEqual(record.moments.map((moment) => position(record, moment)), [0, 0.5, 0.75]);
  const all = entities(record, stand(TWO), "x");
  assert.deepEqual([0, 0.19, 0.21, 0.49, 0.51, 1].map((y) => layerAt(record.moments[1], all, CPU, MACHINE, y)), ["a", "a", "b", "b", null, null]);
});

test("über jedem Verlauf steht, wie viel es war, wer am meisten hatte und womit", () => {
  const blender = load(34, { gpu: 48, programme: [program("Claude", { cpu: 2 }), program("Blender", { cpu: 32, gpu: 48 })] });
  const record = history(hour(["14:30", { a: load(3), b: blender }, [], machine({ cpu: 61.4, gpu: 48 })]), stand(TWO));
  const all = entities(record, stand(TWO), "x");
  const [moment] = record.moments;
  const { colour } = all[1];
  assert.deepEqual(plain(summary(moment, all, CPU)), { total: "61 %", top: { id: "b", name: "Name b", colour, striped: false, text: "34 %" }, program: "Blender 32 %" });
  assert.equal(plain(summary(moment, all, GPU)).program, "Blender 48 %");
  assert.deepEqual(plain(summary(moment, all, VRAM)), { total: "0,0 GB", top: null, program: "" });
});

const rowsOf = (people, sort, state = stand([office("x", ...Object.keys(people).map((id) => person(id, null)))])) => {
  const record = history(hour(["14:30", people]), state);
  return plain(table(record.moments[0], entities(record, state, "x"), MACHINE, sort));
};
const DOWN = { by: "cpu", down: true };

test("pro Session eine Zeile, darunter ihre Programme, die größten zuerst", () => {
  const rows = rowsOf(
    {
      a: load(3),
      b: load(34, { ram_mb: 5734, programme: [program("Claude", { cpu: 2, ram_mb: 512 }), program("Blender", { cpu: 32, anzahl: 3 }), program("Leerlauf", { cpu: 0.2 })] }),
    },
    DOWN,
  );
  assert.deepEqual(rows.map(({ kind, name, program: single }) => [kind, name, single]), [
    ["session", "Name b", ""], ["program", "Blender (3)", undefined], ["program", "Claude", undefined], ["session", "Name a", "Claude"],
  ]);
  assert.deepEqual(rows[0].cells.map(({ text }) => text), ["34 %", "5,6 GB", "0 %", "0,0 GB"]);
  assert.deepEqual(rows[0].cells.map(({ share }) => Math.round(share * 100)), [34, 17, 0, 0]);
  // Der Zeiger auf einem Programm meint seine Sitzung.
  assert.deepEqual(rows.map(({ of }) => of), ["b", "b", "b", "a"]);
  assert.equal(new Set(rows.map(({ id }) => id)).size, rows.length);
});

test("sortieren lässt sich nach jeder Spalte, und gleich Angezeigtes springt nicht", () => {
  const people = { a: load(3.1, { ram_mb: 900 }), b: load(3.4, { ram_mb: 100 }), c: load(1, { ram_mb: 500 }) };
  const names = (sort) => rowsOf(people, sort).filter(({ kind }) => kind === "session").map(({ name }) => name.at(-1)).join("");
  assert.equal(names(DOWN), "abc");
  assert.equal(names({ by: "cpu", down: false }), "cab");
  assert.equal(names({ by: "ram_mb", down: true }), "acb");
  assert.equal(names({ by: "name", down: false }), "abc");
  assert.equal(names({ by: "name", down: true }), "cba");
});

test("Zahlen beginnen mit der größten, Namen mit A, ein zweiter Klick dreht um", () => {
  assert.deepEqual(resorted(DOWN, "gpu"), { by: "gpu", down: true });
  assert.deepEqual(resorted(DOWN, "name"), { by: "name", down: false });
  assert.deepEqual(resorted(DOWN, "cpu"), { by: "cpu", down: false });
});

test("Zeiten stehen in der Uhr des Rechners, nicht in der des Browsers", () => {
  const state = stand([], measured());
  const record = history(hour(["14:30", {}], ["14:59:30", {}]), state);
  assert.deepEqual([0, 1, 2].map((index) => when(record, index, state)), [
    { time: "14:30 Uhr", ago: "vor 30 min" }, { time: "14:59 Uhr", ago: "vor 30 s" }, { time: "Jetzt", ago: "" },
  ]);
});

test("unter dem Verlauf stehen die Viertelstunden, keine ragt über den Rand", () => {
  const marks = (zeit) => ticks({ end: Date.parse(zeit) }, { zeit }).map(({ x, text }) => [Math.round(x * 60), text]);
  assert.deepEqual(marks(at("15:00")), [[15, "14:15"], [30, "14:30"], [45, "14:45"]]);
  assert.deepEqual(marks(at("15:07")), [[8, "14:15"], [23, "14:30"], [38, "14:45"], [53, "15:00"]]);
  // Eine Zeitzone, die nicht auf die volle Stunde fällt.
  assert.deepEqual(marks("2026-12-28T19:45:00+05:45"), [[15, "19:00"], [30, "19:15"], [45, "19:30"]]);
});
