// Die Hülle des Raums: Boden, Wände, Fenster, Tür, Tafeln und das Licht, das hereinfällt.

import { emptyBoards, hung } from "./boards.mjs";
import { mix, wall } from "./colours.mjs";
import { DOOR, MEETING_TABLE, ROOM, ROUND_RUGS, SCREEN, SIGN, WINDOWS } from "./floorplan.mjs";
import { circle, rounded } from "./pen.mjs";

const { width: W, depth: D, height: H } = ROOM;
const THICK = 0.14;
const FLOOR = "#e6dfd4";
const FRAME = "#f3f5f4";

/** Punkte auf der rechten Wand (y = 0) und auf der linken (x = 0): `f` ragt in den Raum. */
const right = (f, s, z) => [s, f, z];
const left = (f, s, z) => [f, s, z];
const area = ({ from, to, bottom, top }) => [from, bottom, to, top];

export function drawShell(pen, office) {
  pen.light = 0;
  floor(pen);
  walls(pen, wall(office.wandfarbe));
  WINDOWS.forEach((window) => drawWindow(pen, window));
  door(pen);
  sign(pen);
  if (office.team || office.board) emptyBoards(pen);
  else pictures(pen);
  if (office.git) screen(pen);
  rugs(pen);
  if (!pen.mood.evening) sunshine(pen);
}

function floor(pen) {
  const edge = 0.16;
  pen.shadow([[0, 0], [W, 0], [W, D], [0, D]], 0.3, 0.1, -edge);
  pen.face([[W, 0, 0], [W, D, 0], [W, D, -edge], [W, 0, -edge]], pen.colour(FLOOR, -1.6));
  pen.face([[0, D, 0], [W, D, 0], [W, D, -edge], [0, D, -edge]], pen.colour(FLOOR, -0.8));
  pen.face([[0, 0, 0], [W, 0, 0], [W, D, 0], [0, D, 0]], pen.colour(FLOOR, 0.35));
  const wide = 0.38;
  for (let row = 0; row * wide < D; row += 1) {
    const [y0, y1] = [row * wide, Math.min(D, (row + 1) * wide)];
    for (let x = -((row * 1.37) % 2.4), plank = row * 3; x < W; x += 2.4, plank += 1) {
      const [x0, x1] = [Math.max(0, x), Math.min(W, x + 2.4)];
      if (x1 <= x0) continue;
      const shade = 0.25 + 0.3 * Math.abs(Math.sin(plank * 12.9898) % 1);
      pen.face([[x0, y0, 0], [x1, y0, 0], [x1, y1, 0], [x0, y1, 0]], pen.colour(FLOOR, shade));
      pen.line([[x1, y0, 0], [x1, y1, 0]], pen.colour(FLOOR, -0.25), 0.5);
    }
    if (row) pen.line([[0, y0, 0], [W, y0, 0]], pen.colour(FLOOR, -0.2), 0.5);
  }
}

function walls(pen, colour) {
  const lower = mix(colour, "#6f8488", 0.16);
  const cap = mix(colour, "#ffffff", 0.45);
  const [shadeLeft, shadeRight] = [-0.42, 0.15];
  const side = 0.92;
  pen.face([[0, 0, H], [0, D, H], [0, D, side], [0, 0, side]], pen.gradient([0, 0, 0], [0, D, 0], pen.colour(colour, shadeLeft - 0.18), pen.colour(colour, shadeLeft + 0.1)));
  pen.face([[0, 0, H], [W, 0, H], [W, 0, side], [0, 0, side]], pen.gradient([0, 0, 0], [W, 0, 0], pen.colour(colour, shadeRight - 0.2), pen.colour(colour, shadeRight + 0.2)));
  pen.face([[0, 0, side], [0, D, side], [0, D, 0], [0, 0, 0]], pen.colour(lower, shadeLeft - 0.1));
  pen.face([[0, 0, side], [W, 0, side], [W, 0, 0], [0, 0, 0]], pen.colour(lower, shadeRight - 0.05));
  pen.line([[0, D, side], [0, 0, side]], pen.colour(cap, -0.3), 1.6);
  pen.line([[0, 0, side], [W, 0, side]], pen.colour(cap, 0.3), 1.6);
  // Sockelleisten, Oberkanten und die vorderen Enden der Wände
  pen.plate(left, 0, 0.03, [0, 0, D, 0.1], 0, FRAME);
  pen.plate(right, 0, 0.03, [0, 0, W, 0.1], 0, FRAME);
  const top = pen.colour(cap, 0.9);
  pen.face([[0, 0, H], [0, D, H], [-THICK, D, H], [-THICK, -THICK, H]], top, 0.5);
  pen.face([[0, 0, H], [W, 0, H], [W, -THICK, H], [-THICK, -THICK, H]], top, 0.5);
  pen.face([[0, D, H], [-THICK, D, H], [-THICK, D, -0.16], [0, D, -0.16]], pen.colour(cap, 0), 0.5);
  pen.face([[W, 0, H], [W, -THICK, H], [W, -THICK, -0.16], [W, 0, -0.16]], pen.colour(cap, -0.9), 0.5);
  // Wo Wände und Boden sich treffen, wird es etwas dunkler.
  const reach = 0.8;
  darken(pen, [0, D, 0], [reach, 0, 0]);
  darken(pen, [W, 0, 0], [0, reach, 0]);
  darken(pen, [0, 0, H], [reach, 0, 0]);
}

/** Dunkler Saum von der hinteren Ecke entlang `edge`, der zur Seite `reach` hin ausläuft. */
function darken(pen, edge, reach) {
  const start = pen.at(0, 0, 0);
  const [along, aside] = [edge, reach].map((point) => pen.at(...point).map((value, i) => value - start[i]));
  // Auf dem Bild steht der Verlauf senkrecht auf der Kante, sonst liefe er schräg über sie hinweg.
  const share = (along[0] * aside[0] + along[1] * aside[1]) / (along[0] ** 2 + along[1] ** 2);
  const foot = aside.map((value, i) => start[i] + value - along[i] * share);
  const fill = pen.context.createLinearGradient(...start, ...foot);
  for (const [stop, strength] of [[0, 0.17], [0.4, 0.07], [1, 0]]) {
    fill.addColorStop(stop, `rgb(${pen.mood.shadow.join(" ")} / ${strength * pen.mood.depth})`);
  }
  const far = edge.map((value, i) => value + reach[i]);
  pen.face([[0, 0, 0], edge, far, reach], fill);
}

function drawWindow(pen, { from, to, bottom, top }) {
  const { evening } = pen.mood;
  const deep = 0.12;
  // Laibung: Das Glas sitzt hinten in der Wand, rechts und unten sieht man ihre Dicke.
  pen.plate(left, 0, 0.02, [from - 0.07, bottom - 0.07, to + 0.07, top + 0.07], 0.02, FRAME);
  const hole = [[0.02, from, bottom], [0.02, to, bottom], [0.02, to, top], [0.02, from, top]];
  pen.inside(hole, () => {
    pen.face(hole, pen.colour(FRAME, -0.5));
    const glass = (s, z) => [-deep, s, z];
    const wide = to - from;
    const sky = evening ? ["#17263a", "#2c405a", "#50647a"] : ["#bcdcec", "#dcecf3", "#f5f8f8"];
    pen.face([glass(from - 0.4, bottom - 0.4), glass(to, bottom - 0.4), glass(to, top), glass(from - 0.4, top)], pen.gradient(glass(from, top), glass(from, bottom), ...sky));
    outside(pen, glass, from, wide, bottom, evening);
    pen.face([glass(from, top), glass(from + wide * 0.35, top), glass(from + wide * 0.1, bottom), glass(from, bottom)], `rgb(255 255 255 / ${evening ? 0.04 : 0.22})`);
    pen.face([[0.02, from, bottom], [0.02, to, bottom], [-deep, to, bottom], [-deep, from, bottom]], pen.colour(FRAME, 0.9));
    pen.face([[0.02, from, bottom], [-deep, from, bottom], [-deep, from, top], [0.02, from, top]], pen.colour(FRAME, evening ? 0.3 : 0.6));
    const middle = from + wide / 2;
    for (const s of [middle]) pen.line([glass(s, bottom), glass(s, top)], pen.colour(FRAME, 0.1), 4);
    pen.line([glass(from, top - 0.4), glass(to, top - 0.4)], pen.colour(FRAME, 0.1), 2.6);
  });
  pen.box([0, from - 0.1, bottom - 0.08, 0.14, to + 0.1, bottom - 0.03], FRAME, { round: 0.01 });
}

/** Draußen: zwei Hügelketten, davor ein paar Häuser und am Abend ihre Fenster. */
function outside(pen, glass, from, wide, bottom, evening) {
  const [far, near, house, roof] = evening
    ? ["#2a3f55", "#1b2c3d", "#22303e", "#17222d"]
    : ["#cfe0dd", "#a9c8b6", "#eef0ec", "#8ba6ae"];
  const hills = (hex, high, swing, shift) => pen.face([
    ...Array.from({ length: 17 }, (_, i) => {
      const s = from - 0.2 + (i / 16) * (wide + 0.4);
      return glass(s, bottom + high + swing * Math.sin(s * 2.1 + shift));
    }),
    glass(from + wide + 0.2, bottom - 0.4), glass(from - 0.2, bottom - 0.4),
  ], hex);
  hills(far, 0.52, 0.12, 0.4);
  hills(near, 0.24, 0.09, 2.2);
  for (let index = 0; index < 5; index += 1) {
    const s = from + 0.12 + index * 0.33 + 0.08 * Math.sin(index * 4 + from);
    const foot = bottom + 0.06 + 0.06 * Math.sin(index * 3 + from);
    const [broad, high] = [0.17, 0.11 + 0.03 * (index % 2)];
    pen.face([glass(s, foot), glass(s + broad, foot), glass(s + broad, foot + high), glass(s, foot + high)], house);
    pen.face([glass(s - 0.02, foot + high), glass(s + broad + 0.02, foot + high), glass(s + broad / 2, foot + high + 0.09)], roof);
    if (evening) pen.face([glass(s + 0.05, foot + 0.04), glass(s + 0.1, foot + 0.04), glass(s + 0.1, foot + 0.09), glass(s + 0.05, foot + 0.09)], "#e3edf2");
  }
}

function door(pen) {
  const { from, to, top } = DOOR;
  pen.plate(right, 0, 0.05, [from - 0.08, 0, to + 0.08, top + 0.08], 0.01, FRAME);
  pen.plate(right, 0.02, 0.055, [from, 0.01, to, top], 0.01, "#7fa09f");
  const glass = pen.plate(right, 0.05, 0.058, [from + 0.3, 0.95, to - 0.3, top - 0.25], 0.04, "#cfe2e8", {
    fill: pen.mood.evening ? "#2a3d4b" : "#dcebf0",
  });
  pen.inside(glass, () => {
    pen.face([right(0.06, from + 0.3, 1.9), right(0.06, from + 0.55, 1.9), right(0.06, from + 0.4, 0.9), right(0.06, from + 0.3, 0.9)], `rgb(255 255 255 / ${pen.mood.evening ? 0.06 : 0.3})`);
  });
  pen.limb([[from + 0.12, 0.1, 1.0], [from + 0.24, 0.1, 1.0]], 0.02, "#e4eaea");
  pen.prism(rounded(from - 0.05, 0.12, to + 0.05, 0.78, 0.05), 0.002, 0.015, "#6d8288", { edge: 0 });
  pen.face(rounded(from + 0.03, 0.2, to - 0.03, 0.7, 0.03).map(([x, y]) => [x, y, 0.016]), pen.colour("#7f949a", 0.2));
}

/** Die Tür, während jemand kommt oder geht: `open` von 0 bis 1. Das Blatt schwingt nach draußen in den Flur. */
export function doorway(open) {
  const { from, to, top } = DOOR;
  const turned = Math.round(open * 24) / 24;
  return {
    at: [(from + to) / 2, -0.5],
    box: [from - 0.05, -2, 0, to + 0.05, -1, top + 0.08],
    layers: [{ id: "tuer", key: `${turned}`, box: [from, 0, 0, to, 0.06, top], reach: 0.05, draw(pen) {
      const hole = [[from, 0.056, 0.01], [to, 0.056, 0.01], [to, 0.056, top], [from, 0.056, top]];
      pen.inside(hole, () => {
        const hall = pen.mood.evening ? ["#3a4a52", "#55656b"] : ["#dfe7e6", "#f4f6f4"];
        pen.face(hole, pen.gradient([from, 0.05, 0], [from, 0.05, top], ...hall));
        pen.face([[from - 1, 0, 0.005], [to, 0, 0.005], [to, -0.7, 0.005], [from - 1, -0.7, 0.005]], pen.colour(FLOOR, -0.2));
        const angle = turned * 1.35;
        const at = (share, z) => [to - (to - from) * share * Math.cos(angle), -(to - from) * share * Math.sin(angle), z];
        pen.face([at(0, 0.01), at(1, 0.01), at(1, top), at(0, top)], pen.colour("#7fa09f", -0.5));
        pen.face([at(0.28, 0.95), at(0.72, 0.95), at(0.72, top - 0.25), at(0.28, top - 0.25)], pen.mood.evening ? "#2a3d4b" : "#dcebf0");
      });
    } }],
  };
}

function sign(pen) {
  const { evening } = pen.mood;
  const mid = (SIGN.from + SIGN.to) / 2;
  if (evening) {
    const wallAround = [right(0, 0, 0), right(0, W, 0), right(0, W, H), right(0, 0, H)];
    pen.inside(wallAround, () => pen.glow([mid, 0.05, (SIGN.bottom + SIGN.top) / 2], 2.6, [150, 214, 212], 0.3));
  }
  const cast = [SIGN.from + 0.06, SIGN.bottom - 0.08, SIGN.to + 0.08, SIGN.top - 0.06];
  pen.face(rounded(...cast, 0.1).map(([s, z]) => right(0, s, z)), `rgb(${pen.mood.shadow.join(" ")} / 0.16)`);
  const { light } = pen;
  pen.light = evening ? 0.75 : 1;
  pen.plate(right, 0.04, 0.1, area(SIGN), 0.1, "#0f5c5e", { edge: "#2b7a7b" });
  pen.light = light;
}

/** Der Bildschirm für Git leuchtet bei Tag und Nacht. Links bleibt Platz für die Zahl, rechts wachsen Branches. */
function screen(pen) {
  const { from, to, bottom, top } = SCREEN;
  const { light } = pen;
  if (pen.mood.evening) {
    const wallAround = [left(0, 0, 0), left(0, D, 0), left(0, D, H), left(0, 0, H)];
    pen.inside(wallAround, () => pen.glow([0.05, (from + to) / 2, (bottom + top) / 2], 1.6, [150, 214, 212], 0.22));
  }
  pen.face(rounded(from + 0.03, bottom - 0.07, to + 0.06, top - 0.03, 0.05).map(([s, z]) => left(0, s, z)), `rgb(${pen.mood.shadow.join(" ")} / 0.16)`);
  pen.light = 1;
  pen.plate(left, 0, 0.07, area(SCREEN), 0.04, "#2c3a3f");
  pen.plate(left, 0.065, 0.072, [from + 0.05, bottom + 0.05, to - 0.05, top - 0.05], 0.02, "#12262b");
  // An der linken Wand läuft `s` auf dem Bild nach links: Das rechte Ende ist `from`.
  const at = (share, high) => left(0.074, from + 0.12 + (1 - share) * 0.36, bottom + 0.12 + high * (top - bottom - 0.24));
  const branch = (points, hex) => pen.line(points.map((point) => at(...point)), hex, 1.4);
  branch([[0.15, 0], [0.15, 1]], "#5fb3b0");
  branch([[0.15, 0.15], [0.5, 0.35], [0.5, 0.95]], "#f2b04b");
  branch([[0.15, 0.4], [0.85, 0.62], [0.85, 0.85]], "#a9c6cc");
  for (const [share, high, hex] of [[0.15, 0.15, "#5fb3b0"], [0.15, 0.4, "#5fb3b0"], [0.15, 0.95, "#5fb3b0"], [0.5, 0.62, "#f2b04b"], [0.5, 0.95, "#f2b04b"], [0.85, 0.85, "#a9c6cc"]]) {
    pen.ball(at(share, high), 0.028, hex);
  }
  pen.light = light;
}

/** Ohne Team und Board gibt es keine Aufgabenwand, dafür drei Bilder. */
function pictures(pen) {
  const scenes = [
    { from: 6.1, to: 7.7, bottom: 1.05, top: 2.1, colours: ["#dfeaf0", "#a9c6cc", "#7fa6a8"] },
    { from: 8.5, to: 9.5, bottom: 1.15, top: 2.0, colours: ["#efe9e6", "#c9b3bd", "#8f8aa3"] },
    { from: 10.3, to: 11.9, bottom: 1.05, top: 2.1, colours: ["#e8eee6", "#b4c8ad", "#7f9f8c"] },
  ];
  for (const { colours, ...place } of scenes) {
    const face = hung(pen, place, "#f1f3f2", colours[0]);
    const { from, to, bottom, top } = place;
    const wide = to - from;
    pen.inside(face, () => {
      const hill = (share, high, hex) => pen.face(
        Array.from({ length: 13 }, (_, i) => right(0.053, from + (wide * i) / 12, bottom + (top - bottom) * (high + 0.12 * Math.sin(i * share + from)))).concat([right(0.053, to, bottom), right(0.053, from, bottom)]),
        pen.colour(hex),
      );
      const [sx, sz] = [from + wide * 0.68, bottom + (top - bottom) * 0.72];
      pen.face(circle(sx, sz, 0.09).map(([s, z]) => right(0.053, s, z)), pen.colour("#ffffff", 0.5));
      hill(0.7, 0.45, colours[1]);
      hill(0.5, 0.26, colours[2]);
    });
  }
}

function rugs(pen) {
  const lay = (outline, hex, inner) => {
    pen.shadow(outline, 0.05, 0.16);
    pen.prism(outline, 0.002, 0.016, hex, { edge: 0.2 });
    pen.face(inner.map(([x, y]) => [x, y, 0.017]), pen.colour(hex, 0.6));
  };
  const [x0, y0, x1, y1] = MEETING_TABLE.footprint;
  lay(rounded(x0 - 0.75, y0 - 0.75, x1 + 0.75, y1 + 0.75, 1.1, 10), "#b9cbcb", rounded(x0 - 0.62, y0 - 0.62, x1 + 0.62, y1 + 0.62, 1.0, 10));
  for (const { at, radius, colour } of ROUND_RUGS) {
    lay(circle(...at, radius, 40), colour, circle(...at, radius - 0.12, 40));
  }
}

/** Tageslicht fällt schräg durch die Fenster und liegt als helles Feld auf dem Boden. */
function sunshine(pen) {
  for (const { from, to, bottom, top } of WINDOWS) {
    const middle = (from + to) / 2;
    for (const [a, b] of [[from + 0.05, middle - 0.04], [middle + 0.04, to - 0.05]]) {
      const hit = (s, z) => [z * 1.75, s + z * 0.5, 0.019];
      for (const [grow, strength] of [[0.06, 0.12], [0, 0.26]]) {
        pen.face([hit(a - grow, bottom - grow), hit(b + grow, bottom - grow), hit(b + grow, top + grow), hit(a - grow, top + grow)], `rgb(255 252 242 / ${strength})`);
      }
    }
  }
}
