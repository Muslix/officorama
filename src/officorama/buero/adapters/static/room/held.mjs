// Was jemand in den Händen hält oder vor sich hat. Daran erkennt man die Tätigkeit auch von Weitem.
// `to(f, s, z)` rechnet aus dem Raum der Person um, wie in `figure.mjs`.

import { mop, pail, sack } from "./gear.mjs";
import { mug } from "./props.mjs";

const PAPER = "#fbfbf8";
/** Ein Zettel mit einer Nachricht hat die Farbe der Sprechblasen: So geht er zwischen den Papieren nicht unter. */
export const NOTE = { paper: "#17787a", ink: "#f2fbfa" };

/** Ein Blatt aus vier Ecken mit ein paar Zeilen darauf. */
function sheet(pen, corners, lines = 0, { paper, ink } = { paper: PAPER, ink: "#8fa3a8" }) {
  pen.face(corners, pen.colour(paper, 0.8));
  const [a, b, c, d] = corners;
  const on = (along, down) => a.map((_, i) => {
    const [top, bottom] = [a[i] + (b[i] - a[i]) * along, d[i] + (c[i] - d[i]) * along];
    return top + (bottom - top) * down;
  });
  for (let line = 1; line <= lines; line += 1) pen.line([on(0.14, line / (lines + 1)), on(line % 3 ? 0.86 : 0.5, line / (lines + 1))], pen.colour(ink), 0.9);
}

const HELD = {
  /** Aufgeschlagene Mappe; `page` ist der Winkel des Blatts, das gerade umgeblättert wird. */
  book: {
    table: true,
    draw(pen, to, { prop: { at: [f, s, z], page }, hip }) {
      const [near, far, low] = [f - 0.13, f + 0.15, z + hip - 0.5];
      const leaf = (angle, wide = 0.23) => {
        const [aside, high] = [Math.cos(angle) * wide, Math.sin(angle) * wide];
        return [to(near, s, low), to(near, s + aside, low + high), to(far, s + aside, low + high), to(far, s, low)];
      };
      for (const side of [0.06, Math.PI - 0.06]) {
        pen.face(leaf(side, 0.25).map(([x, y, high]) => [x, y, high - 0.016]), pen.colour("#c08fa6", -0.1));
        sheet(pen, leaf(side), 5);
      }
      if (page !== null) sheet(pen, leaf(page), 3);
    },
  },

  /** Papierstapel beim Zusammenfassen: links hoch, rechts das, was bleibt. */
  stacks: {
    table: true,
    draw(pen, to, { prop, hip }) {
      stack(pen, to, [prop.at[0], -0.3, prop.at[1] + hip - 0.5], prop.left);
      stack(pen, to, [prop.at[0], 0.3, prop.at[1] + hip - 0.5], prop.right);
      if (!prop.sheet) return;
      const [f, s, z] = prop.sheet;
      const high = z + hip - 0.5 + 0.02;
      sheet(pen, [to(f - 0.06, s - 0.11, high), to(f - 0.06, s + 0.11, high), to(f + 0.2, s + 0.11, high + 0.06), to(f + 0.2, s - 0.11, high + 0.06)], 3);
    },
  },

  /** Ein Zettel in der Hand, der gleich auf einem Tisch liegt. */
  note: {
    over: true,
    draw(pen, to, { prop: { at: [f, s, z] }, hip }) {
      const high = z + hip - 0.5 + 0.02;
      sheet(pen, [to(f, s - 0.09, high), to(f, s + 0.09, high), to(f + 0.17, s + 0.09, high + 0.03), to(f + 0.17, s - 0.09, high + 0.03)], 3, NOTE);
    },
  },

  /** Das Ergebnis eines Helfers: zwei weiße Blätter, damit man es vom Zettel mit seinem Auftrag unterscheidet. */
  result: {
    over: true,
    table: true,
    draw(pen, to, { prop: { at: [f, s, z] }, hip }) {
      result(pen, (df, ds, dz = 0) => to(f + df, s + ds, z + hip - 0.5 + 0.02 + dz));
    },
  },

  /** Ein Zettel fürs schwarze Brett, zwischen beiden Händen. */
  sheet: {
    draw(pen, to, { prop: { at: [f, s, z] }, hip }) {
      const high = z + hip - 0.5;
      sheet(pen, [to(f, s - 0.17, high + 0.15), to(f, s + 0.17, high + 0.15), to(f, s + 0.17, high - 0.11), to(f, s - 0.17, high - 0.11)], 3);
    },
  },

  folder: {
    table: true,
    draw(pen, to, { prop: { at: [f, s, z] } }) {
      pen.box([...to(f - 0.08, s - 0.15, z), ...to(f + 0.12, s + 0.15, z + 0.035)], "#8fb0ae", { round: 0.02 });
    },
  },

  /** Auf den Knien. Von vorn sieht man seinen Deckel, und der verdeckt die Hände. */
  laptop: {
    lap: true,
    /** `shut` 0 bis 1: wie weit der Deckel zu ist. */
    draw(pen, to, { prop: { shut = 0 } }) {
      pen.prism([to(0.2, -0.17), to(0.2, 0.17), to(0.42, 0.17), to(0.42, -0.17)].map(([x, y]) => [x, y]), 0.6, 0.615, "#c3cdd0");
      const [f, z] = [0.42 + 0.08 * (1 - shut) - 0.22 * shut, 0.615 + 0.205 * (1 - shut) + 0.012 * shut];
      const lid = [to(0.42, -0.17, 0.615), to(0.42, 0.17, 0.615), to(f, 0.17, z), to(f, -0.17, z)];
      pen.face(lid, pen.colour("#aeb9bd", shut ? 0.5 : -0.2), 1);
    },
  },

  gamepad: {
    over: true,
    draw(pen, to, { hands }) {
      const [a, b] = hands.map(([f, s, z]) => [f + 0.05, s, z + 0.012]);
      const middle = a.map((value, i) => (value + b[i]) / 2);
      pen.limb([to(a[0] - 0.02, a[1] - 0.03, a[2]), to(middle[0] + 0.03, middle[1], middle[2] + 0.01), to(b[0] - 0.02, b[1] + 0.03, b[2])], 0.034, "#3a4650");
      pen.ball(to(middle[0] + 0.02, middle[1], middle[2] + 0.045), 0.012, "#9fe0dc");
    },
  },

  /** Mit beiden Händen am Stiel; der Eimer steht daneben und gehört zum Raum. */
  mop: {
    pieces: ({ prop: { head, top } }) => [{ at: head, draw: (pen, to) => mop(pen, to(...head), to(...top)) }],
  },

  /** Unterwegs: der Mopp über der Schulter, der Eimer in der anderen Hand. */
  gear: {
    pieces: ({ prop: { head, top, pail: [f, s, z] } }) => [
      { at: head, draw: (pen, to) => mop(pen, to(...head), to(...top)) },
      { at: [f, s, z], draw: (pen, to, look) => {
        for (const side of [-0.1, 0.1]) pen.line([to(f + side, s, z + 0.2), to(f, s, z + 0.33)], pen.colour("#7b8a90"), 1.2);
        pail(pen, to(f, s), z, look.desk);
      } },
    ],
  },

  sack: { pieces: ({ prop: { at } }) => [{ at, draw: (pen, to) => sack(pen, to(...at)) }] },

  mug: {
    over: true,
    draw(pen, to, { hands: [, [f, s, z]] }) {
      const [x, y] = to(f + 0.06, s, 0);
      mug(pen, [x, y], z - 0.02, "#f4f6f5");
    },
  },
};

/** Zwei Blätter, leicht gegeneinander verdreht; `at(f, s, z)` ist ein Punkt darauf. */
export function result(pen, at) {
  sheet(pen, [at(0.02, -0.11, 0), at(-0.01, 0.07, 0), at(0.2, 0.1, 0), at(0.23, -0.08, 0)]);
  sheet(pen, [at(0, -0.08, 0.006), at(0, 0.1, 0.006), at(0.22, 0.1, 0.006), at(0.22, -0.08, 0.006)], 4);
}

/** Ein leicht unordentlicher Stapel Papier. */
export function stack(pen, to, [f, s, z], height) {
  const layers = Math.max(1, Math.round(height / 0.03));
  for (let layer = 0; layer < layers; layer += 1) {
    const [df, ds] = [Math.sin(layer * 2.4) * 0.008, Math.cos(layer * 3.1) * 0.01];
    pen.box([...to(f - 0.09 + df, s - 0.075 + ds, z + (layer * height) / layers), ...to(f + 0.12 + df, s + 0.075 + ds, z + ((layer + 1) * height) / layers)], layer % 3 ? "#f4f4ef" : "#dfe7e6", { round: 0.008, edge: 0.3 });
  }
}

/** Wie ein Ding gezeichnet wird: `table` liegt auf dem Tisch, `over` kommt nach den Händen; `pieces` sind Teile, die jeweils vor oder hinter dem Körper liegen. */
export const holding = ({ kind }) => HELD[kind];
