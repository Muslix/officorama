// Was an Aufgabenwand und schwarzem Brett hängt: welcher Zettel wo, und wie er dorthin kommt. Reine Logik über dem
// Stand, wie `crew.mjs`: Die Zeit kommt von außen. Wie ein Zettel aussieht, steht in `boards.mjs`.

import { COLUMNS } from "../kanban.mjs";
import { BOARD, TASK_WALL } from "./floorplan.mjs";

/** So lange wandert eine Karte in eine andere Spalte. */
export const WANDER = 1.6;
/** So lange rückt ein Zettel zurecht, wenn neben ihm Platz wird oder er gerade aufgehängt wurde. */
export const SHIFT = 0.5;

/** Je voller, desto kleiner: Zettel nebeneinander und untereinander. Mehr als das letzte Raster hängen nur in der großen Ansicht. */
const TASK_GRIDS = [[2, 4], [3, 6], [4, 8]];
const BOARD_GRIDS = [[4, 2], [5, 3], [6, 4], [8, 5]];
const MOST_NOTES = 40;
/** Von hier gleitet ein neuer Zettel an seinen Platz: aus der Hand dessen, der vor dem Brett steht. */
const HAND = [9.62, 1.2, 9.94, 1.46];

const inner = { from: TASK_WALL.from + 0.1, to: TASK_WALL.to - 0.1, bottom: TASK_WALL.bottom + 0.09, top: TASK_WALL.top - 0.6 };
const PIN_BOARD = { from: BOARD.from + 0.12, to: BOARD.to - 0.12, bottom: BOARD.bottom + 0.1, top: BOARD.top - 0.44 };

/** Die Fläche einer Spalte unter ihrer Überschrift. */
export function columnArea(column) {
  const wide = (inner.to - inner.from) / COLUMNS.length;
  const from = inner.from + COLUMNS.indexOf(column) * wide;
  return { ...inner, from: from + 0.04, to: from + wide - 0.04 };
}

/** Plätze für `count` Zettel auf einer Fläche als `[s0, z0, s1, z1]`, von links oben, höchstens so viele, wie hinpassen. */
function slots({ from, to, bottom, top }, grids, count) {
  const [across, down] = grids.find(([a, b]) => a * b >= count) ?? grids.at(-1);
  const [wide, high] = [(to - from) / across, (top - bottom) / down];
  return Array.from({ length: Math.min(count, across * down) }, (_, index) => {
    const [s, z] = [from + (index % across) * wide, top - (Math.floor(index / across) + 1) * high];
    return [s + wide * 0.07, z + high * 0.09, s + wide * 0.93, z + high * 0.91];
  });
}

/** Alles, was laut Stand hängt, je Kennung mit seinem Platz. */
function wanted(team, wall, notes) {
  const found = new Map();
  const put = (pins, area, grids, latest) => {
    const places = slots(area, grids, pins.length);
    const first = latest ? pins.length - places.length : 0;
    pins.slice(first, first + places.length).forEach((pin, index) => found.set(pin.key, { ...pin, to: places[index] }));
  };
  for (const [column, pins] of wall ?? []) put(pins, columnArea(column), TASK_GRIDS, column === "fertig");
  // Die Änderung aus dem Rückblick hängt immer vorn, auch wenn für die ältesten Zettel kein Platz mehr ist.
  const decision = team ? decisionOf(team) : [];
  put([...decision, ...notes.slice(-(MOST_NOTES - decision.length))], PIN_BOARD, BOARD_GRIDS, true);
  return found;
}

/** Was im letzten Rückblick beschlossen wurde, hängt als eigene Karte am Brett, bis der nächste etwas anderes beschließt. */
export const decisionKey = ({ nummer }) => `aenderung:${nummer}`;

function decisionOf({ rueckblick: review }) {
  if (!review?.aenderung) return [];
  const speech = review.beitraege.find(({ art }) => art === "aenderung");
  return [{ key: decisionKey(review), column: "brett", decision: true, who: speech?.rolle ?? "", person: speech?.person ?? null }];
}

const soft = (share) => share * share * (3 - 2 * share);
const same = (a, b) => a.every((value, index) => Math.abs(value - b[index]) < 1e-6);

export class Pinned {
  /** @type {Map<string, object>} je Kennung: Spalte, von wem, woher (`from`), wohin (`to`) und seit wann unterwegs */
  #pins = new Map();
  /** Alle Zettel am Brett, auch die, für die im Raum kein Platz mehr ist; `null`, solange das Board nicht da ist. */
  #notes = null;

  /**
   * Ein neuer Stand. `first`: Was schon da ist, hängt schon, ebenso alles, wenn das Board erst dazukommt.
   * @param {object | null} team davon hängt am Brett nur die Änderung aus dem Rückblick
   * @param {Map<string, object[]> | null} wall was an der Aufgabenwand hängt (`wallOf`); `null`, bis das Board da ist
   * @param {object[] | null} notes die Zettel am Brett (`notesOf`); `null`, bis das Board da ist
   * @returns {{key: string, person: string | null}[]} neue Zettel fürs Brett, die jemand aufhängen kann
   */
  show(team, now, first, wall, notes) {
    const before = this.#pins;
    const next = wanted(team, wall, notes ?? []);
    this.#pins = new Map([...next].map(([key, pin]) => {
      const old = before.get(key);
      if (!old) return [key, { ...pin, from: pin.to, since: now, lasts: 0, held: false }];
      if (same(old.to, pin.to)) return [key, { ...old, ...pin }];
      return [key, { ...old, ...pin, from: placeAt(old, now).at, since: now, lasts: old.column === pin.column ? SHIFT : WANDER }];
    }));
    const known = this.#notes;
    // Eine neue Änderung hängt die Leitung auf wie jeden anderen Zettel. Die vorige nimmt sie dabei ab.
    const decided = first || !known || !team ? [] : decisionOf(team).filter(({ key }) => !before.has(key));
    this.#notes = notes && notes.map(({ key }) => key);
    const fresh = first || !known || !notes ? [] : this.#notes.filter((key) => !known.includes(key));
    return [...decided.map(({ key }) => key), ...fresh].filter((key) => this.#pins.has(key)).map((key) => ({ key, person: this.#pins.get(key).person }));
  }

  /** `carried`: Zettel, die noch jemand in der Hand hat. Hängt einer davon jetzt, gleitet er an seinen Platz. */
  step(now, carried) {
    for (const [key, pin] of this.#pins) {
      const held = carried.has(key);
      if (pin.held && !held) Object.assign(pin, { from: HAND, since: now, lasts: SHIFT });
      pin.held = held;
    }
  }

  /** Alles hängt sofort dort, wo es hingehört. */
  settle() {
    for (const pin of this.#pins.values()) Object.assign(pin, { from: pin.to, lasts: 0, held: false });
  }

  /** Was gerade zu sehen ist. `lift` ist 0 bis 1: So weit ist eine Karte von der Wand abgehoben, solange sie wandert. */
  visible(now) {
    return [...this.#pins.values()].filter(({ held }) => !held).map(({ key, column, decision = false, who, person, ...pin }) => ({ key, column, decision, who, person, ...placeAt(pin, now) }));
  }
}

function placeAt({ from, to, since, lasts }, now) {
  const share = lasts ? Math.min(1, (now - since) / lasts) : 1;
  if (share >= 1) return { at: to, lift: 0 };
  const along = soft(share);
  return { at: from.map((value, index) => value + (to[index] - value) * along), lift: lasts === WANDER ? Math.sin(Math.PI * share) : 0 };
}
