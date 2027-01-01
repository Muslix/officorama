// Mopp, Eimer und Müllsack: in der Hand, an der Schulter und abgestellt. Punkte sind Raumpunkte in Metern.

const POLE = "#c9a878";
const STRANDS = "#eceee9";
const SACK = "#3b4a52";

/** Der Eimer; `z` ist sein Boden. */
export function pail(pen, [x, y], z, hex) {
  pen.loft(x, y, [[z, 0.092], [z + 0.2, 0.122], [z + 0.215, 0.13]], hex, { top: "#a9c9d2" });
}

/** Ein Mopp vom Kopf bis zum Ende des Stiels. */
export function mop(pen, head, top) {
  pen.limb([head, top], 0.017, POLE);
  const [x, y, z] = head;
  pen.loft(x, y, [[z - 0.03, 0.115], [z + 0.02, 0.1], [z + 0.085, 0.032]], STRANDS, { top: null });
}

/** Der Müllsack: rund, oben zugebunden. */
export function sack(pen, [x, y, z]) {
  pen.loft(x, y, [[z - 0.24, 0.08], [z - 0.19, 0.17], [z - 0.04, 0.2], [z + 0.1, 0.14], [z + 0.17, 0.04], [z + 0.22, 0.07]], SACK, { top: null });
}

/** Abgestellt: Der Mopp steckt im Eimer, sein Stiel lehnt in Richtung `towards`. */
export function parked(pen, [x, y], [dx, dy], hex) {
  pen.limb([[x, y, 0.16], [x + dx, y + dy, 1.26]], 0.017, POLE);
  pail(pen, [x, y], 0, hex);
  pen.loft(x, y, [[0.19, 0.1], [0.25, 0.085], [0.3, 0.03]], STRANDS, { top: null });
}
