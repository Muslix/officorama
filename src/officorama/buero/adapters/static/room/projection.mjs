// Vom Raum aufs Bild: isometrisch 2:1, und in welcher Reihenfolge gezeichnet wird. Reine Rechnung.

/** Höhe eines Meters nach oben, gemessen in waagerechten Metern (Blick aus 30 Grad). */
const UP = Math.sqrt(1.5);
/** Länge eines Meters, der quer zum Blick liegt; damit wird eine Kugel ein Kreis. */
const ACROSS = Math.SQRT2;
/** Richtung vom Raum zum Auge. */
export const EYE = [Math.sqrt(3 / 8), Math.sqrt(3 / 8), 0.5];

/** So groß ist der Raum auf dem Bild bei `scale` 1. */
const extent = ({ width, depth, height }) => [width + depth, (width + depth) / 2 + height * UP];

/** Breite zu Höhe des gezeichneten Raums. */
export function shape(room) {
  const [across, high] = extent(room);
  return across / high;
}

/**
 * Passt den Raum so groß wie möglich in ein Feld von `width` × `height` Punkten.
 * `scale` ist die halbe Breite eines Quadratmeters auf dem Bild.
 */
export function fit(room, width, height, margin = { top: 0, right: 0, bottom: 0, left: 0 }) {
  const [across, high] = extent(room);
  const free = [width - margin.left - margin.right, height - margin.top - margin.bottom];
  const scale = Math.max(1, Math.min(free[0] / across, free[1] / high));
  const size = [across * scale, high * scale];
  return {
    scale,
    left: margin.left + (free[0] - size[0]) / 2 + room.depth * scale,
    top: margin.top + (free[1] - size[1]) / 2 + room.height * UP * scale,
  };
}

/**
 * So viele Bildpunkte braucht der Canvas, damit er bei 125 % oder 150 % Anzeigegröße scharf bleibt.
 * `measured` ist die Angabe des Browsers auf den Punkt genau; sie fehlt manchmal oder kennt die Vergrößerung nicht.
 */
export function screenPixels(measured, size, ratio) {
  const wanted = size.map((value) => Math.max(1, Math.round(value * ratio)));
  const exact = measured?.every((value, index) => Math.abs(value - wanted[index]) <= 1);
  return exact ? measured : wanted;
}

/** Punkt des Raums als Bildpunkt. */
export function project({ scale, left, top }, x, y, z = 0) {
  return [left + (x - y) * scale, top + ((x + y) / 2 - z * UP) * scale];
}

/**
 * Wo ein Punkt des Raums liegt, der zu einer kleiner gezeichneten Figur gehört. `size` 0,8 heißt: vier Fünftel des Abstands
 * von `pivot`, dem Punkt, der dabei stehen bleibt.
 */
export const shrunk = ({ size = 1, pivot }, point) => (size === 1 ? point : point.map((value, axis) => pivot[axis] + (value - pivot[axis]) * size));

/** Welcher Punkt des Raums in der Höhe `z` an diesem Bildpunkt liegt. */
export function floorAt({ scale, left, top }, [px, py], z = 0) {
  const [difference, sum] = [(px - left) / scale, 2 * ((py - top) / scale + z * UP)];
  return [(sum + difference) / 2, (sum - difference) / 2];
}

/** Länge auf dem Bild von etwas, das quer zum Blick liegt. */
export const across = (view, metres) => metres * ACROSS * view.scale;

/** Wie nah etwas am Auge ist; Größeres verdeckt Kleineres. */
export const nearness = ([x, y, z]) => x * EYE[0] + y * EYE[1] + z * EYE[2];

/** Ob Quader `a` hinter Quader `b` liegt. Quader sind `[x0, y0, z0, x1, y1, z1]`. */
function behind(a, b) {
  return a[3] <= b[0] || a[4] <= b[1] || a[5] <= b[2];
}

const centre = (box) => nearness([(box[0] + box[3]) / 2, (box[1] + box[4]) / 2, (box[2] + box[5]) / 2]);

/**
 * Sortiert Dinge mit `box` von hinten nach vorn. Liegt eines in jeder Lesart hinter einem anderen, kommt es
 * zuerst; die Mitte allein genügt nicht, sonst verdeckt ein langer Tisch, wer davor steht.
 */
export function backToFront(things) {
  const waiting = [...things].sort((a, b) => centre(a.box) - centre(b.box));
  const done = new Set();
  const sorted = [];
  const visit = (thing) => {
    if (done.has(thing)) return;
    done.add(thing);
    for (const other of waiting) {
      if (!done.has(other) && behind(other.box, thing.box) && !behind(thing.box, other.box)) visit(other);
    }
    sorted.push(thing);
  };
  waiting.forEach(visit);
  return sorted;
}
