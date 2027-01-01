// Die Ansicht „Last“ als reine Rechnung: die letzte Stunde, wer darin wie viel brauchte, und die Tabelle zu einem
// Augenblick. Gezeichnet wird in `panels/load.mjs`.

import { gigabytes, percent, whole } from "./amounts.mjs";
import { look, REST } from "./room/colours.mjs";
import { loadName, meaning } from "./sentences.mjs";
import { compare as comparing, text as phrase } from "./texts.mjs";

export const SPAN = 3_600_000;
/** So lange gilt ein Augenblick (Spec 5). */
const STEP = 15_000;
/** Liegt mehr dazwischen, wurde nicht gemessen: Dort bleibt eine Lücke. */
const GAP = 60_000;
const QUARTER = 900_000;
const OTHERS = "Übriges"; // kein Text: So nennt es die Messung.
const DESKS = ["leitung", "spiel", "grafik", "industrie", "performance", "tester", "frei_1", "frei_2", "frei_3"];

/** `label` spricht die Sprache, die gerade gilt, `most` ist, was der Rechner davon hat. */
export const METRICS = [
  { key: "cpu", label: () => "CPU", text: percent, axis: percent, most: () => 100 },
  { key: "ram_mb", label: () => "RAM", text: gigabytes, axis: whole, most: (machine) => machine.ram_gesamt_mb },
  { key: "gpu", label: () => "GPU", text: percent, axis: percent, most: () => 100 },
  { key: "vram_mb", label: () => phrase("load.vram"), text: gigabytes, axis: whole, most: (machine) => machine.vram_gesamt_mb },
];

/** `GET /api/last` als Augenblicke, das Älteste zuerst. */
export function readHour({ momente }) {
  return momente.map(({ zeit, rechner, personen, andere_last }) => moment(Date.parse(zeit), rechner, Object.entries(personen), andere_last));
}

/** Unter jeder Kennung eine Last: von Personen unter ihrer eigenen, sonst unter der Sitzung oder dem Namen. */
function moment(at, machine, people, others) {
  const rows = new Map(people);
  for (const row of others) rows.set(row.sitzung ?? row.name, row);
  return { at, machine, rows };
}

/** Was der Stand gerade zeigt. Fällt die Messung aus, ist es von da an alt. */
function present(state) {
  if (!state.rechner) return null;
  const source = state.quellen.find(({ name }) => name === "Last");
  const people = state.bueros.flatMap(({ personen }) => personen).filter(({ last }) => last);
  return moment(Date.parse((source?.ok ? null : source?.zuletzt) ?? state.zeit), state.rechner, people.map(({ id, last }) => [id, last]), state.andere_last);
}

/**
 * Die letzte Stunde bis zu diesem Stand.
 * @param {object[]} past aus `readHour`
 * @returns {{end: number, fresh: boolean, moments: object[]}} `fresh`: Der letzte Augenblick ist jetzt
 */
export function history(past, state) {
  const now = present(state);
  const end = Date.parse(state.zeit);
  const moments = past.filter(({ at }) => at > end - SPAN - STEP && at < (now?.at ?? end));
  if (now && now.at >= end - SPAN) moments.push(now);
  return { end, fresh: now?.at === end, moments };
}

/**
 * Alle, die in dieser Stunde etwas brauchten, von unten nach oben, wie sie im Verlauf liegen. Die Reihenfolge hängt an
 * Büro und Tisch: Wer kommt oder geht, bringt die anderen nicht durcheinander. `striped` ist, wer im gezeigten Büro an
 * keinem der neun Tische sitzt: Nur deren Farben sind sicher voneinander zu unterscheiden.
 * @param {string} [current] Büro, das gerade zu sehen ist; bei Leuten aus anderen steht es dabei
 */
export function entities({ moments }, state, current) {
  const people = new Map(state.bueros.flatMap((office, place) => office.personen.map((person) => [person.id, { person, office, place }])));
  const found = new Map();
  for (const { rows } of moments) for (const [id, load] of rows) found.set(id, load);
  return [...found]
    .map(([id, load]) => {
      const known = people.get(id);
      if (known) return somebody(known, current);
      const name = load.name === undefined ? phrase("load.gone") : loadName(load);
      const others = load.name === OTHERS;
      const session = load.name === undefined || load.sitzung !== null;
      if (session) return { id, name, about: "", person: null, rest: false, striped: true, colour: look({ id, tisch: null, rolle: null }).desk, order: [state.bueros.length, 0, name] };
      return { id, name, about: meaning(load), person: null, rest: true, striped: false, colour: others ? REST.others : REST.wsl, order: [state.bueros.length + 1, others ? 1 : 0, name] };
    })
    .sort((a, b) => a.order[0] - b.order[0] || a.order[1] - b.order[1] || (a.order[2] < b.order[2] ? -1 : 1));
}

function somebody({ person, office, place }, current) {
  const desk = DESKS.indexOf(person.tisch);
  return {
    id: person.id,
    name: office.id === current ? person.name : `${person.name} (${office.name})`,
    about: "",
    person: person.id,
    rest: false,
    striped: office.id !== current || desk < 0,
    colour: look(person).desk,
    order: [place, desk < 0 ? DESKS.length : desk, person.id],
  };
}

const share = (value, most) => (most > 0 ? Math.min(1, value / most) : 0);
const across = (at, end) => Math.max(0, 1 - (end - at) / SPAN);

/** Zerlegt die Stunde dort, wo nicht gemessen wurde. Ein Stück reicht bis zum Ende seines letzten Augenblicks. */
function stretches({ moments, end }) {
  const found = [];
  moments.forEach((moment, index) => {
    if (index === 0 || moment.at - moments[index - 1].at > GAP) found.push([]);
    found.at(-1).push(moment);
  });
  return found.map((stretch) => {
    const { at, rows } = stretch.at(-1);
    return [...stretch, { at: Math.min(end, at + STEP), rows }].map((each) => ({ x: across(each.at, end), rows: each.rows }));
  });
}

/**
 * Der gestapelte Verlauf: je Eintrag seine Flächen, je Fläche Punkte aus `[x, unten, oben]`, alles 0 bis 1. Wo jemand
 * nichts braucht, hat er keine Fläche. `total` ist die Oberkante von allem.
 */
export function stack(record, all, { key, most }, machine) {
  const whole = most(machine);
  const layers = all.map(({ id, colour, striped }) => ({ id, colour, striped, areas: [] }));
  const total = [];
  for (const stretch of stretches(record)) {
    const heights = stretch.map(() => 0);
    all.forEach(({ id }, layer) => {
      const values = stretch.map(({ rows }) => rows.get(id)?.[key] ?? 0);
      let area = null;
      values.forEach((value, index) => {
        const low = heights[index];
        heights[index] += value;
        if (value <= 0 && !(values[index - 1] > 0) && !(values[index + 1] > 0)) {
          area = null;
          return;
        }
        if (!area) layers[layer].areas.push((area = []));
        area.push([stretch[index].x, share(low, whole), share(heights[index], whole)]);
      });
    });
    total.push(stretch.map(({ x }, index) => [x, share(heights[index], whole)]));
  }
  return { layers, total };
}

/** Der Augenblick, der einer Stelle im Verlauf am nächsten liegt. `x` ist 0 vor einer Stunde und 1 jetzt. */
export function nearest({ moments, end }, x) {
  const at = end - SPAN * (1 - x);
  return moments.reduce((best, each, index) => (Math.abs(each.at - at) < Math.abs(moments[best].at - at) ? index : best), 0);
}

export const position = ({ end }, { at }) => across(at, end);

/** Wessen Fläche in diesem Augenblick auf der Höhe `y` liegt (0 unten, 1 ganz voll); `null` über allen. */
export function layerAt({ rows }, all, { key, most }, machine, y) {
  let height = 0;
  for (const { id } of all) {
    height += share(rows.get(id)?.[key] ?? 0, most(machine));
    if (y < height) return id;
  }
  return null;
}

/** Wie viel der Rechner in diesem Augenblick braucht, wer daran am meisten hat und womit. */
export function summary({ machine, rows }, all, { key, text }) {
  const most = (list, value) => list.reduce((best, each) => (value(each) > (best ? value(best) : 0) ? each : best), null);
  const top = most(all, ({ id }) => rows.get(id)?.[key] ?? 0);
  const program = top && most(rows.get(top.id).programme, (each) => each[key] ?? 0);
  return {
    total: text(machine[key]),
    top: top && { id: top.id, name: top.name, colour: top.colour, striped: top.striped, text: text(rows.get(top.id)[key]) },
    program: program ? `${loadName(program)} ${text(program[key])}` : "",
  };
}

/**
 * Die Zeilen der Tabelle: je Sitzung eine, darunter ihre Programme. Beide sind gleich sortiert, bei gleicher Anzeige bleibt
 * die feste Reihenfolge, sonst sprängen die Zeilen bei jeder Messung. Hat eine Sitzung nur ein Programm, steht es neben ihrem Namen.
 * @param {{by: string, down: boolean}} sort `by` ist `name` oder der Schlüssel einer Spalte
 */
export function table({ rows }, all, machine, { by, down }) {
  const metric = METRICS.find(({ key }) => key === by);
  const sorted = (list, load) => {
    const size = ({ [by]: value }) => (by === "cpu" || by === "gpu" ? Math.round(value) : Math.round(value / 102.4));
    const compare = metric ? (a, b) => size(load(a)) - size(load(b)) : (a, b) => comparing(a.name, b.name);
    return list.toSorted((a, b) => (down ? compare(b, a) : compare(a, b)));
  };
  const texts = (load) => METRICS.map(({ key, text }) => text(load[key] ?? 0));
  const present = all.filter(({ id }) => rows.has(id));
  return sorted(present, ({ id }) => rows.get(id)).flatMap(({ id, name, about, person, rest, colour, striped }) => {
    const load = rows.get(id);
    const programs = sorted(load.programme.filter((each) => texts(each).some((text) => /[1-9]/.test(text))), (each) => each);
    const label = (each) => (each.anzahl > 1 ? `${loadName(each)} (${each.anzahl})` : loadName(each));
    const single = programs.length === 1;
    return [
      {
        id, of: id, kind: "session", name, about, person, rest, colour, striped, program: single ? label(programs[0]) : "",
        cells: texts(load).map((text, index) => ({ text, share: share(load[METRICS[index].key], METRICS[index].most(machine)) })),
      },
      ...(single ? [] : programs.map((each) => ({ id: `${id}/${each.name}`, of: id, kind: "program", name: label(each), rest, cells: texts(each).map((text) => ({ text })) }))),
    ];
  });
}

/** Ein zweiter Klick auf dieselbe Spalte dreht die Reihenfolge um. Zahlen beginnen mit der größten, Namen mit A. */
export function resorted(sort, by) {
  return by === sort.by ? { by, down: !sort.down } : { by, down: by !== "name" };
}

/** Uhrzeit wie im Stand, nicht in der Zeitzone des Browsers. */
function local(state) {
  const shift = Date.parse(`${state.zeit.slice(0, 19)}Z`) - Date.parse(state.zeit);
  return { shift, clock: (at) => new Date(at + shift).toISOString().slice(11, 16) };
}

/** Wann ein Augenblick war. */
export function when({ end, fresh, moments }, index, state) {
  const { at } = moments[index];
  if (fresh && index === moments.length - 1) return { time: phrase("load.now"), ago: "" };
  const seconds = Math.round((end - at) / 1000);
  return { time: phrase("time.clock", { time: local(state).clock(at) }), ago: seconds < 60 ? phrase("load.seconds_ago", { seconds }) : phrase("load.minutes_ago", { minutes: Math.round(seconds / 60) }) };
}

/** Die Viertelstunden unter dem Verlauf. Am Rand steht keine, ihre Zahl ragte hinaus. */
export function ticks({ end }, state) {
  const { shift, clock } = local(state);
  const last = Math.floor((end + shift) / QUARTER) * QUARTER - shift;
  return [4, 3, 2, 1, 0]
    .map((back) => last - back * QUARTER)
    .map((at) => ({ x: 1 - (end - at) / SPAN, text: clock(at) }))
    .filter(({ x }) => x >= 0.09 && x <= 0.91);
}
