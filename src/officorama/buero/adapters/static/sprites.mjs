// Ein Sprite zusammensetzen, drehen und abspielen (Spec 3.11). Der Server hat die JSON gelesen, hier zählt nur noch, welches Bild dran ist. Reine Logik.

import { hasPicture } from "./media.mjs";
import { number, text } from "./texts.mjs";

/** @typedef {{name: string, grund: string | null, ebenen: Record<string, string | null>, zelle: [number, number], fuss: [number, number], achsen: {name: string, bilder: number[]}[], ablauf: {bilder: number[], fps: number, schleife: boolean} | null, bilder: number[][][], darueber: boolean, szenen: import("./scenes.mjs").Scenes | null}} Sheet */

/** Die erste hat auch jede Kachel (`adapters/pillow_previews.py`). */
export const TEAMS = [
  { name: "rot", colour: "#c93a2f" },
  { name: "blau", colour: "#2f6fd0" },
  { name: "gruen", colour: "#3f9447" },
  { name: "violett", colour: "#8a4fc4" },
  { name: "weiss", colour: "#ffffff" },
];
export const SPEEDS = [0.25, 0.5, 1, 2];

/** So lange steht das letzte Bild, bevor etwas Einmaliges von vorn beginnt, in Sekunden bei normaler Geschwindigkeit. */
export const REST = 0.8;
/** Länger ist ein Schritt nie: War die Seite verdeckt, holt niemand die Zeit nach. */
const LONGEST_STEP = 0.25;

export const usable = ({ boegen }) => boegen.filter(({ grund }) => !grund);
export const movements = (sprite) => usable(sprite).filter(({ ablauf }) => ablauf);
export const parts = (sprite) => usable(sprite).filter(({ ablauf }) => !ablauf);

/** Läuft auf Wunsch neben einer Szene her. */
const BESIDE = "unload";
export const besideScenes = (sprite, movement) => (movement?.szenen ? movements(sprite).filter((sheet) => sheet.name === BESIDE && !sheet.szenen && sheet !== movement) : []);

/**
 * Welche Bögen übereinander zu sehen sind, das Unterste zuerst. Wer selbst einen Schatten wirft, ist eine ganze Figur und steht statt des untersten Teils da;
 * eine Drehscheibe ohne Schatten liegt darüber, eine Arbeitsszene immer. Unter der Szene liegt, was in ihrem Abschnitt schon fest steht.
 * @param {Sheet | null} movement
 * @param {Record<string, boolean>} [chosen] was der Nutzer dazu- oder weggenommen hat
 */
export function stack(sprite, movement, chosen = {}) {
  const [base, ...others] = parts(sprite);
  const under = base && (chosen[base.name] ?? (movement?.darueber || !movement?.ebenen.shadow)) ? [base] : [];
  const along = besideScenes(sprite, movement).filter(({ name }) => chosen[name]);
  const states = movement?.szenen?.zustaende;
  return [...under, ...along, ...(states ? [states] : []), ...(movement ? [movement] : []), ...others.filter(({ name }) => chosen[name] ?? true)];
}

/** So groß, dass jeder Bogen hineinpasst, und wo darin der Fußpunkt liegt: für alle an derselben Stelle. @param {Sheet[]} sheets */
export function stageOf(some) {
  const sheets = some.flatMap((sheet) => (sheet.szenen?.zustaende ? [sheet, sheet.szenen.zustaende] : [sheet]));
  const [left, top] = [0, 1].map((axis) => Math.max(...sheets.map(({ fuss }) => fuss[axis])));
  const [right, bottom] = [0, 1].map((axis) => Math.max(...sheets.map(({ zelle, fuss }) => zelle[axis] - fuss[axis])));
  return { size: [left + right, top + bottom], foot: [left, top] };
}

/** Was eine Kachel abspielt: alles, was steht, und die erste Bewegung. So groß ist auch ihr Vorschaubild. */
export function tileStage(sprite) {
  return stageOf([...parts(sprite), ...movements(sprite).slice(0, 1)]);
}

export const DIRECTION = "direction";

/** Je Achse ein Regler; haben mehrere Bögen sie, reicht er bis zum größten Wert. @returns {{name: string, count: number}[]} */
export function sliders(sheets) {
  const counts = new Map();
  for (const { name, bilder } of sheets.flatMap(({ achsen }) => achsen)) counts.set(name, Math.max(counts.get(name) ?? 0, bilder.length));
  return [...counts].map(([name, count]) => ({ name, count }));
}

/**
 * Welcher Wert einer Achse gilt. Die Richtung ist ein Teil einer ganzen Drehung: So sieht ein Rumpf mit 32 Richtungen dorthin, wohin auch der Turm mit 16 zeigt.
 * @param {Record<string, number>} values Richtung als Zahl von 0 bis 1, sonst der Wert selbst
 */
export function valueOf(values, name, count) {
  const value = values[name] ?? 0;
  return name === DIRECTION ? Math.round(value * count) % count : Math.min(value, count - 1);
}
/** Umgekehrt: was sich gemerkt wird, wenn der Regler auf `value` steht. */
export const kept = (name, value, count) => (name === DIRECTION ? value / count : value);

/** Eine ganze Drehung sind so viele Punkte mit der Maus. */
const WHOLE_TURN = 480;
export const turned = (turn, points) => (((turn + points / WHOLE_TURN) % 1) + 1) % 1;

/** Die Ausschnitte, die zu sehen sind, je `[x, y, w, h, ox, oy]`; keiner, wo nichts zu zeichnen ist. @param {Sheet} sheet @returns {number[][]} */
export function cellsOf(sheet, values, frame) {
  const turn = sheet.achsen.reduce((sum, { name, bilder }) => sum + bilder[valueOf(values, name, bilder.length)], 0);
  return sheet.bilder[turn + (sheet.ablauf ? sheet.ablauf.bilder[frame] : 0)] ?? [];
}

/**
 * Welcher Punkt in der Datei des Bogens unter einem Punkt des Zusammengesetzten liegt. Liegen dort mehrere Stücke, zählt das oberste, und neben allen der nächste Rand.
 * @param {Sheet} sheet @param {[number, number]} foot wo der Fußpunkt liegt @param {[number, number]} point
 * @returns {[number, number] | null} `null`, wo nichts zu zeichnen ist
 */
export function onSheet(sheet, values, frame, foot, point) {
  let nearest = null;
  for (const cell of cellsOf(sheet, values, frame)) {
    const within = [0, 1].map((axis) => point[axis] - (foot[axis] - sheet.fuss[axis] + cell[4 + axis]));
    const inside = within.map((each, axis) => Math.min(cell[2 + axis] - 1, Math.max(0, Math.floor(each))));
    const beside = Math.hypot(...within.map((each, axis) => Math.floor(each) - inside[axis]));
    if (!nearest || beside <= nearest.beside) nearest = { beside, at: inside.map((each, axis) => cell[axis] + each) };
  }
  return nearest?.at ?? null;
}

/**
 * Umgekehrt: wo im Zusammengesetzten ein Punkt aus der Datei des Bogens liegt.
 * @returns {[number, number] | null} `null`, wenn dieses Bild des Bogens gerade nicht zu sehen ist
 */
export function fromSheet(sheet, values, frame, foot, point) {
  const cell = cellsOf(sheet, values, frame).findLast((each) => [0, 1].every((axis) => point[axis] >= each[axis] && point[axis] < each[axis] + each[2 + axis]));
  return cell ? [0, 1].map((axis) => point[axis] - cell[axis] + foot[axis] - sheet.fuss[axis] + cell[4 + axis] + 0.5) : null;
}

/** Wie lang ein Durchgang ist, in Bildern. Einmaliges wartet am Ende kurz, wenn `pause` nichts anderes sagt. */
export const round = ({ bilder, fps, schleife, pause = schleife ? 0 : REST }) => bilder.length + pause * fps;
/** Wie viele Bilder in dieser Zeit vergehen. @param {number} seconds seit dem vorigen Mal */
export const passed = (seconds, { fps }, speed = 1) => Math.min(seconds, LONGEST_STEP) * fps * speed;
/** @param {number} at wo der Ablauf steht, in Bildern */
export const advanced = (at, seconds, flow, speed = 1) => (at + passed(seconds, flow, speed)) % round(flow);
export const frameAt = (at, flow) => Math.min(flow.bilder.length - 1, Math.floor(at));
/** Ein Bild vor oder zurück, am Ende geht es vorn weiter. */
export const stepped = (at, by, flow) => (frameAt(at, flow) + by + flow.bilder.length) % flow.bilder.length;

/** So viele Bildpunkte malt eine Ansicht mit allen Richtungen höchstens, sonst ruckelt sie. */
const MOST_POINTS = 3_000_000;

/** Alle Richtungen nebeneinander, ungefähr in der Form der Fläche. @returns {{columns: number, rows: number, scale: number}} */
export function spread(count, [width, height], [wide, high]) {
  const waste = (columns) => Math.max((columns * width) / wide, (Math.ceil(count / columns) * height) / high);
  const all = Array.from({ length: count }, (_, index) => index + 1);
  const columns = all.reduce((best, each) => (waste(each) < waste(best) - 1e-9 ? each : best), 1);
  const rows = Math.ceil(count / columns);
  return { columns, rows, scale: Math.min(1, Math.sqrt(MOST_POINTS / (columns * width * rows * height))) };
}

/** Fertige Vorschaubögen zu diesem Sprite: Sie liegen im selben Ordner. Liegen dort mehrere Sprites, muss ihr Name darin vorkommen. */
export function previews(groups, entry) {
  const group = groups.find(({ eintraege }) => eintraege.some(({ id }) => id === entry.id));
  const beside = (group?.eintraege ?? []).filter(({ ordner }) => ordner === entry.ordner);
  const several = beside.filter(({ art }) => art === "sprite").length > 1;
  return beside.filter((each) => each.art !== "sprite" && hasPicture(each) && /^preview/i.test(each.name) && (!several || each.name.toLowerCase().includes(entry.name.toLowerCase())));
}

/** „8 Bilder, 12 je Sekunde“ */
export const pace = ({ bilder, fps }) => text("sprite.pace", { frames: text("sprite.frames", { count: bilder.length }), fps: number(fps, { maximumFractionDigits: 1 }) });

/** Ein Name aus der JSON, wie ihn ein Mensch sagt. Was hier fehlt, heißt, wie es heißt. */
export const sheetName = (name) => (Object.hasOwn(SHEETS, name) ? text(SHEETS[name]) : name);
export const axisName = (name) => (Object.hasOwn(AXES, name) ? text(AXES[name]) : name);

const SHEETS = {
  walk: "sprite.walk", drive: "sprite.drive", fire: "sprite.fire", die: "sprite.die", idle: "sprite.idle", spin: "sprite.spin", unload: "sprite.unload",
  build: "sprite.build", harvest: "sprite.harvest", fall: "sprite.fall", main: "sprite.main", work: "sprite.work", body: "sprite.body", turret: "sprite.turret", cargo: "sprite.cargo", load: "sprite.cargo",
};
const AXES = {
  direction: "sprite.direction", variant: "sprite.variant", stage: "sprite.stage", goods: "sprite.goods", load: "sprite.load", lift: "sprite.lift", level: "sprite.level",
  state: "sprite.state", open: "sprite.open", axis: "sprite.axis", mask: "sprite.mask", low_side: "sprite.low_side", row: "sprite.row", col: "sprite.col",
};
