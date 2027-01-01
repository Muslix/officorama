// Was an der Tafel mit den Arbeitsregeln hängt: je Regel ein Strich, je Vorschlag der Leitung ein Zettel. Reine Rechnung,
// Strecke und Höhe auf der rechten Wand. Wie es aussieht, steht in `boards.mjs`.

import { RULES } from "./floorplan.mjs";

const AREA = { from: RULES.from + 0.15, to: RULES.to - 0.15, bottom: RULES.bottom + 0.12, top: RULES.top - 0.46 };
/** Zeilen untereinander. Reicht eine Spalte nicht, werden es mehr und die Striche kürzer, aber nie enger. */
const ROWS = 10;
const COLUMNS = 3;
/** So viele Striche passen hinein. */
export const MOST_RULES = ROWS * COLUMNS;
const BETWEEN = 0.08;
/** Kürzer als so ist ein Strich nur noch ein Punkt. */
const SHORTEST = 0.12;

const SLIP = { wide: 0.34, high: 0.38, apart: 0.2 };
const MOST_SLIPS = 3;
/** So viel Luft bleibt zwischen einem Strich und einem Zettel. */
const ASIDE = 0.06;

/** Die Zettel unten rechts als `[s0, z0, s1, z1]`, der vorderste zuletzt, höchstens drei. */
export function slips(waiting) {
  const count = Math.min(waiting, MOST_SLIPS);
  return Array.from({ length: count }, (_, index) => {
    const to = AREA.to - (count - 1 - index) * SLIP.apart;
    return [to - SLIP.wide, AREA.bottom, to, AREA.bottom + SLIP.high];
  });
}

/**
 * Die Striche von oben nach unten als `[s0, s1, z]`, nicht alle gleich lang, wie Zeilen eines Textes. Kein Strich
 * verschwindet hinter einem Zettel: Er endet davor, und wo dafür kein Platz ist, steht keiner.
 */
export function strokes(valid, waiting) {
  const count = Math.min(valid, MOST_RULES);
  const wide = (AREA.to - AREA.from) / Math.max(1, Math.ceil(count / ROWS));
  const [first] = slips(waiting);
  const lines = Array.from({ length: count }, (_, index) => {
    const from = AREA.from + Math.floor(index / ROWS) * wide;
    const to = from + (wide - BETWEEN) * (0.7 + 0.1 * ((index * 7) % 4));
    const z = AREA.top - ((index % ROWS) + 0.5) * ((AREA.top - AREA.bottom) / ROWS);
    return [from, first && z < first[3] + ASIDE ? Math.min(to, first[0] - ASIDE) : to, z];
  });
  return lines.filter(([from, to]) => to - from >= SHORTEST);
}
