// Der Tagesverlauf: aus einem Tag von `GET /api/verlauf` werden Achse, Bänder, Marken und Sätze. Reine Logik; wie es
// aussieht, steht in `panels/day.mjs`. Gerechnet wird mit der Uhrzeit im Text, nie mit der Zeitzone des Browsers.
// Wird die Uhr zurückgestellt, liegt die doppelte Stunde deshalb übereinander.

import { duration, shortDate, UNKNOWN } from "./amounts.mjs";
import { clock, condition, sentence } from "./sentences.mjs";
import { date as dated, text as said } from "./texts.mjs";

const HOUR = 3600;
const DAY = 24 * HOUR;
/** So viele Stunden zeigt die Achse mindestens, sonst wäre ein Tag nach zehn Minuten lauter Lücken. */
const FEWEST_HOURS = 3;
/** Mehr Stunden als das beschriftet niemand einzeln. */
const MOST_LABELS = 12;
/** Zustände, die ein Band hat, in der Reihenfolge der Legende. */
export const BANDS = ["arbeitet", "wartet_auf_dich", "hold", "frei", "unbekannt"];
/** Marken über und unter dem Band, in der Reihenfolge der Legende, mit ihrem Schlüssel im Katalog. */
export const SIGNS = { commit: "day.commit", zusammenfassung: "day.compaction", hold: "day.hold", meeting: "meeting.title", nachricht: "day.message" };

const noon = (day) => new Date(`${day}T12:00:00Z`);

/** Der Tag eines Zeitpunkts, `2026-12-28`. */
export const dayOf = (time) => time.slice(0, 10);

export function shifted(day, by) {
  const date = noon(day);
  date.setUTCDate(date.getUTCDate() + by);
  return dayOf(date.toISOString());
}

/** „Montag, 28. Dezember“, dazu „heute“ oder „gestern“. */
export function dayTitle(day, today) {
  const near = day === today ? said("day.today") : day === shifted(today, -1) ? said("day.yesterday") : "";
  return { name: dated(noon(day), { weekday: "long", day: "numeric", month: "long" }), near };
}

/** Wohin man blättern kann; `null`, wo es nichts mehr gibt. */
export function neighbours(day, today, first) {
  return { before: first !== null && day > first ? shifted(day, -1) : null, after: day < today ? shifted(day, 1) : null };
}

/** Sekunde des Tages, aus der Uhrzeit im Text. Was davor oder danach liegt, gilt als Anfang oder Ende. */
function second(time, day) {
  if (dayOf(time) !== day) return dayOf(time) < day ? 0 : DAY;
  const [hours, minutes, seconds] = time.slice(11, 19).split(":").map(Number);
  return hours * HOUR + minutes * 60 + seconds;
}

/**
 * @param {object} day `GET /api/verlauf`
 * @param {object} state der Stand, für „jetzt“ und die Reihenfolge der Personen
 * @param {string[]} offices Kennungen der Büros, die zu sehen sind
 * @param {Map<string, string>} known Name zu jeder Kennung
 */
export function dayView(day, state, offices, known) {
  const shown = day.bueros.filter(({ id }) => offices.includes(id));
  const at = (time) => second(time, day.tag);
  const recorded = day.aufgezeichnet.map(({ von, bis }) => [at(von), at(bis)]);
  const times = [...recorded.flat(), ...shown.flatMap(({ marken }) => marken.map(({ zeit }) => at(zeit)))];
  if (!times.length) return null;

  const now = dayOf(state.zeit) === day.tag ? at(state.zeit) : null;
  const [begin, end] = span(times);
  const x = (value) => (Math.min(end, Math.max(begin, value)) - begin) / (end - begin);
  const piece = (from, until) => ({ x: x(from), width: x(until) - x(from) });
  const step = Math.ceil((end - begin) / HOUR / MOST_LABELS) * HOUR;
  const hours = [];
  for (let hour = begin; hour <= end; hour += HOUR) {
    const labelled = (hour - begin) % step === 0;
    hours.push({ x: x(hour), text: labelled ? `${`${hour / HOUR}`.padStart(2, "0")}:00` : "" });
  }
  return {
    hours,
    now: now === null ? null : x(now),
    gaps: gaps(recorded, begin, Math.min(end, now ?? end)).map(([from, until]) => piece(from, until)),
    /** Der Zeitpunkt an einer Stelle der Achse, 0 bis 1, als Sekunde des Tages. */
    second: (place) => begin + place * (end - begin),
    offices: shown.map((office) => officeView(office, state, known, { at, x, piece })),
  };
}

/** Volle Stunden, die alles umfassen. Ein kurzer Tag wächst nach hinten, am Abend nach vorn. */
function span(times) {
  let begin = Math.floor(Math.min(...times) / HOUR);
  let end = Math.ceil(Math.max(...times) / HOUR);
  end = Math.min(24, Math.max(end, begin + FEWEST_HOURS));
  begin = Math.min(begin, end - FEWEST_HOURS);
  return [begin * HOUR, end * HOUR];
}

/** Wann das Büro zu war und deshalb nichts mitgeschrieben hat. */
function gaps(recorded, begin, end) {
  const found = [];
  let covered = begin;
  for (const [from, until] of recorded) {
    if (from > covered) found.push([covered, Math.min(from, end)]);
    covered = Math.max(covered, until);
  }
  if (covered < end) found.push([covered, end]);
  return found.filter(([from, until]) => until > from);
}

function officeView({ id, personen, marken }, state, known, { at, x, piece }) {
  const office = state.bueros.find((each) => each.id === id);
  const marks = marken.map((mark) => ({ kind: mark.art, time: mark.zeit, x: x(at(mark.zeit)), text: markText(mark, known), row: textRow(mark, known), of: ownerOf(mark) }));
  const spans = new Map(personen.map((person) => [person.id, person.zeiten]));
  const present = office?.personen.map((person) => person.id) ?? [];
  const everybody = new Set([...present.filter((person) => spans.has(person)), ...spans.keys(), ...marks.map(({ of }) => of).filter(Boolean)]);
  const people = [...everybody].map((person) => {
    const times = spans.get(person) ?? [];
    const own = marks.filter(({ of }) => of === person);
    const holds = times.filter(({ zustand }) => zustand === "hold").map(({ von, bis }) => {
      const text = said("day.held", { name: nameOf(person, known), time: clock(bis) });
      return { kind: "hold", time: von, x: x(at(von)), text, row: { text, cut: false, folds: false }, of: person };
    });
    return {
      id: person,
      name: nameOf(person, known),
      person: office?.personen.find((each) => each.id === person) ?? null,
      ...worked(times, at),
      bands: BANDS.map((state) => ({ state, pieces: times.filter(({ zustand }) => zustand === state).map(({ von, bis }) => piece(at(von), at(bis))) })),
      times: times.map(({ zustand, von, bis }) => ({ from: at(von), until: at(bis), text: stretchText(zustand, von, bis, at(bis) - at(von)) })),
      signs: inOrder([...own.filter(({ kind }) => kind !== "nachricht"), ...holds]),
      messages: own.filter(({ kind }) => kind === "nachricht"),
    };
  });
  const team = marks.filter(({ of }) => of === null);
  return { id, name: office?.name ?? "", people, team, meetings: team.filter(({ kind }) => kind === "meeting").map((mark) => mark.x) };
}

const inOrder = (marks) => marks.toSorted((a, b) => a.x - b.x);

/** In wessen Zeile eine Marke steht; `null` ist die des Teams. Eine Nachricht steht bei dem, der sie schrieb, die des Nutzers beim Empfänger. */
function ownerOf({ art, von, an, person }) {
  if (art !== "nachricht") return person;
  return von === "du" ? an : von;
}

const nameOf = (person, known) => known.get(person) ?? said("person.somebody");

/** Eine Marke als Satz, wie ihn der Zeiger nennt. */
export function markText({ art, von, an, person, text }, known) {
  // Aufgezeichnet sind nur die Worte: Ohne sie waren es Anhänge.
  if (art === "nachricht" && !text) return said("day.no_words", { sender: nameOf(von, known), recipient: nameOf(an, known) });
  if (art === "nachricht") return sentence({ art, von, an, text }, known);
  if (art === "meeting") return said("event.meeting");
  const name = nameOf(person, known);
  if (art === "zusammenfassung") return said("day.compacted", { name, number: text });
  return person ? said("day.commit_by", { name, title: text }) : said("day.commit_alone", { title: text });
}

/** Dieselbe Marke als Zeile für `panels/unfolding.mjs`: Eine Nachricht, von der nur der Anfang dasteht, lässt sich aufklappen. */
function textRow(mark, known) {
  const { art, id, von, an, text, gekuerzt: cut } = mark;
  if (art !== "nachricht" || !text) return { text: markText(mark, known), cut: false, folds: false };
  return { message: id, who: said("day.from_to", { sender: nameOf(von, known), recipient: nameOf(an, known) }), text, cut, folds: cut };
}

/**
 * Marken oder Treffer untereinander, je mit einer eigenen Kennung. Was sich aufklappen lässt, heißt wie die Nachricht:
 * So bleibt es offen, wenn ringsum anderes dazukommt.
 * @param {{row: object}[]} marks
 */
export const textRows = (marks) => marks.map((mark, index) => ({ ...mark.row, id: mark.row.folds ? mark.row.message : `${index}`, mark }));

const stretchText = (state, from, until, seconds) => said("day.stretch", { from: clock(from), until: clock(until), condition: condition({ zustand: state }), duration: duration(seconds) });

/** Wie lange jemand arbeitete, und alles zusammen als Satz für Vorleseprogramme. */
function worked(times, at) {
  const total = (state) => times.filter(({ zustand }) => zustand === state).reduce((sum, { von, bis }) => sum + at(bis) - at(von), 0);
  const amounts = BANDS.map((state) => [state, total(state)]).filter(([, seconds]) => seconds > 0);
  return {
    worked: workedText(amounts, total("arbeitet"), total("unbekannt"), times.length > 0),
    spoken: amounts.map(([state, seconds]) => `${condition({ zustand: state })} ${duration(seconds)}`).join(", ") || said("day.unrecorded"),
  };
}

/** Was unbekannt blieb, kann Arbeit gewesen sein: Dann steht es dabei, statt dass die Zeit zu kurz aussieht. */
function workedText(amounts, seconds, unknown, there) {
  if (!there || (unknown > 0 && amounts.length === 1)) return UNKNOWN;
  if (unknown > 0) return said("day.worked_partly", { duration: duration(seconds), unknown: duration(unknown) });
  return said("day.worked", { duration: duration(seconds) });
}

/** Was an einer Stelle des Bandes war; `null`, wo nichts steht. */
export const stretchAt = ({ times }, second) => times.find(({ from, until }) => from <= second && second <= until)?.text ?? null;

/**
 * Marken, die zu nah beieinander liegen, werden eine. So bleibt jede mit dem Zeiger zu treffen.
 * @param {{x: number}[]} marks nach `x` geordnet
 * @param {number} apart kleinster Abstand, als Anteil der Achse
 */
export function bundled(marks, apart) {
  const bundles = [];
  for (const mark of marks) {
    const last = bundles.at(-1);
    if (last && mark.x - last.x < apart) last.marks.push(mark);
    else bundles.push({ x: mark.x, marks: [mark] });
  }
  return bundles.map(({ x, marks: inside }) => ({ id: `${inside[0].kind} ${inside[0].time} ${inside[0].text}`, x, marks: inside }));
}

/** Welche Marken gemeint sind, als Beschriftung für Vorleseprogramme. */
export function bundleLabel(marks) {
  const lines = marks.map(({ time, text }) => said("day.mark", { time: clock(time), words: text }));
  return lines.length > 1 ? said("day.marks", { count: lines.length, lines: lines.join("; ") }) : lines[0];
}

/** Ein Treffer der Suche als Zeile. Das Büro steht nur dabei, wenn es mehrere gibt. */
export function finding(hit, state, known) {
  return {
    day: dayOf(hit.zeit),
    office: hit.buero,
    when: said("time.moment", { date: shortDate(hit.zeit), time: clock(hit.zeit) }),
    where: state.bueros.length > 1 ? (state.bueros.find(({ id }) => id === hit.buero)?.name ?? "") : "",
    text: markText(hit, known),
    row: textRow(hit, known),
    time: hit.zeit,
  };
}
