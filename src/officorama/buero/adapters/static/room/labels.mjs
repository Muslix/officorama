// Ordnet Namensschilder an: über den Köpfen, ohne einander zu verdecken und ohne den Rand zu berühren.

const GAP = 3;
/** So oft rücken sie höchstens: Mit einer Blase zwischen vielen Schildern braucht es im kleinsten Fenster mehr als 60. */
const ROUNDS = 120;
/** So hoch steht die Blase über dem Schild, dazwischen ist ihre Spitze. */
export const TIP = 9;

const keep = (value, low, high) => Math.max(low, Math.min(value, Math.max(low, high)));

/**
 * Der Platz, den ein Schild mit seiner Blase braucht, für `spread`.
 * @param {{width: number, height: number}[]} sizes das Schild und, wenn jemand spricht, die Blase
 * @param {{x: number, y: number, side: number}} point aus `anchor`
 * @param {number} shift so weit ist die Blase nach rechts gerückt
 * @returns {{x: number, y: number, width: number, height: number, indent: number}} `indent`: So weit rechts vom linken Rand begänne
 *   beides ohne das Rücken
 */
export function outline(sizes, { x, y, side }, shift = 0) {
  const start = Math.min(...sizes.map(({ width }) => x + (side - 0.5) * width));
  const edges = sizes.map(({ width }, index) => [0, 1].map((share) => x + (side - 0.5 + share) * width + (index ? shift : 0)));
  const [left, right] = [Math.min(...edges.flat()), Math.max(...edges.flat())];
  const height = sizes.reduce((sum, size) => sum + size.height, (sizes.length - 1) * TIP);
  return { x: (left + right) / 2, y, width: right - left, height, indent: start - left };
}

/**
 * @param {{x: number, y: number, width: number, height: number, firm?: boolean}[]} labels `x` ist die Mitte, `y` die Unterkante;
 *   einem mit `firm` weichen die anderen aus, solange es auch so geht
 * @param {{width: number, height: number}} field
 * @param {{left: number, top: number, width: number, height: number}[]} kept diese Stellen lassen alle ohne `firm` frei, solange es
 *   auch so geht
 * @returns {{left: number, top: number}[]} in derselben Reihenfolge
 */
export function spread(labels, field, kept = []) {
  const placed = labels.map(({ x, y, width, height, firm = false }) => ({ left: x - width / 2, top: y - height, width, height, firm }));
  const inside = (label) => {
    label.left = keep(label.left, GAP, field.width - label.width - GAP);
    label.top = keep(label.top, GAP, field.height - label.height - GAP);
  };
  const free = kept.map((place) => ({ ...place, firm: true }));
  placed.forEach(inside);
  for (let round = 0; round < ROUNDS; round += 1) {
    let moved = false;
    if (round === ROUNDS / 2) {
      free.length = 0;
      for (const label of placed) label.firm = false;
    }
    for (let one = 0; one < placed.length; one += 1) {
      for (let two = one + 1; two < placed.length; two += 1) moved = part(placed[one], placed[two]) || moved;
    }
    for (const label of placed) if (!label.firm) for (const place of free) moved = part(label, place) || moved;
    placed.forEach(inside);
    if (!moved) break;
  }
  return placed.map(({ left, top }) => ({ left: Math.round(left), top: Math.round(top) }));
}

/** Schiebt zwei Schilder auseinander, in der Richtung, in der es kürzer ist. */
function part(a, b) {
  const over = Math.min(a.left + a.width, b.left + b.width) - Math.max(a.left, b.left) + GAP;
  const down = Math.min(a.top + a.height, b.top + b.height) - Math.max(a.top, b.top) + GAP;
  if (over <= 0 || down <= 0) return false;
  const [side, size, amount] = over < down ? ["left", "width", over] : ["top", "height", down];
  const first = a[side] + a[size] / 2 <= b[side] + b[size] / 2 ? a : b;
  const second = first === a ? b : a;
  // Zwei gleiche teilen sich den Weg, einem festen weicht das andere ganz aus.
  const share = first.firm === second.firm ? 0.5 : Number(second.firm);
  first[side] -= (amount + 1) * share;
  second[side] += (amount + 1) * (1 - share);
  return true;
}
