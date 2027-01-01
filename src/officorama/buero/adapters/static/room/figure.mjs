// Ein Mensch aus runden Teilen: Kopf mit Gesicht und Haar, Rumpf, Arme, Beine, alle mit Gelenken.
// Alle Maße gelten im eigenen Raum der Person: `f` nach vorn, `s` zur Seite, `z` nach oben.
// Wie die Gelenke gerade stehen, rechnet `motions.mjs` aus; hier wird nur gezeichnet.

import { mix } from "./colours.mjs";
import { holding } from "./held.mjs";
import { nearness } from "./projection.mjs";
import { circle } from "./pen.mjs";

const HEAD = 0.172;
const SITTING = 0.5;
const STANDING = 0.74;
const ARM = [0.24, 0.25];

/** Rechnet Punkte der Person in Raumpunkte um. */
export function frame([x, y], [fx, fy]) {
  return (f, s, z = 0) => [x + f * fx - s * fy, y + f * fy + s * fx, z];
}

const direction = ([fx, fy], f, s, z) => [f * fx - s * fy, f * fy + s * fx, z];

/** Wie `frame`, aber der Oberkörper neigt sich mit: `z` zählt wie im Sitzen, die Hüfte ist bei 0,5. */
function upper({ at, facing, hip, lean, sway }) {
  const to = frame(at, facing);
  return (f, s, z) => {
    const high = z - SITTING;
    return to(f + lean * high, s + sway * high, hip + high * (1 - 0.4 * lean * lean));
  };
}

/** Mittleres Gelenk zwischen `a` und `b` für zwei Knochen, geknickt in Richtung `pole`. Zu weit weg heißt: gestreckt. */
export function joint(a, b, [first, second], pole) {
  const away = b.map((value, i) => value - a[i]);
  const length = Math.hypot(...away) || 1e-6;
  const reach = Math.min(length, first + second - 1e-4);
  const line = away.map((value) => value / length);
  const end = a.map((value, i) => value + line[i] * reach);
  const along = Math.max(-first, Math.min(first, (reach * reach + first * first - second * second) / (2 * reach)));
  const out = Math.sqrt(first * first - along * along);
  const inLine = pole.reduce((sum, value, i) => sum + value * line[i], 0);
  const side = pole.map((value, i) => value - line[i] * inLine);
  const size = Math.hypot(...side) || 1;
  return { bend: a.map((value, i) => value + line[i] * along + (side[i] / size) * out), end };
}

const POLES = { down: [-0.25, 0.6, -1], out: [0.35, 1, -0.1], up: [0.1, 1, -0.5], hips: [-0.35, 1, 0.1], back: [-1, 0.25, -0.5] };

/** Schulter, Ellbogen und Hand je Arm, im Raum der Person. */
function armJoints({ hip, lean, sway, hands, elbows }) {
  return hands.map((hand, index) => {
    const side = index ? 1 : -1;
    const high = 0.925 - SITTING;
    const shoulder = [0.01 + lean * high, side * 0.185 + sway * high, hip + high];
    const raised = hand[2] - hip > 0.72;
    const [f, s, z] = POLES[raised || elbows === "back" || elbows === "hips" ? elbows : "down"];
    // Wer die Hand hebt, streckt auch die Schulter: Man soll sie über dem Kopf sehen.
    const bones = raised && elbows === "up" ? ARM.map((bone) => bone * 1.2) : ARM;
    const { bend, end } = joint(shoulder, hand, bones, [f, s * side, z]);
    return { side, shoulder, elbow: bend, hand: end };
  });
}

/** Ob ein Arm auf dem Tisch liegt: Dann kommt er erst nach der Tischplatte ins Bild. */
export const onTable = ({ kind, hip }, [f, , z]) => kind === "desk" && f > 0.33 && z - hip < 0.62;

/** Ob das, was jemand vor sich hat, auf dem Tisch liegt. */
export const liesOnTable = ({ kind, prop }) => kind === "desk" && Boolean(prop && holding(prop).table);

/**
 * Zeichnet eine Person. `part` trennt, was der Tisch verdeckt (`body`), von dem, was auf ihm liegt (`table`).
 */
export function person(pen, pose, look, part = "body") {
  if ((pose.size ?? 1) === 1) return drawn(pen, pose, look, part);
  // Kleiner wird das fertige Bild, nicht jedes Maß: um den Punkt, der dabei stehen bleibt.
  const { context } = pen;
  const [x, y] = pen.at(...pose.pivot);
  context.save();
  context.translate(x, y);
  context.scale(pose.size, pose.size);
  context.translate(-x, -y);
  drawn(pen, pose, look, part);
  context.restore();
}

function drawn(pen, pose, look, part) {
  const to = frame(pose.at, pose.facing);
  const up = upper(pose);
  const parts = [];
  const centre = up(0.03, 0, 1.235);
  const face = nearness(centre);
  const wanted = armJoints(pose).filter((_, index) => onTable(pose, pose.hands[index]) === (part === "table"));
  const ranks = wanted.map((arm) => {
    const [elbow, hand] = [to(...arm.elbow), to(...arm.hand)];
    const high = arm.hand[2] - pose.hip > 0.5 && arm.hand[0] - pose.lean * 0.6 > 0.05;
    const rank = high ? face + 0.01 * Math.sign(facingEye(pose.facing) - 0.5) : (nearness(elbow) + nearness(hand)) / 2;
    parts.push([rank, () => armOf(pen, to, arm, look)]);
    return rank;
  });
  const pieces = part === "body" && pose.prop ? holding(pose.prop).pieces?.(pose) : null;
  if (pieces) for (const { at, draw } of pieces) parts.push([nearness(to(...at)), () => draw(pen, to, look)]);
  else if (pose.prop && (part === "table") === liesOnTable(pose)) {
    const { over, lap, draw } = holding(pose.prop);
    const rank = lap && facingEye(pose.facing) ? Math.max(...ranks, nearness(to(0.46, 0, 0.8))) + 1e-4 : ranks.length ? (over ? Math.max(...ranks) + 1e-4 : Math.min(...ranks) - 1e-4) : nearness(to(0.4, 0, 0.8));
    parts.push([rank, () => draw(pen, to, pose)]);
  }
  if (part === "body") {
    for (const [index, foot] of pose.feet.entries()) parts.push(leg(pen, to, pose, foot, index ? 1 : -1, look));
    parts.push([nearness(up(0, 0, 0.75)), () => torso(pen, up, pose, look)]);
    parts.push([face, () => head(pen, centre, pose, look)]);
    if (pose.bag) parts.push([nearness(up(-0.24, 0, 0.75)), () => bag(pen, pose, look)]);
  }
  for (const [, draw] of parts.sort((a, b) => a[0] - b[0])) draw();
}

function leg(pen, to, { hip }, [f, s, lift], side, look) {
  const seated = Math.max(0, Math.min(1, (STANDING - hip) / (STANDING - SITTING)));
  const bones = [0.32 + 0.02 * seated, 0.35 + 0.07 * seated];
  const { bend, end } = joint([0, side * 0.088, hip], [f, s, lift + 0.08], bones, [1, side * 0.12, 0.2 + 0.4 * seated]);
  const points = [[0, side * 0.088, hip], bend, end].map((point) => to(...point));
  return [nearness(points[1]) - (seated ? 0 : 0.12), () => {
    pen.limb(points, 0.068, look.legs);
    pen.limb([to(end[0], end[1], end[2] - 0.035), to(end[0] + 0.09, end[1] + side * 0.008, end[2] - 0.045)], 0.045, "#e9ecec");
  }];
}

function torso(pen, up, { at: [x, y], facing, hip, lean, sway }, look) {
  const body = [
    [0.45, 0.15, 0.12], [0.55, 0.16, 0.125], [0.72, 0.165, 0.12, 0.01], [0.86, 0.19, 0.118, 0.015],
    [0.94, 0.185, 0.105, 0.015], [0.99, 0.13, 0.085, 0.01], [1.015, 0.07, 0.06, 0.01],
  ].map(([z, wide, deep, forward = 0]) => {
    const high = z - SITTING;
    return [hip + high * (1 - 0.4 * lean * lean), wide, deep, forward + lean * high, sway * high];
  });
  pen.loft(x, y, body, look.top, { facing, top: null, parts: 16 });
  if (facingEye(facing)) front(pen, up, look);
  if (look.cut === "hoodie") {
    pen.limb([up(-0.02, -0.11, 1.0), up(-0.1, 0, 1.0), up(-0.02, 0.11, 1.0)], 0.048, look.top);
  }
  pen.limb([up(0.01, 0, 0.99), up(0.02, 0, 1.09)], 0.052, look.skin);
}

/** Rucksack: Wer kommt oder geht, trägt ihn. */
function bag(pen, { at: [x, y], facing, hip, lean }, look) {
  const sections = [[0.56, 0.1, 0.05], [0.6, 0.125, 0.075], [0.84, 0.125, 0.08], [0.93, 0.08, 0.045]];
  pen.loft(x, y, sections.map(([z, wide, deep]) => [hip + z - SITTING, wide, deep, lean * (z - SITTING) - 0.18]), mix(look.desk, "#2b363c", 0.4), { facing, parts: 12 });
}

const facingEye = ([fx, fy]) => fx + fy > 0.2;

/** Was man nur von vorn sieht: Hemd, Knöpfe, Kragen, Kordeln. */
function front(pen, to, look) {
  const on = (s, z, out = 0) => to(0.125 + out - 1.4 * s * s, s, z);
  const shirt = pen.colour(look.shirt, 0.2);
  if (look.cut === "blazer" || look.cut === "vest") {
    const wide = look.cut === "vest" ? 0.075 : 0.055;
    pen.face([on(-wide, 0.985, -0.03), on(wide, 0.985, -0.03), on(0.02, 0.6), on(-0.02, 0.6)], shirt);
    for (const side of [-1, 1]) {
      const lapel = [on(side * wide, 0.985, -0.03), on(side * (wide + 0.055), 0.93), on(side * 0.022, 0.7)];
      pen.face(lapel, pen.colour(look.top, side < 0 ? 0.45 : -0.1));
    }
  }
  if (look.cut === "vest") {
    for (const side of [-1, 1]) pen.line([on(side * 0.11, 0.92), on(side * 0.11, 0.6)], pen.colour("#eef0e4", 0.3), 1.6);
  }
  if (look.cut === "hoodie") {
    for (const side of [-1, 1]) pen.line([on(side * 0.03, 0.97), on(side * 0.035, 0.83)], shirt, 1.3);
    pen.face([on(-0.09, 0.66), on(0.09, 0.66), on(0.11, 0.56), on(-0.11, 0.56)], pen.colour(look.top, -0.35));
  }
  if (look.cut === "jumper") {
    pen.face([on(-0.06, 1.0, -0.04), on(0.06, 1.0, -0.04), on(0, 0.955)], shirt);
    for (const z of [0.84, 0.8]) {
      const band = [-0.17, -0.09, 0, 0.09, 0.17].map((s) => on(s, z));
      pen.line(band, pen.colour(look.shirt, 0.1), 2.2);
    }
  }
}

function armOf(pen, to, { shoulder, elbow, hand }, look) {
  const sleeve = look.cut === "vest" ? look.shirt : look.top;
  const length = Math.hypot(...hand.map((value, i) => value - elbow[i])) || 1;
  const palm = hand.map((value, i) => value + ((value - elbow[i]) / length) * 0.03);
  pen.limb([to(...shoulder), to(...elbow)], 0.056, sleeve);
  pen.limb([to(...elbow), to(...hand)], 0.046, sleeve);
  pen.ball(to(...palm), 0.045, look.skin);
}

/** Kopf mit Haar und allem, was darauf sitzt. Codex hat stattdessen einen Helm mit dunklem Visier. */
function head(pen, centre, pose, look) {
  const { turn, nod, blink } = pose;
  const [fx, fy] = pose.facing;
  const [x, y, z] = centre;
  const facing = [fx * Math.cos(turn) - fy * Math.sin(turn), fx * Math.sin(turn) + fy * Math.cos(turn)];
  const [bow, rise] = [Math.sin(nod), Math.cos(nod)];
  const axis = (f, s, up) => direction(facing, f * rise + up * bow, s, up * rise - f * bow);
  const from = (f, s, up) => {
    const [dx, dy, dz] = axis(f, s, up);
    return [x + dx, y + dy, z + dz];
  };
  if (look.style === "robot") return robot(pen, centre, from, axis, look, blink);
  const parts = [[centre, () => {
    pen.ball(centre, HEAD, look.skin, 1.06);
    if (look.extra === "beard") pen.cap(from(0.004, 0, -0.012), HEAD * 1.05, axis(0.75, 0, -0.95), 0.82, look.hair);
    face(pen, centre, axis, look, blink);
    hairline(pen, from, axis, look);
  }]];
  for (const side of [-1, 1]) {
    parts.push([from(0.03, side * HEAD, -0.01), () => {
      if (look.style !== "bob" && look.style !== "long") pen.ball(from(0, side * HEAD * 0.98, -0.02), 0.034, look.skin);
    }]);
  }
  parts.push(...strands(pen, from, look), ...extras(pen, from, axis, look));
  for (const [, draw] of parts.sort((a, b) => nearness(a[0]) - nearness(b[0]))) draw();
}

/** Der Kopf von Codex: hell und rund, vorn ein dunkles Visier mit zwei Augen, darauf eine Antenne. */
function robot(pen, centre, from, axis, look, blink) {
  const parts = [
    [centre, () => {
      pen.ball(centre, HEAD * 1.06, look.skin);
      pen.cap(centre, HEAD * 1.09, axis(1, 0, -0.02), 1.02, "#22323a");
      const spot = onHead(centre, axis, HEAD * 1.1);
      const eyes = [-1, 1].map((side) => spot(0.92, side * 0.34, 0.02)).filter(({ seen }) => seen);
      for (const { point } of eyes) {
        if (blink) pen.line([point, [point[0] + 0.02, point[1] - 0.02, point[2]]], pen.colour(look.shirt, 0.6), 1.6);
        else mark(pen, point, 0.026, 0.04, pen.colour(look.shirt, 0.9));
      }
    }],
    [from(0, 0, 0.3), () => {
      pen.limb([from(0, 0, 0.17), from(0, 0, 0.27)], 0.012, "#7b8a90");
      pen.ball(from(0, 0, 0.29), 0.034, look.desk);
    }],
    ...[-1, 1].map((side) => [from(0.03, side * 0.24, 0), () => pen.ball(from(0, side * 0.18, 0), 0.056, look.desk)]),
  ];
  for (const [, draw] of parts.sort((a, b) => nearness(a[0]) - nearness(b[0]))) draw();
}

function hairline(pen, from, axis, look) {
  const angle = { short: 1.42, curls: 1.4, bob: 1.62, ponytail: 1.5, bun: 1.5, long: 1.62 }[look.style];
  pen.cap(from(-0.012, 0, 0.012), HEAD * 1.09, axis(-0.72, 0, 0.8), angle, look.hair);
  // Pony und Scheitel machen aus der Haube eine Frisur.
  if (look.style === "bob") pen.cap(from(0.002, 0, 0.006), HEAD * 1.07, axis(0.62, 0, 0.9), 0.62, look.hair);
  if (look.style === "short") pen.cap(from(0, 0, 0.01), HEAD * 1.1, axis(0.35, 0.25, 1), 0.72, look.hair);
  if (look.style === "bun" || look.style === "long") {
    pen.cap(from(0, 0, 0.004), HEAD * 1.08, axis(0.3, -0.6, 0.85), 0.78, look.hair);
  }
  if (look.style === "ponytail") pen.cap(from(0, 0, 0.004), HEAD * 1.07, axis(0.35, 0, 1), 0.74, look.hair);
}

const CURLS = [
  [0.1, 0, 0.15], [0.05, 0.1, 0.14], [0.05, -0.1, 0.14], [-0.06, 0.13, 0.1], [-0.06, -0.13, 0.1], [-0.03, 0, 0.19],
  [-0.12, 0.06, 0.12], [-0.12, -0.06, 0.12], [0.01, 0.16, 0.05], [0.01, -0.16, 0.05], [-0.14, 0, 0.02],
  [-0.09, 0.13, -0.02], [-0.09, -0.13, -0.02],
];

/** Haar, das über die Haube hinaussteht. */
function strands(pen, from, look) {
  const ball = (f, s, z, radius) => [from(f, s, z), () => pen.ball(from(f, s, z), radius, look.hair)];
  const strand = (points, radius) => [from(...points[1]), () => pen.limb(points.map((p) => from(...p)), radius, look.hair)];
  switch (look.style) {
    case "curls":
      return CURLS.map(([f, s, z]) => ball(f, s, z, 0.062));
    case "bun":
      return [ball(-0.1, 0, 0.2, 0.082)];
    case "ponytail":
      return [
        ball(-0.17, 0, 0.09, 0.055),
        strand([[-0.18, 0, 0.08], [-0.26, 0.03, -0.02], [-0.25, 0.05, -0.2]], 0.055),
      ];
    case "bob":
      return [-1, 1].map((side) => strand([[-0.05, side * 0.15, 0.03], [-0.03, side * 0.165, -0.06], [0.01, side * 0.15, -0.13]], 0.05));
    case "long":
      return [
        ...[-1, 1].map((side) => strand([[-0.05, side * 0.15, 0.02], [-0.05, side * 0.17, -0.12], [0, side * 0.16, -0.27]], 0.05)),
        strand([[-0.13, 0, 0], [-0.15, 0, -0.14], [-0.14, 0, -0.28]], 0.1),
      ];
    default:
      return [];
  }
}

/** Brille, Kopfhörer, Mütze: woran man jemanden zusätzlich erkennt. */
function extras(pen, from, axis, look) {
  switch (look.extra) {
    case "headphones":
      return [
        [from(-0.02, 0, 0.24), () => {
          const band = Array.from({ length: 13 }, (_, i) => {
            const angle = (i / 12) * Math.PI;
            return from(-0.015, Math.cos(angle) * 0.2, Math.sin(angle) * 0.225);
          });
          pen.limb(band, 0.018, "#e8eeee");
        }],
        ...[-1, 1].map((side) => [from(0.05, side * 0.24, 0), () => pen.ball(from(0, side * 0.205, -0.01), 0.056, "#e8eeee")]),
      ];
    case "beret":
      return [[from(0.05, 0, 0.3), () => {
        pen.cap(from(-0.02, 0.03, 0.055), HEAD * 1.22, axis(-0.3, 0.32, 1), 1.08, look.top);
        pen.ball(from(-0.07, 0.09, 0.262), 0.017, look.top);
      }]];
    default:
      return [];
  }
}

/** Ein Punkt auf der Kugel des Kopfes und ob man ihn von hier aus sieht. */
const onHead = (centre, axis, radius) => (f, s, up, out = 1) => {
  const length = Math.hypot(f, s, up) / (radius * out);
  const [dx, dy, dz] = axis(f / length, s / length, up / length);
  return { point: [centre[0] + dx, centre[1] + dy, centre[2] + dz], seen: nearness([dx, dy, dz]) > 0.2 * HEAD };
};

function mark(pen, point, wide, high, fill) {
  const { context, view } = pen;
  context.beginPath();
  context.ellipse(...pen.at(...point), wide * view.scale, high * view.scale, 0, 0, Math.PI * 2);
  context.fillStyle = fill;
  context.fill();
}

function face(pen, centre, axis, look, blink) {
  const spot = onHead(centre, axis, HEAD);
  const dot = ({ point, seen }, wide, high, fill) => seen && mark(pen, point, wide, high, fill);
  const ink = pen.colour("#2b2a2e");
  for (const side of [-1, 1]) {
    dot(spot(0.8, side * 0.56, -0.3), 0.034, 0.02, pen.colour("#e59c92", 0.1).replace(")", " / 0.35)"));
    if (blink) {
      const lid = [-0.09, 0, 0.09].map((aside) => spot(0.92, side * 0.36 + aside, aside ? 0.02 : -0.03));
      if (lid.every(({ seen }) => seen)) pen.line(lid.map(({ point }) => point), ink, 1.5);
    } else {
      dot(spot(0.92, side * 0.36, 0.02), 0.021, 0.03, ink);
      dot(spot(0.92, side * 0.36 - 0.03, 0.06), 0.007, 0.008, pen.colour("#ffffff", 1));
    }
    const brow = [[0.24, 0.35], [0.38, 0.37], [0.52, 0.29]].map(([s, up]) => spot(0.9, side * s, up));
    if (brow.every(({ seen }) => seen)) pen.line(brow.map(({ point }) => point), pen.colour(look.hair, -0.3), 1.5);
  }
  dot(spot(0.98, 0, -0.14, 1.03), 0.018, 0.015, pen.colour(look.skin, -0.55));
  const mouth = [-0.15, 0, 0.15].map((s) => spot(0.9, s, -0.4 - (s ? 0 : 0.05)));
  if (mouth.every(({ seen }) => seen)) pen.line(mouth.map(({ point }) => point), pen.colour("#7a3f3c"), 1.4);
  if (look.extra === "glasses") glasses(pen, spot);
}

function glasses(pen, spot) {
  const rim = pen.colour("#2a3338");
  // Von einem Glas auf der abgewandten Seite des Kopfes ist nichts zu sehen.
  const sides = [-1, 1].filter((side) => spot(0.92, side * 0.37, 0.02, 1.04).seen);
  for (const side of sides) {
    const ring = circle(0, 0, 0.2).map(([a, b]) => spot(0.92, side * 0.37 + a, 0.02 + b, 1.04));
    pen.face(ring.map(({ point }) => point), "rgb(255 255 255 / 0.22)");
    pen.line([...ring, ring[0]].map(({ point }) => point), rim, 1.4);
  }
  if (sides.length === 2) pen.line([-0.17, 0.17].map((s) => spot(0.98, s, 0.05, 1.05).point), rim, 1.4);
}
