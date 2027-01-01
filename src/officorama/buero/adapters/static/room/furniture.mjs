// Möbel. Jede Funktion liefert Dinge mit `box` für die Reihenfolge und `layers` zum Zeichnen, von unten nach oben.
// Eine Lage hat eine Kennung `id` und einen Schlüssel `key`: Bleibt er gleich, sieht sie noch genauso aus und
// `paint.mjs` nimmt das fertige Bild.

import { frame } from "./figure.mjs";
import { IDEAS_JAR } from "./floorplan.mjs";
import { NOTE, result, stack } from "./held.mjs";
import { circle, rounded } from "./pen.mjs";
import { nearness } from "./projection.mjs";
import { belongings, mug, pot } from "./props.mjs";

const WOOD = "#ddd3c4";
const WHITE = "#eef1f0";
const METAL = "#9aa7ac";
const DARK = "#3b474e";
const LAMP = [255, 238, 214];
const SCREEN = [178, 220, 232];

/** Hier liegt der Papierstapel eines Tischs, frei von allem, was sonst darauf steht. */
const PAPERS = [0.95, 0.3, 0.752];
/** So viel wächst er mit jeder Stufe. */
const SHEAF = 0.045;

const boxOf = ([x0, y0, x1, y1], height) => [x0, y0, 0, x1, y1, height];
const middle = ([x0, y0, x1, y1]) => [(x0 + x1) / 2, (y0 + y1) / 2];

/**
 * Stuhl und Tisch. Wer daran sitzt, kommt in `scene.mjs` dazwischen: der Körper auf den Stuhl, die Hände auf den Tisch.
 * `outfit` ist, was die Rolle darauf stehen hat, `null` ein neutraler Tisch.
 * `used` heißt, der Platz ist besetzt: Lampe und Bildschirm sind an. `held` stellt das Pausenschild auf, `notes` ist,
 * wie viele Zettel auf jemanden warten, der nicht da ist. `papers` ist die Höhe des Papierstapels: So voll ist der Kontext.
 */
export function workplace(desk, { colour, outfit = null, used, held, notes = 0, papers = 0 }) {
  const { id, seat, facing, footprint } = desk;
  const [x, y] = seat;
  const straight = frame(seat, facing);
  // Der Bildschirm steht auf der Seite, die vom Betrachter weg liegt, sonst verdeckt er die Person.
  const away = facing[1] ? 1 : -1;
  const to = (f, q, z) => straight(f, q * away, z);
  const table = {
    at: middle(footprint),
    box: boxOf(footprint, 1.25),
    layers: [
      { id: `tisch:${id}`, key: colour, draw: (pen) => tableTop(pen, footprint, to, colour) },
      { id: `auf:${id}`, key: `${colour} ${used} ${outfit}`, reach: used ? 0.55 : 0.3, draw: (pen) => deskTop(pen, outfit, to, colour, used) },
    ],
  };
  if (papers) table.layers.push({ id: `papier:${id}`, key: `${papers}`, draw: (pen) => stack(pen, to, PAPERS, papers * SHEAF) });
  if (held) table.layers.push({ id: `pause:${id}`, key: "", draw: (pen) => pauseSign(pen, to) });
  if (notes) table.layers.push({ id: `zettel:${id}`, key: `${notes}`, draw: (pen) => slips(pen, to, notes) });
  // Das Ding wächst mit der Person darauf, die Lage des Stuhls behält ihre eigene Box.
  const box = [x - 0.32, y - 0.32, 0, x + 0.32, y + 0.32, 1];
  return {
    chair: { at: seat, box: [...box], layers: [{ id: `stuhl:${id}`, key: "", box, draw: (pen) => chair(pen, seat, facing) }] },
    table,
  };
}

/** Pausenschild vorn auf dem Tisch: Diese Sitzung steht auf Hold. */
function pauseSign(pen, to) {
  pen.box([...to(0.98, -0.12, 0.752), ...to(1.1, 0.12, 0.762)], "#d5dcde", { round: 0.02 });
  pen.plate(to, 1.03, 1.05, [-0.13, 0.76, 0.13, 1.0], 0.04, "#0f5c5e", { edge: "#2b7a7b" });
  for (const q of [-0.045, 0.045]) {
    pen.face([to(1.052, q - 0.02, 0.81), to(1.052, q + 0.02, 0.81), to(1.052, q + 0.02, 0.95), to(1.052, q - 0.02, 0.95)], pen.colour("#ffffff", 0.6));
  }
}

/** Zettel auf der Tastatur, wo man sie beim Hinsetzen sofort sieht. Mehr als drei sehen aus wie drei. */
function slips(pen, to, count) {
  for (let slip = 0; slip < Math.min(count, 3); slip += 1) {
    const [f, q, z] = [0.36 + slip * 0.05, -0.2 + slip * 0.12, 0.78 + slip * 0.006];
    const tilt = [0.02, -0.03, 0.015][slip];
    const at = (down, along) => to(f + down * 0.24 + along * tilt, q + along * 0.25 - down * tilt, z);
    pen.face([at(0, 0), at(0, 1), at(1, 1), at(1, 0)], pen.colour(NOTE.paper, 1));
    for (const [line, end] of [[0.27, 0.85], [0.52, 0.85], [0.77, 0.5]]) pen.line([at(line, 0.15), at(line, end)], pen.colour(NOTE.ink, 1), 1.2);
  }
}

export function deskShadows(pen, { seat, footprint }) {
  const [x0, y0, x1, y1] = footprint;
  pen.shadow(rounded(x0, y0, x1, y1, 0.06), 0.24, 0.24);
  pen.shadow(circle(...seat, 0.27), 0.14, 0.2);
}

function chair(pen, [x, y], facing) {
  const to = frame([x, y], facing);
  for (let spoke = 0; spoke < 5; spoke += 1) {
    const angle = spoke * 1.2566 + 0.3;
    const end = [x + Math.cos(angle) * 0.24, y + Math.sin(angle) * 0.24, 0.05];
    pen.limb([[x, y, 0.1], end], 0.016, DARK);
    pen.ball([end[0], end[1], 0.03], 0.028, "#2a3338");
  }
  pen.limb([[x, y, 0.08], [x, y, 0.42]], 0.026, METAL);
  const back = () => {
    pen.limb([to(-0.1, 0, 0.41), to(-0.27, 0, 0.46), to(-0.28, 0, 0.7)], 0.02, DARK);
    pen.plate(to, -0.29, -0.23, [-0.21, 0.58, 0.21, 1.0], 0.1, "#66787f");
  };
  const cushion = () => pen.prism(rounded(x - 0.235, y - 0.235, x + 0.235, y + 0.235, 0.1), 0.41, 0.485, "#5b6c74", { top: "#6f828a" });
  const order = facing[0] + facing[1] > 0 ? [back, cushion] : [cushion, back];
  for (const draw of order) draw();
}

function tableTop(pen, [x0, y0, x1, y1], to, colour) {
  // Beine, Rollcontainer, Blende in der Farbe der Rolle, Platte
  pen.box([...to(0.42, 0.38, 0.04), ...to(1.02, 0.76, 0.66)], WHITE, { round: 0.02 });
  for (const q of [0.8, -0.8]) {
    for (const f of [0.42, 1.08]) pen.limb([to(f, q, 0.02), to(f, q, 0.7)], 0.02, METAL);
  }
  const panel = pen.plate(to, 1.055, 1.085, [-0.79, 0.16, 0.79, 0.69], 0.05, colour);
  const light = pen.colour(colour, 0.5);
  pen.inside(panel, () => {
    for (const q of [-0.395, 0, 0.395]) pen.line([to(1.086, q, 0.16), to(1.086, q, 0.69)], light, 0.7);
  });
  pen.prism(rounded(x0, y0, x1, y1, 0.07), 0.7, 0.75, WOOD, { edge: 0.6 });
  // Schreibunterlage in derselben Farbe, damit der Tisch auch von oben zur Rolle gehört
  const mat = rounded(-0.33, 0.4, 0.33, 0.82, 0.04).map(([q, f]) => to(f - 0.02, q, 0.7515));
  pen.face(mat, pen.colour(colour, 0.55));
  keyboard(pen, to);
}

function deskTop(pen, outfit, to, colour, used) {
  const things = [
    [to(0.8, 0.52), () => monitor(pen, to, used)],
    [to(0.8, -0.25), () => belongings(pen, outfit, to, used)],
    [to(0.5, -0.45), () => mug(pen, to(0.5, -0.45), 0.752, colour)],
    [to(0.62, -0.7), () => lamp(pen, to, colour, used)],
    [to(0.55, 0.74), () => pot(pen, to(0.55, 0.74), 0.752, 0.9)],
  ];
  for (const [, draw] of things.sort((a, b) => nearness([...a[0].slice(0, 2), 0]) - nearness([...b[0].slice(0, 2), 0]))) draw();
}

function keyboard(pen, to) {
  pen.box([...to(0.46, -0.2, 0.752), ...to(0.59, 0.18, 0.768)], "#f3f5f5", { round: 0.02 });
  for (const f of [0.49, 0.525, 0.56]) pen.line([to(f, -0.17, 0.77), to(f, 0.15, 0.77)], pen.colour("#b9c5c9"), 1.5);
  pen.box([...to(0.5, 0.24, 0.752), ...to(0.58, 0.29, 0.775)], "#f3f5f5", { round: 0.03 });
}

function monitor(pen, to, used) {
  pen.box([...to(0.74, 0.42, 0.752), ...to(0.92, 0.64, 0.765)], METAL, { round: 0.03 });
  pen.limb([to(0.85, 0.53, 0.76), to(0.85, 0.53, 0.95)], 0.02, METAL);
  if (used && pen.mood.evening) pen.glow(to(0.66, 0.5, 1.0), 0.5, SCREEN, 0.55);
  pen.plate(to, 0.8, 0.835, [0.23, 0.87, 0.83, 1.24], 0.03, "#d5dcde", { edge: "#b9c4c8" });
  const [x, y] = pen.at(...to(0.836, 0.53, 1.06));
  pen.context.beginPath();
  pen.context.arc(x, y, 2.2 * pen.hair, 0, Math.PI * 2);
  pen.context.fillStyle = pen.colour("#9fb0b5", 0.2);
  pen.context.fill();
}

function lamp(pen, to, colour, on) {
  const [x, y] = to(0.72, -0.7);
  pen.loft(x, y, [[0.752, 0.075], [0.772, 0.07]], DARK, { top: "#55656d" });
  pen.limb([[x, y, 0.77], to(0.8, -0.74, 0.98), to(0.68, -0.6, 1.16)], 0.012, METAL);
  const [hx, hy] = to(0.66, -0.57);
  if (on && pen.mood.evening) pen.glow(to(0.64, -0.45, 0.76), 0.75, LAMP, 0.55, true);
  pen.loft(hx, hy, [[1.07, 0.1], [1.13, 0.07], [1.17, 0.03]], colour, { top: colour });
  if (!on || !pen.mood.evening) return;
  const [bx, by] = pen.at(hx, hy, 1.07);
  const { context } = pen;
  context.beginPath();
  context.ellipse(bx, by, 0.125 * pen.view.scale, 0.05 * pen.view.scale, 0, 0, Math.PI * 2);
  context.fillStyle = "#fff6e6";
  context.fill();
  pen.glow([hx, hy, 1.05], 0.42, LAMP, 0.7);
}

export function pendant([x, y], ceiling, on) {
  return {
    at: [x, y],
    box: [x - 0.2, y - 0.2, 1.8, x + 0.2, y + 0.2, ceiling],
    layers: [{ id: `pendel:${y}`, key: `${on}`, reach: 0.7, draw(pen) {
      const burning = on && pen.mood.evening;
      pen.line([[x, y, 2.05], [x, y, ceiling]], pen.colour("#77878d"), 1.2);
      if (burning) pen.light = 1;
      pen.loft(x, y, [[1.86, 0.2], [1.93, 0.17], [2.02, 0.07], [2.07, 0.03]], "#5f8785");
      if (!burning) return;
      const { context } = pen;
      context.beginPath();
      context.ellipse(...pen.at(x, y, 1.86), 0.25 * pen.view.scale, 0.1 * pen.view.scale, 0, 0, Math.PI * 2);
      context.fillStyle = "#fff6e6";
      context.fill();
      pen.glow([x, y, 1.8], 0.8, LAMP, 0.55);
    } }],
  };
}

const STOOLS = ["#9db9b7", "#b7c3cb", "#a9bda9", "#c3b8c6"];

export function stool({ id, at }, index) {
  const [x, y] = at;
  const box = [x - 0.2, y - 0.2, 0, x + 0.2, y + 0.2, 0.48];
  return {
    at,
    box: [...box],
    layers: [{ id, key: "", box, draw(pen) {
      pen.loft(x, y, [[0.01, 0.15], [0.03, 0.15], [0.06, 0.03], [0.38, 0.03], [0.4, 0.17]], METAL, { top: null });
      pen.loft(x, y, [[0.39, 0.17], [0.42, 0.19], [0.46, 0.19], [0.48, 0.17]], STOOLS[index % STOOLS.length]);
    } }],
  };
}

/** Der Hocker eines Helfers: niedriger als die am Besprechungstisch, denn er selbst ist kleiner. */
export function helperStool({ id, at }) {
  const [x, y] = at;
  const box = [x - 0.18, y - 0.18, 0, x + 0.18, y + 0.18, 0.39];
  return {
    at,
    box: [...box],
    layers: [{ id, key: "", box, draw(pen) {
      pen.loft(x, y, [[0.01, 0.14], [0.03, 0.14], [0.05, 0.03], [0.3, 0.03], [0.32, 0.14]], METAL, { top: null });
      pen.loft(x, y, [[0.31, 0.15], [0.34, 0.17], [0.37, 0.17], [0.385, 0.155]], "#c5ccce");
    } }],
  };
}

/** Das Ergebnis, das ein Helfer hingelegt hat: an der Kante des Tischs, vor der er saß. `aside` ist sein Platz daran entlang. */
export const resultSheet = ({ id, seat, facing }, aside) => ({
  id: `ergebnis:${id}:${aside}`, key: "", draw: (pen) => result(pen, (f, s, z) => frame(seat, facing)(1.1 - f, aside - s, 0.752 + z)),
});

function meeting({ footprint: [x0, y0, x1, y1] }) {
  return (pen) => {
    const x = (x0 + x1) / 2;
    for (const y of [y0 + 0.8, y1 - 0.8]) {
      pen.loft(x, y, [[0, 0.27], [0.03, 0.26], [0.07, 0.06], [0.66, 0.06], [0.7, 0.2]], "#84949a", { top: null });
    }
    pen.prism(rounded(x0, y0, x1, y1, 0.6, 10), 0.69, 0.745, WOOD, { edge: 0.7 });
    pen.prism(rounded(x0 + 0.42, y0 + 0.55, x1 - 0.42, y1 - 0.55, 0.2, 8), 0.746, 0.748, "#8fb0ae", { edge: 0 });
    for (const [dx, dy] of [[-0.42, -0.9], [0.4, -0.55], [-0.4, 0.55], [0.38, 1.0]]) {
      const [cx, cy] = [x + dx, (y0 + y1) / 2 + dy];
      pen.face([[cx - 0.1, cy - 0.14, 0.75], [cx + 0.1, cy - 0.12, 0.75], [cx + 0.09, cy + 0.14, 0.75], [cx - 0.11, cy + 0.12, 0.75]], pen.colour("#fbfbf8", 0.8));
    }
    pot(pen, [x, (y0 + y1) / 2 - 0.3], 0.75, 1.5, "#7fa3a1");
    pen.loft(x + 0.02, (y0 + y1) / 2 + 0.35, [[0.75, 0.055], [0.9, 0.06], [0.96, 0.035], [1.0, 0.042]], "#cfe0e3", { top: "#e6f0f1" });
    for (const [dx, dy] of [[-0.3, -0.35], [0.33, 0.1], [-0.28, 0.95]]) mug(pen, [x + dx, (y0 + y1) / 2 + dy], 0.75, "#f1f3f2");
  };
}

/** So viele Zettel passen ins Glas. */
const SLIPS = 7;
const SLIP_COLOURS = ["#f2cf5b", "#6fc2b4", "#ee9f80", "#fbfbf8"];

/** Je Idee, über die der Nutzer noch nicht entschieden hat, ein gefalteter Zettel. */
function jar(count) {
  const { at: [x, y], radius, bottom, top } = IDEAS_JAR;
  const glass = [[bottom, radius * 0.92], [bottom + 0.03, radius], [top - 0.06, radius], [top - 0.03, radius * 0.82], [top, radius * 0.86]];
  return {
    id: "ideen",
    key: `${count}`,
    box: [x - radius, y - radius, bottom, x + radius, y + radius, top],
    reach: 0.12,
    draw(pen) {
      const { context } = pen;
      const veiled = (share, draw) => {
        context.save();
        context.globalAlpha = share;
        draw();
        context.restore();
      };
      pen.loft(x, y, [[bottom, radius * 0.95], [bottom + 0.012, radius * 0.95]], "#b9d3d6");
      for (let index = 0; index < count; index += 1) {
        const turn = index * 2.4 + 0.5;
        const [cx, cy] = [x + Math.cos(turn) * radius * 0.34, y + Math.sin(turn) * radius * 0.34];
        const z = bottom + 0.045 + index * 0.045;
        const [along, up] = [[Math.cos(turn + 0.9) * 0.088, Math.sin(turn + 0.9) * 0.088], 0.026 * (index % 2 ? 1 : -1)];
        const aside = [-along[1] * 0.62, along[0] * 0.62];
        const corner = (a, b, lift) => [cx + along[0] * a + aside[0] * b, cy + along[1] * a + aside[1] * b, z + lift];
        const hex = SLIP_COLOURS[index % SLIP_COLOURS.length];
        // Einmal gefaltet: eine Hälfte im Licht, eine im Schatten.
        pen.face([corner(-1, -1, up), corner(0, -1, 0.04), corner(0, 1, 0.04), corner(-1, 1, up)], pen.colour(hex, 0.75));
        pen.face([corner(0, -1, 0.04), corner(1, -1, -up), corner(1, 1, -up), corner(0, 1, 0.04)], pen.colour(hex, 0.1));
      }
      veiled(0.34, () => pen.loft(x, y, glass, "#a9cdd4", { top: null }));
      veiled(0.75, () => {
        const ring = circle(x, y, radius * 0.86).map(([a, b]) => [a, b, top]);
        pen.line([...ring, ring[0]], pen.colour("#f4fbfc", 0.9), 1.3);
        pen.line([[x - radius * 0.62, y + radius * 0.62, bottom + 0.05], [x - radius * 0.62, y + radius * 0.62, top - 0.08]], pen.colour("#ffffff", 1), 1.8);
      });
    },
  };
}

function plant(height, spread, seed) {
  return ({ footprint }) => (pen) => {
    const [x, y] = middle(footprint);
    const leaves = Array.from({ length: 26 }, (_, i) => {
      const angle = i * 2.39996 + seed;
      const share = i / 26;
      const reach = spread * (1 - share * 0.65) * (0.75 + 0.25 * Math.sin(i * 1.7));
      const root = [x, y, 0.42 + share * height * 0.45];
      const tip = [x + Math.cos(angle) * reach, y + Math.sin(angle) * reach, 0.6 + height * (0.25 + share * 0.6)];
      return [root, tip, ["#4f8f68", "#61a279", "#3f7d5c"][i % 3]];
    });
    for (const [root, tip] of leaves) pen.limb([root, tip], 0.006, "#4a7a58");
    pen.loft(x, y, [[0, 0.15], [0.05, 0.17], [0.4, 0.22], [0.42, 0.22]], "#dfe4e2", { top: "#56493f" });
    const drawn = leaves.sort((a, b) => nearness(a[1]) - nearness(b[1]));
    for (const [root, tip, hex] of drawn) {
      const base = root.map((value, i) => value + (tip[i] - value) * 0.25);
      pen.leaf(base, tip, 0.34, hex);
    }
  };
}

function render(_, { rendering }) {
  return (pen) => {
    const on = (f, s, z) => [f, s, z];
    pen.box([0.08, 1.06, 0.02, 0.62, 1.4, 0.62], DARK, { round: 0.03 });
    for (const z of [0.2, 0.3, 0.4]) {
      pen.line([[0.625, 1.12, z], [0.625, 1.34, z]], rendering ? "#9fe0dc" : pen.colour("#6d7f86"), 1.4);
    }
    for (const y of [1.56, 2.44]) pen.limb([[0.68, y, 0.02], [0.68, y, 0.7]], 0.02, METAL);
    pen.prism(rounded(0.05, 1.0, 0.75, 2.5, 0.06), 0.7, 0.75, "#566770", { edge: 0.5 });
    pen.limb([[0.2, 1.75, 0.75], [0.2, 1.75, 0.95]], 0.03, METAL);
    pen.box([0.1, 1.55, 0.752, 0.32, 1.95, 0.768], METAL, { round: 0.03 });
    pen.plate(on, 0.17, 0.22, [1.15, 0.9, 2.35, 1.58], 0.03, "#2b363c", { edge: "#4a5960" });
    const lit = rendering ? ["#123c46", "#2f8f92"] : ["#1c262b", "#27343a"];
    pen.face(picture(1.19, 0.94, 2.31, 1.54), pen.gradient([0.22, 1.2, 1.5], [0.22, 2.3, 0.95], ...lit));
    if (rendering) pen.glow([0.35, 1.75, 1.2], 1.1, [120, 225, 220], pen.mood.evening ? 0.75 : 0.4);
    pen.box([0.45, 1.5, 0.752, 0.6, 1.95, 0.768], "#e6ebeb", { round: 0.02 });
    mug(pen, [0.5, 2.25], 0.752, "#8fb6b5");
  };
}

const picture = (y0, z0, y1, z1) => [[0.222, y0, z0], [0.222, y1, z0], [0.222, y1, z1], [0.222, y0, z1]];
const TILES = [8, 5];
const PER_TILE = 0.22;

/** Der Schirm am Renderplatz: Kachel für Kachel erscheint ein Leuchtturm, dann beginnt das nächste Bild. */
function rendered(time) {
  const count = TILES[0] * TILES[1];
  const done = Math.floor(time / PER_TILE) % (count + 8);
  return { key: `${done}`, draw(pen) {
    const [y0, z0, y1, z1] = [1.19, 0.94, 2.31, 1.54];
    pen.light = 1;
    pen.inside(picture(y0, z0, y1, z1), () => {
      pen.loft(0.23, 1.75, [[1.0, 0.17], [1.3, 0.1]], "#f1f5f4", { top: null });
      pen.loft(0.23, 1.75, [[1.3, 0.13], [1.34, 0.13]], "#8fd0cd");
      pen.loft(0.23, 1.75, [[1.34, 0.07], [1.43, 0.07], [1.5, 0.01]], "#dff2f1", { top: null });
      const [wide, high] = [(y1 - y0) / TILES[0], (z1 - z0) / TILES[1]];
      for (let tile = done; tile < count; tile += 1) {
        const [y, z] = [y1 - ((tile % TILES[0]) + 1) * wide, z1 - (Math.floor(tile / TILES[0]) + 1) * high];
        pen.face(picture(y, z, y + wide, z + high), tile === done ? "#bff3ee" : "#17505a", 0.5);
      }
    });
  } };
}

const BOOKS = ["#5f8f93", "#8aa0b5", "#b98fa3", "#93a37a", "#9389b3", "#d6dcd8", "#5a6b75", "#c5b9a7"];

/** Die Pflanzen auf der Fensterbank. Die zweite macht dem Plattenspieler Platz. */
const SILL_PLANTS = [[3.4, 1.7], [5.0, 1.3], [6.95, 1.9], [8.4, 1.4]];

function sill({ footprint: [x0, y0, x1, y1] }, { sounds }) {
  return (pen) => {
    pen.box([x0, y0, 0, x1, y1, 0.68], WHITE, { round: 0.01 });
    const parts = 6;
    const wide = (y1 - y0) / parts;
    for (let part = 0; part < parts; part += 1) {
      const [from, to] = [y0 + part * wide + 0.05, y0 + (part + 1) * wide - 0.05];
      const hole = [[x1, from, 0.08], [x1, to, 0.08], [x1, to, 0.6], [x1, from, 0.6]];
      pen.face(hole, pen.colour("#8d9a9d", -0.7));
      pen.inside(hole, () => {
        let y = from + 0.03;
        for (let book = part * 5; y < to - 0.1 - (part % 3) * 0.16; book += 1) {
          const thick = 0.045 + ((book * 7) % 4) * 0.012;
          const high = 0.36 + ((book * 5) % 4) * 0.03;
          pen.face([[x1 - 0.03, y, 0.08], [x1 - 0.03, y + thick, 0.08], [x1 - 0.03, y + thick, high], [x1 - 0.03, y, high]], pen.colour(BOOKS[book % BOOKS.length], -0.45));
          y += thick + 0.008;
        }
      });
    }
    pen.box([x0, y0 - 0.02, 0.68, x1 + 0.03, y1 + 0.02, 0.72], WOOD, { round: 0.02, edge: 0.6 });
    for (const [y, size] of SILL_PLANTS.filter((_, index) => !sounds || index !== 1)) pot(pen, [0.24, y], 0.72, size, y > 6 ? "#c9d6d8" : "#8fb0ae");
  };
}

/** Der Plattenspieler auf der Fensterbank: Deckel offen, eine Platte liegt auf. */
export function turntable({ from, to, bottom, top }) {
  const [back, front, high] = [0.09, 0.39, bottom + 0.085];
  const [x, y] = [0.245, from + 0.235];
  return {
    at: [front, (from + to) / 2],
    box: [back - 0.03, from, bottom, front, to, top],
    layers: [{ id: "plattenspieler", key: "", reach: 0.12, draw(pen) {
      pen.shadow([[back, from], [front, from], [front, to], [back, to]], 0.05, 0.22, bottom);
      const lid = [[back, from + 0.02, high], [back, to - 0.02, high], [back - 0.03, to - 0.02, top], [back - 0.03, from + 0.02, top]];
      pen.face(lid, `rgb(205 222 226 / ${pen.mood.evening ? 0.22 : 0.6})`);
      pen.line([...lid, lid[0]], pen.colour("#8fa1a6", -0.2), 1.1);
      pen.box([back, from, bottom + 0.012, front, to, high], "#a9805c", { round: 0.02, top: "#c39a74", edge: 0.6 });
      pen.prism(circle(x, y, 0.13), high, high + 0.012, "#20292d", { edge: 0.35 });
      for (const radius of [0.1, 0.075]) pen.line([...circle(x, y, radius), circle(x, y, radius)[0]].map(([a, b]) => [a, b, high + 0.013]), "rgb(255 255 255 / 0.22)", 0.7);
      pen.prism(circle(x, y, 0.042), high + 0.012, high + 0.014, "#5f9f9d");
      const [px, py] = [back + 0.06, to - 0.09];
      pen.prism(circle(px, py, 0.028), high, high + 0.04, METAL);
      pen.limb([[px, py, high + 0.045], [px + 0.13, py - 0.02, high + 0.045], [x + 0.055, y + 0.085, high + 0.022]], 0.008, "#e8eeee");
      pen.prism(circle(front - 0.05, to - 0.07, 0.02), high, high + 0.016, METAL);
    } }],
  };
}

/** Ein Bild aus der Mediathek im Rahmen auf der Fensterbank. @param {{key: string, image: HTMLImageElement}} picture */
export function framed(place, { key, image }) {
  const { off: x, from, to, bottom, top } = place;
  const box = [x - 0.06, from, bottom, x, to, top];
  const upright = (f, s, z) => [f, s, z];
  const inner = { x: x + 0.002, from: from + 0.09, to: to - 0.09, bottom: bottom + 0.08, top: top - 0.08 };
  return {
    at: [x, (from + to) / 2],
    box,
    layers: [{ id: `rahmen:${from}`, key, reach: 0.12, draw(pen) {
      pen.shadow([[x - 0.04, from], [x + 0.03, from], [x + 0.03, to], [x - 0.04, to]], 0.05, 0.2, bottom);
      pen.plate(upright, x - 0.05, x, [from, bottom, to, top], 0.02, "#4b5a60");
      const mat = [[x + 0.001, from + 0.045, bottom + 0.04], [x + 0.001, to - 0.045, bottom + 0.04], [x + 0.001, to - 0.045, top - 0.04], [x + 0.001, from + 0.045, top - 0.04]];
      pen.face(mat, pen.colour("#f1f4f3", 0.4));
      pen.picture(image, inner);
      // Am Abend liegt auch auf dem Bild Schatten.
      if (pen.mood.evening) pen.face(mat, `rgb(16 24 30 / ${0.42 * (1 - pen.light)})`);
    } }],
  };
}

function counter({ footprint: [x0, y0, x1, y1] }) {
  return (pen) => {
    pen.box([x0, y0, 0.06, x1, y1, 0.86], "#e4e9e8", { round: 0.02 });
    for (const y of [y0 + 0.54, y0 + 1.08, y0 + 1.62]) pen.line([[x1, y, 0.1], [x1, y, 0.82]], pen.colour("#a8b5b6", -0.6), 0.9);
    for (const y of [9.52, 9.66, 10.6, 10.74]) pen.line([[x1 + 0.005, y, 0.68], [x1 + 0.005, y, 0.76]], pen.colour("#63747b"), 1.6);
    pen.prism(rounded(x0, y0 - 0.02, x1 + 0.04, y1 + 0.02, 0.04), 0.86, 0.91, "#6a7b82", { edge: 0.5 });
    // Kaffeemaschine
    pen.box([0.12, 9.3, 0.91, 0.52, 9.78, 0.96], "#33404a", { round: 0.05 });
    pen.box([0.12, 9.3, 0.96, 0.3, 9.78, 1.3], "#33404a", { round: 0.05 });
    pen.box([0.12, 9.3, 1.24, 0.52, 9.78, 1.38], "#46555f", { round: 0.06 });
    pen.limb([[0.42, 9.54, 1.24], [0.42, 9.54, 1.18]], 0.025, METAL);
    pen.line([[0.525, 9.4, 1.31], [0.525, 9.5, 1.31]], "#9fe0dc", 2);
    mug(pen, [0.42, 9.54], 0.965, "#f4f6f5");
    // Tassen, Dose, Obst
    for (const [x, y] of [[0.2, 10.05], [0.32, 10.1], [0.22, 10.2], [0.36, 10.24]]) mug(pen, [x, y], 0.91, ["#f4f6f5", "#8fb0ae"][Math.round(x * 50) % 2]);
    pen.loft(0.26, 10.5, [[0.91, 0.07], [1.1, 0.07]], "#cfe0e3", { top: "#6d5a4d" });
    pen.loft(0.32, 10.85, [[0.91, 0.07], [0.99, 0.15]], "#f1f3f2", { top: "#c9d2d2" });
    for (const [x, y, z] of [[0.28, 10.8, 1.0], [0.38, 10.84, 1.0], [0.3, 10.92, 1.0], [0.33, 10.85, 1.06]]) pen.ball([x, y, z], 0.052, "#8fb562");
  };
}

function test({ footprint: [x0, y0, x1, y1], number }, { testing }) {
  const used = Boolean(testing[number - 1]);
  const on = (f, s, z) => [s, f, z];
  return (pen) => {
    for (const x of [x0 + 0.06, x1 - 0.06]) {
      pen.limb([[x, y1 - 0.08, 0.02], [x, y1 - 0.08, 0.88]], 0.022, METAL);
      pen.limb([[x, y0 + 0.1, 0.02], [x, y0 + 0.1, 0.88]], 0.022, METAL);
    }
    pen.box([x0 + 0.12, y0 + 0.08, 0.02, x0 + 0.38, y1 - 0.1, 0.5], "#46555f", { round: 0.03 });
    pen.line([[x0 + 0.17, y1 - 0.095, 0.4], [x0 + 0.33, y1 - 0.095, 0.4]], used ? "#9fe0dc" : pen.colour("#6d7f86"), 1.4);
    pen.prism(rounded(x0, y0, x1, y1, 0.06), 0.88, 0.93, WOOD, { edge: 0.6 });
    const mid = (x0 + x1) / 2;
    pen.box([mid - 0.16, y0 + 0.12, 0.93, mid + 0.16, y0 + 0.34, 0.945], METAL, { round: 0.03 });
    pen.limb([[mid, y0 + 0.2, 0.94], [mid, y0 + 0.2, 1.05]], 0.025, METAL);
    pen.plate(on, y0 + 0.18, y0 + 0.23, [x0 + 0.14, 1.03, x1 - 0.14, 1.64], 0.03, "#2b363c", { edge: "#4a5960" });
    if (!used) {
      pen.face([on(y0 + 0.23, x0 + 0.18, 1.07), on(y0 + 0.23, x1 - 0.18, 1.07), on(y0 + 0.23, x1 - 0.18, 1.6), on(y0 + 0.23, x0 + 0.18, 1.6)], "#202b30");
      pen.face([on(y0 + 0.23, x0 + 0.18, 1.6), on(y0 + 0.23, mid, 1.6), on(y0 + 0.23, x0 + 0.36, 1.07), on(y0 + 0.23, x0 + 0.18, 1.07)], "rgb(255 255 255 / 0.05)");
    }
    if (used) pen.glow([mid, y0 + 0.4, 1.3], 0.9, [170, 215, 240], pen.mood.evening ? 0.6 : 0.25);
    pen.box([mid - 0.24, y1 - 0.24, 0.932, mid + 0.18, y1 - 0.1, 0.948], "#f3f5f5", { round: 0.02 });
    // Wer spielt, hat das Gamepad in der Hand.
    if (!used) pen.limb([[mid + 0.3, y1 - 0.12, 0.95], [mid + 0.36, y1 - 0.17, 0.96], [mid + 0.44, y1 - 0.12, 0.95]], 0.024, "#3a4650");
  };
}

/** Bild auf dem Testrechner, solange jemand spielt: Ein Kran hebt Kisten aufs Schiff. */
function played({ footprint: [x0, y0, x1], number }, time) {
  const frame = Math.floor(time * 30);
  return { key: `${frame}`, draw(pen) {
    const t = frame / 30 + number * 4.1;
    const [from, wide, f] = [x0 + 0.18, x1 - x0 - 0.36, y0 + 0.232];
    const area = (a, low, b, high) => [[from + wide * a, f, low], [from + wide * b, f, low], [from + wide * b, f, high], [from + wide * a, f, high]];
    // Hin mit Kiste, zurück ohne
    const round = (t / 5) % 1;
    const along = round < 0.5 ? round * 2 : 2 - round * 2;
    const trolley = 0.24 + 0.5 * along * along * (3 - 2 * along);
    const drop = 0.05 + 0.12 * Math.max(0, Math.cos(along * Math.PI * 2));
    const boat = 0.01 * Math.sin(t * 1.4);
    pen.inside(area(0, 1.07, 1, 1.6), () => {
      pen.face(area(0, 1.07, 1, 1.6), pen.gradient([from, f, 1.6], [from, f, 1.07], ...(number === 1 ? ["#bfe3ef", "#e9f5f6"] : ["#31486b", "#8d9dc4"])));
      pen.face(area(0, 1.07, 1, 1.24), number === 1 ? "#5fa3b5" : "#2f5570");
      for (let wave = 0; wave < 5; wave += 1) {
        const a = ((wave * 0.27 + t * 0.06) % 1.2) - 0.1;
        pen.face(area(a, 1.1 + (wave % 3) * 0.035, a + 0.1, 1.108 + (wave % 3) * 0.035), "rgb(255 255 255 / 0.45)");
      }
      pen.face(area(0.6, 1.19 + boat, 0.97, 1.26 + boat), "#33414a");
      pen.face(area(0.86, 1.26 + boat, 0.94, 1.37 + boat), "#f3f5f5");
      pen.face(area(0, 1.07, 0.55, 1.18), "#7f9079");
      pen.face(area(0.12, 1.18, 0.16, 1.5), "#3f5f78");
      pen.face(area(0.05, 1.47, 0.82, 1.5), "#3f5f78");
      pen.face(area(trolley - 0.03, 1.45, trolley + 0.03, 1.475), "#f3f5f5");
      pen.face(area(trolley - 0.004, 1.47 - drop - 0.06, trolley + 0.004, 1.46), "#3f5f78");
      if (round < 0.5) pen.face(area(trolley - 0.05, 1.33 - drop, trolley + 0.05, 1.41 - drop), "#c2668f");
    });
  } };
}

function coffeeTable({ footprint }) {
  return (pen) => {
    const [x, y] = middle(footprint);
    pen.loft(x, y, [[0, 0.24], [0.03, 0.23], [0.06, 0.035], [0.98, 0.035], [1.0, 0.1]], "#5f7078", { top: null });
    pen.prism(circle(x, y, 0.38), 1.0, 1.045, WOOD, { edge: 0.7 });
    mug(pen, [x - 0.12, y - 0.1], 1.046, "#8fb0ae");
    mug(pen, [x + 0.14, y + 0.06], 1.046, "#f4f6f5");
    pot(pen, [x + 0.02, y - 0.02], 1.046, 0.8);
  };
}

function planter({ footprint: [x0, y0, x1, y1] }) {
  return (pen) => {
    pen.box([x0, y0, 0, x1, y1, 0.42], "#7d9a97", { round: 0.05, top: "#56493f" });
    const leaves = Array.from({ length: 170 }, (_, i) => {
      const x = x0 + 0.14 + (((i * 61) % 170) / 170) * (x1 - x0 - 0.28);
      const y = (y0 + y1) / 2 + Math.sin(i * 2.1) * 0.09;
      const high = 0.14 + 0.26 * Math.abs(Math.sin(x * 2.3) * Math.cos(i * 0.9));
      const tip = [x + Math.sin(i * 1.3) * 0.22, y + Math.cos(i * 1.9) * 0.18, 0.44 + high];
      return [[x, y, 0.38], tip, ["#4f8f68", "#61a279", "#3f7d5c", "#7db18a"][i % 4]];
    });
    for (const [root, tip, hex] of leaves.sort((a, b) => nearness(a[1]) - nearness(b[1]))) pen.leaf(root, tip, 0.34, hex);
  };
}

function armchair({ footprint: [x0, y0, x1, y1] }) {
  return (pen) => {
    const cloth = "#a99db8";
    for (const [x, y] of [[x0 + 0.1, y1 - 0.08], [x1 - 0.1, y1 - 0.08], [x1 - 0.1, y0 + 0.1]]) pen.limb([[x, y, 0.02], [x, y, 0.14]], 0.02, DARK);
    pen.box([x0, y0, 0.12, x1, y1, 0.3], cloth, { round: 0.12 });
    pen.box([x0, y0, 0.3, x1, y0 + 0.22, 0.84], cloth, { round: 0.11 });
    pen.box([x0 + 0.16, y0 + 0.2, 0.3, x1 - 0.16, y1 - 0.01, 0.44], "#bcb2c8", { round: 0.09 });
    for (const x of [x0, x1 - 0.17]) pen.box([x, y0 + 0.02, 0.3, x + 0.17, y1 - 0.02, 0.57], cloth, { round: 0.085 });
    pen.plate((f, s, z) => [s, f, z], y0 + 0.24, y0 + 0.34, [x0 + 0.26, 0.45, x0 + 0.62, 0.78], 0.09, "#e4e9e6");
  };
}

function sideTable({ footprint }) {
  return (pen) => {
    const [x, y] = middle(footprint);
    pen.loft(x, y, [[0, 0.13], [0.02, 0.13], [0.04, 0.02], [0.5, 0.02]], METAL, { top: null });
    pen.prism(circle(x, y, 0.21), 0.5, 0.535, WOOD, { edge: 0.6 });
    pen.box([x - 0.12, y - 0.1, 0.536, x + 0.04, y + 0.12, 0.565], "#5f8f93", { round: 0.01 });
    mug(pen, [x + 0.1, y - 0.02], 0.536, "#f4f6f5");
  };
}

function floorLamp({ footprint }) {
  return (pen) => {
    const [x, y] = middle(footprint);
    pen.loft(x, y, [[0, 0.14], [0.025, 0.13]], DARK, { top: "#55656d" });
    pen.limb([[x, y, 0.03], [x, y, 1.45]], 0.013, METAL);
    pen.loft(x, y, [[1.4, 0.2], [1.72, 0.14]], "#edefec", { top: "#cfd6d4" });
  };
}

/** Sitzecke statt der Testrechner, wenn das Büro keine hat. */
export function sofa([x0, y0, x1, y1]) {
  return {
    at: [(x0 + x1) / 2, (y0 + y1) / 2],
    box: [x0, y0, 0, x1, y1, 0.85],
    layers: [{ id: "sofa", key: "", draw(pen) {
      const cloth = "#8aa5a8";
      pen.box([x0, y0, 0.08, x1, y1, 0.3], cloth, { round: 0.08 });
      pen.box([x0, y0, 0.3, x1, y0 + 0.24, 0.82], cloth, { round: 0.1 });
      const half = (x1 - x0 - 0.36) / 2;
      for (const part of [0, 1]) {
        const from = x0 + 0.18 + part * half;
        pen.box([from + 0.01, y0 + 0.24, 0.3, from + half - 0.01, y1 - 0.02, 0.45], "#9bb4b6", { round: 0.07 });
      }
      for (const from of [x0, x1 - 0.18]) pen.box([from, y0, 0.3, from + 0.18, y1, 0.58], cloth, { round: 0.08 });
      const to = (f, s, z) => [s, f, z];
      pen.plate(to, y0 + 0.26, y0 + 0.36, [x0 + 0.24, 0.46, x0 + 0.62, 0.8], 0.09, "#d9e2df");
      pen.plate(to, y0 + 0.26, y0 + 0.36, [x1 - 0.66, 0.46, x1 - 0.28, 0.8], 0.09, "#c08fa6");
    } }],
  };
}

const KINDS = {
  meeting, render, sill, counter, test, coffeeTable, planter, armchair, sideTable, floorLamp,
  plant: plant(1.15, 0.52, 0),
  tallPlant: plant(1.5, 0.5, 1),
};

const REACH = { plant: 0.6, tallPlant: 0.6, planter: 0.4, sill: 0.45, render: 1.1, test: 0.8, floorLamp: 0.2 };

/** Ein Möbelstück aus dem Grundriss. `use` sagt, was gerade läuft, `time` in Sekunden bewegt die Bildschirme. */
export function furnish(piece, use, time) {
  const { kind, number, footprint } = piece;
  const used = kind === "render" ? use.rendering : kind === "test" && Boolean(use.testing[number - 1]);
  const id = `${kind}:${footprint}`;
  const layers = [{ id, key: `${kind === "sill" ? use.sounds : used}`, reach: REACH[kind], draw: KINDS[kind](piece, use) }];
  if (kind === "meeting" && use.ideas) layers.push(jar(Math.min(use.ideas, SLIPS)));
  if (used) {
    const box = kind === "render" ? [0.2, 1.15, 0.9, 0.25, 2.35, 1.6] : [footprint[0] + 0.14, footprint[1] + 0.2, 1.03, footprint[2] - 0.14, footprint[1] + 0.25, 1.64];
    layers.push({ id: `${id}:schirm`, box, reach: 0.02, ...(kind === "render" ? rendered(time) : played(piece, time)) });
  }
  return { at: middle(footprint), box: boxOf(footprint, piece.height), layers };
}
