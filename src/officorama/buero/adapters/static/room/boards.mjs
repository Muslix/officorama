// Aufgabenwand, schwarzes Brett und Arbeitsregeln: die leeren Tafeln für den Hintergrund und darauf alles, was `pinned.mjs` und `rules.mjs` aufhängen.
// Der Text dazu steht als HTML darüber (`signs.mjs`) und ganz in der großen Ansicht (`panels/boards.mjs`).

import { COLUMNS } from "../kanban.mjs";
import { fingerprint, mix, roleColour, WAITING } from "./colours.mjs";
import { BOARD, RULES, SLIP_BOX, TASK_WALL } from "./floorplan.mjs";
import { rounded } from "./pen.mjs";
import { columnArea } from "./pinned.mjs";
import { MOST_RULES, slips, strokes } from "./rules.mjs";

const PAPER = "#fbfbf8";
const INK = "#7f9296";
/** So hell sind die Tafeln am Abend: Man soll sehen, was daran hängt. */
const LIT = 0.5;

/** Punkt auf der rechten Wand: `f` ragt in den Raum. */
const right = (f, s, z) => [s, f, z];
const across = (f, s0, z0, s1, z1) => [right(f, s0, z0), right(f, s1, z0), right(f, s1, z1), right(f, s0, z1)];

/** Eine Tafel mit Rahmen. Wo sie hängt, liegt ein leichter Schatten auf der Wand. */
export function hung(pen, { from, to, bottom, top }, frame, fill) {
  for (const grow of [0.09, 0.05, 0.02]) {
    pen.face(rounded(from + 0.03, bottom - grow - 0.02, to + grow, top - 0.02, 0.04).map(([s, z]) => right(0, s, z)), `rgb(${pen.mood.shadow.join(" ")} / 0.07)`);
  }
  pen.plate(right, 0, 0.05, [from, bottom, to, top], 0.03, frame);
  return pen.plate(right, 0.045, 0.052, [from + 0.05, bottom + 0.05, to - 0.05, top - 0.05], 0.02, fill);
}

/** Die Tafeln, noch leer. */
export function emptyBoards(pen) {
  const { light } = pen;
  pen.light = LIT;
  hung(pen, TASK_WALL, "#dfe5e5", "#f8faf9");
  for (const column of COLUMNS.slice(1)) {
    const s = columnArea(column).from - 0.04;
    pen.line([right(0.053, s, TASK_WALL.bottom + 0.12), right(0.053, s, TASK_WALL.top - 0.62)], pen.colour("#c3cfd0"), 0.9);
  }
  hung(pen, BOARD, "#8c9a9a", "#55706f");
  hung(pen, RULES, "#dfe5e5", "#f8faf9");
  pen.light = light;
}

const boxOf = ({ from, to, bottom, top }) => [from, 0, bottom, to, 0.05, top];
const numbers = (values) => values.map((value) => Math.round(value * 500)).join(" ");

/**
 * Was an den Tafeln hängt, als zwei Dinge: So zeichnet eine wandernde Karte nur ihre Tafel neu, nicht den ganzen Raum.
 * @param {ReturnType<import("./pinned.mjs").Pinned["visible"]>} pins
 * @param {Map<string, {desk: string}>} looks Aussehen je Person: Ihre Tischfarbe hat auch ihr Zettel
 * @param {object} office dort steht, wo eine Rolle sitzt, die gerade niemand hat
 */
export function pinnedThings(pins, looks, office) {
  const thing = (id, place, shown) => {
    const papers = shown.map((pin) => ({ ...pin, colour: looks.get(pin.person)?.desk ?? roleColour(pin.who, office) }));
    // Was gerade wandert, liegt über den anderen.
    papers.sort((a, b) => a.lift - b.lift);
    const key = papers.map((pin) => `${pin.key} ${pin.column} ${pin.colour} ${numbers([...pin.at, pin.lift])}`).join("|");
    return {
      at: [(place.from + place.to) / 2, 0],
      box: boxOf(place),
      light: LIT,
      layers: [{ id, key, reach: 0.1, draw: (pen) => papers.forEach((pin) => paper(pen, pin)) }],
    };
  };
  return [
    thing("karten", TASK_WALL, pins.filter(({ column }) => column !== "brett")),
    thing("brettzettel", BOARD, pins.filter(({ column }) => column === "brett")),
  ];
}

/**
 * Was an der Tafel mit den Arbeitsregeln hängt. Ein Vorschlag wartet auf den Nutzer, darum sieht er aus wie eine offene Frage.
 * @param {number} valid so viele Regeln gelten
 * @param {number} waiting so viele hat die Leitung vorgeschlagen
 */
export function ruleMarks(valid, waiting) {
  const [lines, papers] = [strokes(valid, waiting), slips(waiting)];
  const draw = (pen) => {
    for (const [from, to, z] of lines) pen.line([right(0.053, from, z), right(0.053, to, z)], pen.colour(INK), 1.2);
    papers.forEach((at, index) => paper(pen, { key: `vorschlag:${index}`, column: "fragen", at, lift: 0 }));
  };
  return {
    at: [(RULES.from + RULES.to) / 2, 0],
    box: boxOf(RULES),
    light: LIT,
    layers: [{ id: "regeln", key: `${Math.min(valid, MOST_RULES)} ${papers.length}`, reach: 0.1, draw }],
  };
}

/** So viele Zettel schauen höchstens aus dem Kasten. */
const PEEKING = 5;

/** Der Kasten für Beiträge. Je offenem schaut oben ein Zettel heraus. */
export function slipBox(open) {
  const { from, to, bottom, top, depth } = SLIP_BOX;
  const count = Math.min(open, PEEKING);
  const draw = (pen) => {
    pen.box([from, 0, bottom, to, depth, top], "#8c9a9a");
    // Der Schlitz, und darin, was noch offen ist: hinten zuerst.
    pen.face(level([from + 0.05, to - 0.05], [0.045, depth - 0.045], top + 0.002), pen.colour("#3b4a4b"));
    for (let index = 0; index < count; index += 1) {
      const f = 0.055 + (index * (depth - 0.11)) / PEEKING;
      const s = from + 0.07 + ((index * 3) % PEEKING) * 0.03;
      const lean = (index % 2 ? 1 : -1) * 0.012;
      pen.face([right(f, s, top), right(f, s + 0.13, top), right(f, s + 0.13 + lean, top + 0.09), right(f, s + lean, top + 0.09)], pen.colour(PAPER, 0.4));
      pen.line([right(f, s + 0.03 + lean, top + 0.055), right(f, s + 0.1 + lean, top + 0.055)], pen.colour(INK), 0.8);
    }
  };
  return { at: [(from + to) / 2, 0], box: [from, 0, bottom, to, depth, top + 0.1], light: LIT, layers: [{ id: "kasten", key: `${count}`, reach: 0.1, draw }] };
}

/** Eine waagerechte Fläche in der Höhe `z`. */
const level = ([s0, s1], [f0, f1], z) => [right(f0, s0, z), right(f0, s1, z), right(f1, s1, z), right(f1, s0, z)];

/** Ein Zettel: hängt ein wenig schief, jeder immer gleich. Eine offene Frage an den Nutzer ist ganz bernsteinfarben, die Änderung aus dem Rückblick petrol. */
function paper(pen, { key, column, decision, colour, at: [s0, z0, s1, z1], lift }) {
  const [wide, high] = [s1 - s0, z1 - z0];
  const lean = (((fingerprint(key) % 100) / 100 - 0.5) * 0.09 + 0.05 * lift) * high;
  const f = 0.056 + 0.1 * lift;
  const on = (a, b) => right(f, s0 + a * wide + (b - 0.5) * lean, z0 + b * high + (a - 0.5) * lean);
  const cast = 0.05 + 0.25 * lift;
  pen.face([on(cast, -cast), on(1 + cast, -cast), on(1 + cast, 0.9 - cast), on(cast, 0.9 - cast)], `rgb(${pen.mood.shadow.join(" ")} / 0.16)`);
  const sheet = [on(0, 0), on(1, 0), on(1, 1), on(0, 1)];
  const question = column === "fragen";
  const ink = question ? (pen.mood.evening ? "#5a3f0c" : "#f3dfc0") : pen.colour(decision ? "#e6f2f1" : INK);
  if (question) pen.face(sheet, WAITING[pen.mood.evening ? "dark" : "light"]);
  else if (column === "brett") {
    pen.face(sheet, pen.colour(decision ? "#0f5c5e" : PAPER, 0.5));
    pen.ball(right(f + 0.012, ...on(0.5, 0.93).filter((_, axis) => axis !== 1)), 0.026, decision ? "#e6f2f1" : colour);
  } else {
    pen.face(sheet, pen.colour(mix(colour, "#ffffff", column === "fertig" ? 0.86 : 0.72), 0.3));
    pen.face([on(0, 0.8), on(1, 0.8), on(1, 1), on(0, 1)], pen.colour(mix(colour, "#ffffff", column === "fertig" ? 0.45 : 0.05)));
  }
  if (column === "fertig" && !lift) return pen.line([on(0.3, 0.42), on(0.45, 0.2), on(0.74, 0.64)], pen.colour("#3f7d5c"), 1.6);
  for (const [height, end] of [[0.6, 0.86], [0.4, 0.78], [0.2, 0.5]]) pen.line([on(0.14, height), on(end, height)], ink, 0.8);
}
