// Auf wen oder was zeigt die Maus? Reine Rechnung mit denselben Maßen, aus denen das Bild entsteht.

import { BOARD, DESKS, FRAMES, IDEAS_JAR, RULES, SCREEN, SHELF, SLIP_BOX, TASK_WALL, TURNTABLE } from "./floorplan.mjs";
import { across, floorAt, nearness, project, shrunk } from "./projection.mjs";

const HALF = 0.3;
/** Vom Hüftgelenk bis über die Haare. */
const HEAD = 1.0;

/**
 * @param {object} view aus `viewOf`
 * @param {{member: {id: string}, pose: {at: number[], hip: number}}[]} people aus `compose`
 * @param {[number, number]} point Bildpunkt
 * @returns {string | null} Kennung; verdeckt einer den anderen, der vordere
 */
export function personAt(view, people, [x, y]) {
  const hit = people
    .filter(({ pose }) => {
      const half = across(view, HALF * (pose.size ?? 1));
      const [middle, top] = project(view, ...shrunk(pose, [...pose.at, pose.hip + HEAD]));
      const [, feet] = project(view, ...pose.at);
      return Math.abs(x - middle) <= half && y >= top && y <= feet;
    })
    .sort((a, b) => nearness([...b.pose.at, 0]) - nearness([...a.pose.at, 0]));
  return hit[0]?.member.id ?? null;
}

const BOARDS = { tasks: TASK_WALL, board: BOARD, rules: RULES, git: SCREEN };

/** Wo an ihrer Wand eine Spalte des Bildes liegt: Rechts läuft die Strecke auf dem Bild nach rechts, links nach links. */
const along = (view, { left }, x) => ((x - view.left) / view.scale) * (left ? -1 : 1);
const onWall = ({ left }, s, z) => (left ? [0, s, z] : [s, 0, z]);
/** Von wo bis wo eine Tafel in dieser Spalte des Bildes reicht. */
const reach = (view, board, x) => [board.top, board.bottom].map((z) => project(view, ...onWall(board, along(view, board, x), z))[1]);

/** Welche Tafel an diesem Bildpunkt hängt: `"tasks"`, `"board"`, `"rules"`, `"git"` oder `null`. */
export function boardAt(view, [x, y]) {
  const found = Object.entries(BOARDS).find(([, board]) => {
    const s = along(view, board, x);
    const [high, low] = reach(view, board, x);
    return s >= board.from && s <= board.to && y >= high && y <= low;
  });
  return found?.[0] ?? null;
}

/** Ob diese Tafel hier hängt: Aufgabenwand, Brett und Arbeitsregeln mit einem Team oder einem Board, der Bildschirm nur mit Git. */
export function hanging(office, board) {
  if (board === "git") return office?.git ? board : null;
  return office?.team || office?.board ? board : null;
}

/** So viele Bildpunkte weit daneben trifft es noch: Das Glas ist klein. */
const NEAR = 5;

/** Ob dieser Bildpunkt auf dem Glas mit den neuen Ideen liegt. */
export function onJar(view, [x, y]) {
  const { at, radius, bottom, top } = IDEAS_JAR;
  const [middle, high] = project(view, ...at, top);
  const [, low] = project(view, ...at, bottom);
  return Math.abs(x - middle) <= across(view, radius) + NEAR && y >= high - NEAR && y <= low + NEAR;
}

/** Ob dieser Bildpunkt auf dem Kasten für Beiträge liegt. */
export function onSlipBox(view, [x, y]) {
  const { from, to, bottom, top, depth } = SLIP_BOX;
  const [left, low] = project(view, from, depth, bottom);
  const [right, high] = project(view, to, 0, top);
  return x >= left - NEAR && x <= right + NEAR && y >= high - NEAR && y <= low + NEAR;
}

const STRIPS = 8;

/** Wie viele Bildpunkte der Tafeln ein Rechteck ungefähr verdeckt; 0 heißt genau keinen. */
export function boardsUnder(view, { left, top, width, height }) {
  let covered = 0;
  for (const board of Object.values(BOARDS)) {
    const [start, end] = [board.from, board.to].map((s) => project(view, ...onWall(board, s, 0))[0]).sort((a, b) => a - b);
    const [first, last] = [Math.max(left, start), Math.min(left + width, end)];
    const wide = (last - first) / STRIPS;
    for (let strip = 0; wide > 0 && strip <= STRIPS; strip += 1) {
      const [high, low] = reach(view, board, first + strip * wide);
      covered += wide * Math.max(0, Math.min(top + height, low) - Math.max(top, high));
    }
  }
  return covered;
}

/** Von der Platte bis zum Boden: In einer dieser Höhen trifft die Maus den Tisch. */
const DESK_HEIGHTS = [0.75, 0.6, 0.45, 0.3, 0.15, 0];

/** Welcher Tisch an diesem Bildpunkt steht, sonst `null`. */
export function deskAt(view, point) {
  for (const z of DESK_HEIGHTS) {
    const [x, y] = floorAt(view, point, z);
    const found = DESKS.find(({ footprint: [x0, y0, x1, y1] }) => x >= x0 && x <= x1 && y >= y0 && y <= y1);
    if (found) return found.id;
  }
  return null;
}

/** Ob dieser Bildpunkt auf einer Fläche parallel zur linken Wand liegt: Seine Spalte sagt, wo, der Rest, wie hoch. */
function onLeft(view, { off, from, to, bottom, top }, [px, py]) {
  const y = off - (px - view.left) / view.scale;
  const [high, low] = [top, bottom].map((z) => project(view, off, y, z)[1]);
  return y >= from && y <= to && py >= high && py <= low;
}

/** Die Vorderseite des Regals. */
const [, SHELF_FROM, SHELF_FRONT, SHELF_TO] = SHELF.footprint;
export const SHELF_FACE = { left: true, off: SHELF_FRONT, from: SHELF_FROM, to: SHELF_TO, bottom: 0, top: SHELF.height };

/** Was vom Regal an diesem Bildpunkt steht: die Nummer eines der ersten `count` Rahmen, `"turntable"`, wenn es `sounds` gibt, `"shelf"` oder `null`. */
export function shelfAt(view, point, count, sounds = false) {
  const frame = FRAMES.slice(0, count).findIndex((place) => onLeft(view, place, point));
  if (frame >= 0) return frame;
  if (sounds && onLeft(view, TURNTABLE, point)) return "turntable";
  const [x, y] = floorAt(view, point, SHELF.height);
  const [x0, y0, x1, y1] = SHELF.footprint;
  return onLeft(view, SHELF_FACE, point) || (x >= x0 && x <= x1 && y >= y0 && y <= y1) ? "shelf" : null;
}

/** Die Mitte einer Tafel oder des Glases auf dem Bild; `null` für eine Ansicht, die nicht im Raum steht. */
export function boardCentre(view, name) {
  if (name === "ideas") return project(view, ...IDEAS_JAR.at, (IDEAS_JAR.bottom + IDEAS_JAR.top) / 2);
  if (!BOARDS[name]) return null;
  const { from, to, bottom, top } = BOARDS[name];
  return project(view, ...onWall(BOARDS[name], (from + to) / 2, (bottom + top) / 2));
}
