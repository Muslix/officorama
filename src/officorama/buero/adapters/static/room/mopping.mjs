// Wer putzt (Spec 2): wer das ist, wohin der Rundgang geht und wo Mopp und Eimer stehen. Reine Logik über den Grundriss.
// Wann jemand weiterzieht, regelt `crew.mjs`, wie es aussieht, steht in `motions.mjs` und `gear.mjs`.

import { DESKS, GUEST_PLACE, LEANING_PLACE, MOP_PLACES } from "./floorplan.mjs";
import { placeOf } from "./paths.mjs";

/** Mopp und Eimer sind bei ihr; sonst steht im selben Feld, an welchem Platz sie stehen. */
export const IN_HAND = "hand";
/** Dabei hält sie den Mopp in den Händen. */
export const MOPPING = new Set(["wischt", "lehnt", "haelt_inne"]);
/** So viele Sekunden dauern die Züge an einer Stelle, und danach das Ausdrücken. */
export const STROKES = 5.4;
export const WRINGING = 2.2;
/** So lange glänzt der Boden, und in so vielen Stufen lässt es nach. */
const SHINES = 6;
const LEVELS = 4;

const TOUR = MOP_PLACES.map(({ id }) => id);
const WITH_MOP = new Set([...TOUR, LEANING_PLACE.id]);
const DESK = new Map(DESKS.map((desk) => [desk.id, desk]));
const isBeside = (a, b) => a === b || GUEST_PLACE.get(a) === b;

/** Wer putzt: Auf dem Tisch seiner Rolle stehen Wischmopp und Eimer. Der Name der Rolle ist egal. */
export function cleaners({ personen, rollen = [] }) {
  const roles = new Set(rollen.filter(({ ausstattung }) => ausstattung === "reinigung").map(({ name }) => name));
  return personen.filter(({ rolle }) => roles.has(rolle));
}

/** An diese Plätze nimmt sie ihr Gerät mit, außerdem an ihren Tisch. */
export const takesMop = (place) => WITH_MOP.has(place);
export const isMopPlace = (place) => TOUR.includes(place);

/** Die nächste Stelle nach `current`, an der und neben der sonst niemand wischt; ohne `current` die erste. Gibt es keine, bleibt es dabei. */
export function nextSpot(current, others) {
  const from = TOUR.indexOf(current) + 1;
  const round = [...TOUR.slice(from), ...TOUR.slice(0, from)];
  return round.find((place) => place !== current && !others.some((other) => isBeside(other, place))) ?? current;
}

/** So lange bleibt sie an einer Stelle. */
export const dwell = (place) => STROKES + (placeOf(place).wrings ? WRINGING : 0);

/** Wohin sie geht, um ihr Gerät zu holen: Vor einem Tisch steht es so, dass man von der Seite herankommt. */
export const fetchFrom = (place) => (DESK.has(place) ? GUEST_PLACE.get(place) : place);

/** Wo der Eimer steht, wenn sie an `place` ist oder ihn dort gelassen hat: am eigenen Tisch vor der Vorderkante. */
export function pailAt(place) {
  const desk = DESK.get(place);
  if (desk) return [desk.seat[0] + 1.3 * desk.facing[0], desk.seat[1] + 1.3 * desk.facing[1]];
  const { at: [x, y], facing: [fx, fy], pail } = placeOf(place);
  return pail ?? [x - 0.36 * fx, y - 0.36 * fy];
}

/** Wie stark der Boden `since` Sekunden nach dem Wischen noch glänzt, von `LEVELS` bis 0. */
export const shine = (since) => Math.max(0, LEVELS - Math.floor((since / SHINES) * LEVELS));
