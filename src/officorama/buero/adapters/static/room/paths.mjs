// Wege durch den Raum: von Platz zu Platz über die Gänge aus dem Grundriss, rechts gehalten, mit runden Ecken.
// Reine Rechnung in Metern und Sekunden; wer gerade wo ist, weiß `crew.mjs`.

import { DESKS, FURNITURE, PLACES, WAYS } from "./floorplan.mjs";

/** Länger dauert kein Gang, Aufstehen und Hinsetzen eingeschlossen (DESIGN.md). */
export const LONGEST_WALK = 4;
/** So lange dauert es, vom Stuhl neben den Stuhl zu kommen, und umgekehrt. */
export const RISE = 0.2;
/** Vor der Tür: Hier beginnt und endet, wer kommt und geht. */
export const OUTSIDE = "draussen";
/** So weit neben dem Stuhl steht, wer sich gleich setzt. */
const BESIDE = 0.44;

const STROLL = 2.3;
/** Wer beim Putzen ein Stück weiterzieht, hat es nicht eilig, und darf dafür länger brauchen als ein Gang. */
const AMBLE = 1.4;
const LONGEST_AMBLE = 6.5;
const EASE = 0.25;
const LANE = 0.24;
const BODY = 0.27;
const SAMPLE = 0.05;
const CORNER = 0.32;

const door = PLACES.find(({ id }) => id === "tuer");
const places = new Map([...PLACES, { ...door, id: OUTSIDE, at: [door.at[0], -0.75] }].map((place) => [place.id, place]));
export const placeOf = (id) => places.get(id);

const key = ([x, y]) => `${x}/${y}`;
const distance = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

/** Jeder Punkt der Wege mit seinen Nachbarn. */
const neighbours = new Map();
for (const way of [...WAYS, [door.at, places.get(OUTSIDE).at]]) {
  way.slice(1).forEach((point, index) => {
    for (const [a, b] of [[way[index], point], [point, way[index]]]) {
      neighbours.set(key(a), [...(neighbours.get(key(a)) ?? []), b]);
    }
  });
}

/**
 * Der kürzeste Linienzug über die Gänge zu `goal`. `starts` sind die Punkte, die man vom Anfang aus zuerst
 * erreichen kann: der eigene Platz oder, mitten auf dem Weg, die beiden Enden des Gangstücks.
 */
function shortest(from, starts, goal) {
  const best = new Map(starts.map((point) => [key(point), { point, length: distance(from, point), before: null }]));
  const open = new Set(best.keys());
  while (open.size) {
    const [next] = [...open].sort((a, b) => best.get(a).length - best.get(b).length);
    if (next === key(goal)) break;
    open.delete(next);
    const here = best.get(next);
    for (const point of neighbours.get(next)) {
      const length = here.length + distance(here.point, point);
      if (length >= (best.get(key(point))?.length ?? Infinity) - 1e-9) continue;
      best.set(key(point), { point, length, before: here });
      open.add(key(point));
    }
  }
  const line = [];
  for (let step = best.get(key(goal)); step; step = step.before) line.unshift(step.point);
  return distance(from, line[0]) > 1e-6 ? [from, ...line] : line;
}

const solid = [...FURNITURE, ...DESKS].map(({ footprint }) => footprint);
const taken = PLACES.map(({ at: [x, y] }) => [x - 0.17, y - 0.17, x + 0.17, y + 0.17]);
const between = (value, low, high) => Math.max(low, Math.min(value, high));

/** Wie viel Platz ein gerades Gangstück zum nächsten Möbelstück und zu jedem lässt, der dort sitzt oder steht. */
function clearance(a, b) {
  const [x0, x1] = [Math.min(a[0], b[0]), Math.max(a[0], b[0])];
  const [y0, y1] = [Math.min(a[1], b[1]), Math.max(a[1], b[1])];
  return Math.min(...[...solid, ...taken].map((box) => Math.hypot(Math.max(box[0] - x1, 0, x0 - box[2]), Math.max(box[1] - y1, 0, y0 - box[3]))));
}

const unit = (a, b) => {
  const length = distance(a, b);
  return [(b[0] - a[0]) / length, (b[1] - a[1]) / length];
};

/** Rückt einen Linienzug zur Seite: `side` 1 geht rechts, -1 links, 0 in der Mitte. An beiden Enden bleibt er stehen. */
function shifted(line, side) {
  const parts = line.slice(1).map((point, index) => {
    const [dx, dy] = unit(line[index], point);
    const width = Math.min(LANE, Math.max(0, clearance(line[index], point) - BODY)) * side;
    // Von oben gesehen liegt rechts von (dx, dy) die Richtung (-dy, dx), weil y nach vorn zeigt.
    return { along: [dx, dy], aside: [-dy * width, dx * width], width };
  });
  const [first, last] = [parts[0], parts.at(-1)];
  const near = (part, from, to) => Math.min(0.45, distance(from, to) / 2);
  const start = near(first, line[0], line[1]);
  const end = near(last, line.at(-1), line.at(-2));
  const moved = [line[0], [line[0][0] + first.along[0] * start + first.aside[0], line[0][1] + first.along[1] * start + first.aside[1]]];
  for (let index = 1; index < line.length - 1; index += 1) {
    const [a, b] = [parts[index - 1], parts[index]];
    const [x, y] = line[index];
    const straight = Math.abs(a.along[0] * b.along[0] + a.along[1] * b.along[1]) > 0.5;
    if (straight) {
      const less = Math.abs(a.width) < Math.abs(b.width) ? a : b;
      moved.push([x + less.aside[0], y + less.aside[1]]);
    } else moved.push([x + a.aside[0] + b.aside[0], y + a.aside[1] + b.aside[1]]);
  }
  moved.push([line.at(-1)[0] - last.along[0] * end + last.aside[0], line.at(-1)[1] - last.along[1] * end + last.aside[1]], line.at(-1));
  return moved;
}

/** Punkte in gleichem Abstand auf einem Linienzug. */
function sampled(line) {
  const points = [line[0]];
  let rest = 0;
  for (let index = 1; index < line.length; index += 1) {
    const [a, b] = [line[index - 1], line[index]];
    const length = distance(a, b);
    let at = SAMPLE - rest;
    for (; at <= length; at += SAMPLE) points.push([a[0] + ((b[0] - a[0]) * at) / length, a[1] + ((b[1] - a[1]) * at) / length]);
    rest = length - (at - SAMPLE);
  }
  if (distance(points.at(-1), line.at(-1)) > 1e-6) points.push(line.at(-1));
  return points;
}

/** Rundet Ecken: Jeder Punkt wird die Mitte seiner Umgebung, an den Enden wird sie kleiner. */
function softened(points) {
  const reach = Math.round(CORNER / SAMPLE);
  return points.map((_, index) => {
    const wide = Math.min(reach, index, points.length - 1 - index);
    const around = points.slice(index - wide, index + wide + 1);
    return [0, 1].map((axis) => around.reduce((sum, point) => sum + point[axis], 0) / around.length);
  });
}

/** Eine Bahn: Punkte mit der Strecke bis zu jedem, dazu Schrittlänge und Dauer. */
function track(points, line, limit, pace = STROLL) {
  const lengths = [0];
  for (let index = 1; index < points.length; index += 1) lengths.push(lengths.at(-1) + distance(points[index - 1], points[index]));
  const length = lengths.at(-1);
  const duration = Math.min(length / pace + EASE, limit);
  const speed = length / Math.max(0.05, duration - EASE);
  const steps = Math.max(1, Math.round(length / between(0.3 + 0.12 * speed, 0.45, 0.95)));
  return { points, lengths, length, line, duration, speed, steps };
}

/**
 * Bahn von einem Platz zum anderen. Wer sitzt, beginnt und endet neben dem Stuhl.
 * @param {string} from Kennung aus `PLACES` oder `OUTSIDE`
 * @param {string} to
 * @param {number} side 1 rechts, 0 Mitte, -1 links
 * @param {boolean} ambles ob jemand beim Putzen weiterzieht
 */
export function trackBetween(from, to, side = 1, ambles = false) {
  const [start, goal] = [placeOf(from), placeOf(to)];
  return finished(shortest(start.at, [start.at], goal.at), start, goal, side, null, ambles);
}

/** Neue Bahn von mitten auf einer anderen, nach `gone` Metern. */
export function trackFrom(old, gone, to, side = 1) {
  const at = pointAt(old, gone);
  // Das Gangstück, auf dem man gerade ist: Von dort geht es zu einem seiner beiden Enden weiter.
  let nearest = { away: Infinity };
  old.line.slice(1).forEach((end, index) => {
    const begin = old.line[index];
    const [dx, dy] = unit(begin, end);
    const along = between((at[0] - begin[0]) * dx + (at[1] - begin[1]) * dy, 0, distance(begin, end));
    const on = [begin[0] + dx * along, begin[1] + dy * along];
    if (distance(on, at) < nearest.away) nearest = { away: distance(on, at), on, ends: [begin, end] };
  });
  const known = nearest.ends.filter((point) => neighbours.has(key(point)));
  const line = shortest(nearest.on, known, placeOf(to).at);
  return finished(line, { pose: "stand" }, placeOf(to), side, at);
}

function finished(line, start, goal, side, at = null, ambles = false) {
  const cut = [...line];
  const trim = (index, inner) => {
    const [dx, dy] = unit(cut[index], cut[inner]);
    cut[index] = [cut[index][0] + dx * BESIDE, cut[index][1] + dy * BESIDE];
  };
  if (cut.length < 2) cut.push(cut[0].map((value) => value + 1e-3));
  if (start.pose === "sit") trim(0, 1);
  if (goal.pose === "sit" && distance(cut.at(-1), cut.at(-2)) > BESIDE + 0.01) trim(cut.length - 1, cut.length - 2);
  const moved = shifted(cut, side);
  if (at) moved[0] = at;
  const sides = (start.pose === "sit" ? RISE : 0) + (goal.pose === "sit" ? RISE : 0);
  return ambles ? track(softened(sampled(moved)), line, LONGEST_AMBLE, AMBLE) : track(softened(sampled(moved)), line, LONGEST_WALK - sides);
}

/** Ort nach `gone` Metern auf einer Bahn. */
export function pointAt({ points, lengths, length }, gone) {
  const goal = between(gone, 0, length);
  let [low, high] = [0, lengths.length - 1];
  while (high - low > 1) {
    const middle = (low + high) >> 1;
    if (lengths[middle] <= goal) low = middle;
    else high = middle;
  }
  const share = (goal - lengths[low]) / (lengths[high] - lengths[low] || 1);
  return [0, 1].map((axis) => points[low][axis] + (points[high][axis] - points[low][axis]) * share);
}

/** Blickrichtung nach `gone` Metern, über ein Stück gemittelt, damit sich niemand ruckartig dreht. */
export function headingAt(track, gone) {
  const [a, b] = [pointAt(track, gone - 0.18), pointAt(track, gone + 0.18)];
  return distance(a, b) > 1e-6 ? unit(a, b) : [0, 1];
}

/** Strecke nach `time` Sekunden: kurz anlaufen, gleichmäßig gehen, kurz auslaufen. */
export function goneAfter({ duration, length }, time) {
  const t = between(time, 0, duration);
  const ease = Math.min(EASE, duration / 2);
  const speed = length / (duration - ease);
  if (t < ease) return (speed * t * t) / (2 * ease);
  if (t > duration - ease) return length - (speed * (duration - t) ** 2) / (2 * ease);
  return speed * (t - ease / 2);
}

const REACH = 0.28;
/** So hoch hebt sich ein Fuß beim Schritt. */
export const LIFT = 0.1;

/**
 * Wo die beiden Füße nach `gone` Metern sind, als Raumpunkte. Ein Fuß, der steht, steht fest auf einer Stelle des
 * Bodens, bis der Körper über ihn hinweg ist; so rutscht niemand. `lift` ist, wie hoch er gerade ist.
 */
export function feetAt(track, gone) {
  const { length, steps } = track;
  const stride = length / steps;
  const reach = Math.min(REACH, stride * 0.55);
  return [0, 1].map((foot) => {
    const falls = [0];
    for (let step = 1; step < steps; step += 1) if (step % 2 === foot) falls.push(step * stride);
    falls.push(length);
    const next = falls.findIndex((fall) => fall > gone);
    const from = next < 0 ? length : falls[next - 1] ?? 0;
    const to = next < 0 ? length : falls[next];
    const middle = (from + to) / 2;
    // Der erste und der letzte Schritt sind halb so lang: Da hebt sich der Fuß früher, sonst schnellte er vor.
    const swing = (to - from) * (to - from < stride * 1.5 ? 0.38 : 0.22);
    const up = Math.min(from + reach, middle - swing);
    const down = Math.max(to - reach, middle + swing);
    const share = to > from ? between((gone - up) / (down - up), 0, 1) : 1;
    // Der freie Fuß folgt der Bahn, auch um die Ecke, statt quer von Tritt zu Tritt zu fliegen.
    const soft = share * share * (3 - 2 * share);
    return { at: tread(track, from + (to - from) * soft, foot), lift: LIFT * Math.sin(Math.PI * share), planted: share === 0 || share === 1 };
  });
}

function tread(track, gone, foot) {
  const [x, y] = pointAt(track, gone);
  const [dx, dy] = headingAt(track, gone);
  const aside = foot ? 0.085 : -0.085;
  return [x - dy * aside, y + dx * aside];
}
