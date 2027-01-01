// Haltungen: Aus dem, was jemand tut, und der Zeit wird die Stellung aller Gelenke. Reine Rechnung.
// Maße wie in `figure.mjs`: `[f, s, z]` nach vorn, zur Seite, nach oben, gemessen an einer sitzenden Person.

import { fingerprint } from "./colours.mjs";
import { FACING, isGuestPlace, isHelperSeat } from "./floorplan.mjs";
import { IN_HAND, isMopPlace, MOPPING, pailAt, STROKES, WRINGING } from "./mopping.mjs";
import { feetAt, goneAfter, headingAt, LIFT, OUTSIDE, placeOf, pointAt } from "./paths.mjs";

/** So lange gleitet der Körper von einer Haltung in die nächste. */
export const FADE = 0.35;
/** Höhe der Hüfte im Sitzen und im Stehen. */
export const SITTING = 0.5;
export const STANDING = 0.74;
/** Nach so vielen Sekunden ist der Papierstapel beim Zusammenfassen so klein, wie er wird. */
const SORTED = 14;
/** Helfer sind kleiner als das Team, damit man sie nie verwechselt (DESIGN.md). */
export const HELPER_SIZE = 0.8;
/** So oft in der Sekunde ändert sich die Haltung beim Wischen. */
const WIPING = 20;
/** So viele Sekunden nach dem Vorbeugen liegt ein Ergebnis auf dem Tisch. */
export const RESULT_DOWN = 0.8;

const TURN = Math.PI * 2;
const clamp = (value, low, high) => Math.max(low, Math.min(value, high));
const soft = (share) => share * share * (3 - 2 * share);
const mix = (a, b, share) => a + (b - a) * share;
/** 0 bis 1 und zurück zwischen `from` und `to`, sonst 0. */
const swell = (t, from, to) => (t <= from || t >= to ? 0 : Math.sin((Math.PI * (t - from)) / (to - from)));

/** Fester Zufall: dieselbe Person, dieselbe Stelle, derselbe Wert zwischen 0 und 1. */
export function chance(seed, index) {
  let value = Math.imul(seed ^ Math.imul(index + 1, 0x9e3779b1), 0x85ebca6b);
  value = Math.imul(value ^ (value >>> 13), 0xc2b2ae35);
  return ((value ^ (value >>> 16)) >>> 0) / 2 ** 32;
}

/** Ungleichmäßiges Schwanken zwischen -1 und 1, damit nie zwei im Takt sind. */
const drift = (t, seed) => (Math.sin(t * 0.9 + seed) + Math.sin(t * 1.47 + seed * 1.7) + Math.sin(t * 2.31 + seed * 0.6)) / 3;

/**
 * Blinzeln mit zufälligen Pausen: meist zwei bis vier Sekunden, selten über zehn, manchmal doppelt.
 * Wer arbeitet, blinzelt seltener.
 */
export function blinks(t, seed, busy) {
  const slot = Math.floor(t / 2.6);
  if (chance(seed, slot) > (busy ? 0.55 : 0.8)) return false;
  const at = t - slot * 2.6 - 0.2 - chance(seed, slot + 5000) * 1.8;
  const twice = chance(seed, slot + 9000) < 0.15;
  return (at >= 0 && at < 0.13) || (twice && at >= 0.28 && at < 0.4);
}

const LAP = [[0.27, -0.08, 0.6], [0.27, 0.08, 0.6]];
const ON_TABLE = [[0.43, -0.09, 0.79], [0.43, 0.09, 0.79]];

/** Um wie viel sich der Kopf dreht, damit er von `at` aus nach `goal` schaut, so weit ein Hals das kann. */
function toPlace([x, y], [fx, fy], [a, b]) {
  const [dx, dy] = [a - x, b - y];
  return clamp(Math.atan2(fx * dy - fy * dx, fx * dx + fy * dy), -1.2, 1.2);
}

/** Ein Punkt am Boden, so wie ihn jemand an diesem Platz vor und neben sich sieht. */
function ownSpace({ at: [x, y], facing: [fx, fy] }, [a, b]) {
  return [(a - x) * fx + (b - y) * fy, (b - y) * fx - (a - x) * fy];
}

/** Wer beim Putzen steht, hat keinen Tisch vor sich: Kommt jemand von der Seite oder von hinten, dreht sich der ganze Körper mit. */
function facingGuest({ at: [x, y], facing: [fx, fy] }, [a, b]) {
  const [dx, dy] = [a - x, b - y];
  const away = Math.atan2(fx * dy - fy * dx, fx * dx + fy * dy);
  return turned([fx, fy], away - clamp(away, -0.6, 0.6));
}

/** Mit dem Mopp neben dem eigenen Tisch: vom Stuhl weg, sonst verdeckte er ihn. Dort ist immer frei. */
const besideDesk = ([fx]) => (fx > 0 ? FACING.SW : FACING.SE);

/** Um wie viel sich ein Helfer auf seinem Hocker zum Tisch dreht. */
function toTable({ facing: [fx, fy], table }) {
  if (!table) return 0;
  const [dx, dy] = table;
  return Math.atan2(fx * dy - fy * dx, fx * dx + fy * dy);
}

/** Wohin der Kopf sich dreht, damit das Gesicht zum Betrachter schaut. */
function toViewer([fx, fy]) {
  return clamp(Math.atan2((fx - fy) * Math.SQRT1_2, (fx + fy) * Math.SQRT1_2), -1.15, 1.15);
}

/**
 * Je Tätigkeit eine Bewegung. `t` sind Sekunden seit ihrem Beginn, `at` ist der Ort: `desk`, `stool` oder `stand`,
 * `aim` die Drehung des Kopfes zu dem, mit dem man spricht.
 * Was nicht genannt ist, bleibt wie in `still`.
 */
const ACTS = {
  schreibt(t, seed, at) {
    const burst = Math.floor((t + (seed % 7)) / 1.7);
    const pause = chance(seed, burst) < 0.24;
    const rate = 3.6 + chance(seed, burst + 100) * 1.6;
    const [f, z] = at === "stool" ? [0.3, 0.655] : [0.44, 0.785];
    const hit = (hand) => (pause ? 0 : Math.max(0, Math.sin(TURN * (t * rate + hand * 0.5) + Math.sin(t * 5.3 + hand) * 0.9)));
    const reach = pause && at === "desk" ? swell(((t + (seed % 7)) % 1.7) / 1.7, 0.1, 0.95) : 0;
    return {
      lean: 0.1 + 0.02 * drift(t, seed),
      nod: 0.16 + (pause ? -0.14 : 0.03 * Math.sin(t * 7)),
      turn: 0.12 * drift(t * 0.6, seed),
      hands: [
        [f + 0.02 * drift(t * 2, seed), -0.1 + 0.035 * drift(t * 2.6, seed + 2), z + 0.055 * hit(0)],
        [f + 0.03 * reach, 0.11 + 0.035 * drift(t * 2.4, seed + 4) + 0.14 * reach, z + 0.055 * hit(1)],
      ],
      prop: at === "stool" ? { kind: "laptop" } : null,
    };
  },

  liest(t, seed, at) {
    const every = 2.3 + chance(seed, 1) * 0.9;
    const phase = (t + chance(seed, 2) * every) % every;
    const page = clamp((phase - 0.15) / 0.55, 0, 1);
    const turning = phase > 0.15 && phase < 0.7;
    const angle = Math.PI * soft(page);
    const [f, z] = at === "stool" ? [0.3, 0.74] : [0.37, 0.9];
    const hand = turning
      ? [f + 0.02, 0.2 * Math.cos(angle), z + 0.03 + 0.19 * Math.sin(angle)]
      : [f + 0.01, mix(-0.17, 0.22, soft(clamp((phase - 0.7) / 0.35, 0, 1))), z];
    if (phase <= 0.15) hand[1] = 0.22;
    const line = ((phase - 0.7) / (every - 0.55)) * 4;
    return {
      lean: 0.1,
      nod: 0.42,
      turn: turning ? 0 : 0.17 * Math.sin(line * TURN * 0.5),
      hands: [[f + 0.01, -0.22, z], hand],
      prop: { kind: "book", at: [f + 0.02, 0, z + 0.012], page: turning ? angle : null },
    };
  },

  testet(t, seed, at) {
    const steer = drift(t * 2.2, seed);
    const press = (hand) => 0.014 * Math.max(0, Math.sin(t * 17 + hand * 2 + 3 * drift(t * 3, seed + hand)));
    return {
      lean: 0.1 + 0.05 * drift(t * 1.4, seed + 3),
      sway: 0.2 * steer,
      yaw: at === "stand" ? 0.55 : 0,
      turn: (at === "stand" ? -0.45 : 0) + 0.1 * steer,
      nod: -0.02 + 0.05 * drift(t * 1.7, seed),
      hands: [[0.3, -0.075 + 0.05 * steer, 0.83 + press(0) + 0.03 * steer], [0.3, 0.075 + 0.05 * steer, 0.83 + press(1) - 0.03 * steer]],
      feet: at === "stand" ? [[0.02, -0.12, 0.05 * Math.max(0, steer - 0.35)], [0.0, 0.12, 0.05 * Math.max(0, -steer - 0.35)]] : null,
      prop: { kind: "gamepad" },
    };
  },

  rendert(t, seed, at) {
    const weight = Math.sin(t * 0.7 + seed);
    if (at !== "stand") {
      return { lean: 0.12, nod: 0.02, turn: 0.25 * drift(t * 0.5, seed), hands: [[0.38, -0.16, 0.79], [0.24, 0.04, 1.03 + 0.012 * weight]] };
    }
    // Hände in den Hüften, ab und zu zeigt eine auf den Schirm
    const show = soft(clamp(swell(t % 6.5, 3.2, 5.6) * 1.8, 0, 1));
    return {
      lean: -0.03 + 0.05 * show,
      sway: 0.06 * weight,
      yaw: -0.35,
      turn: 0.2 + 0.12 * drift(t * 0.5, seed),
      nod: -0.06 + 0.06 * drift(t * 0.7, seed + 1),
      hands: [[mix(0.04, 0.36, show), mix(-0.19, -0.2, show), mix(0.6, 0.98, show)], [0.04, 0.19, 0.6]],
      elbows: "hips",
      feet: [[0.04, -0.12, 0], [-0.03, 0.12, 0.03 * Math.max(0, Math.sin(t * 8)) * (weight > 0.6 ? 1 : 0)]],
    };
  },

  denkt(t, seed) {
    const rock = Math.sin(t * 1.15 + (seed % 6));
    const lean = -0.36 + 0.05 * rock;
    const behind = lean * 0.75 - 0.13;
    return {
      lean,
      nod: -0.24 + 0.05 * rock,
      turn: 0.3 * drift(t * 0.35, seed),
      hands: [[behind, -0.09, 1.26], [behind, 0.09, 1.26]],
      feet: [[0.44, -0.09, 0.0], [0.42, 0.1, 0.035 * Math.max(0, Math.sin(t * 6.1)) * (chance(seed, Math.floor(t / 3)) < 0.5 ? 1 : 0)]],
      elbows: "out",
    };
  },

  fasst_zusammen(t, seed, at) {
    const every = 1.15;
    const round = Math.floor(t / every);
    const phase = (t % every) / every;
    const [f, z] = at === "stool" ? [0.3, 0.68] : [0.44, 0.78];
    const left = 0.3 - 0.21 * clamp(t / SORTED, 0, 1);
    // Ein Blatt vom hohen Stapel nehmen, ansehen und auf der anderen Seite ablegen oder wegwerfen
    const carry = soft(clamp((phase - 0.1) / 0.5, 0, 1)) - soft(clamp((phase - 0.68) / 0.3, 0, 1));
    const lift = Math.sin(Math.PI * carry) * 0.13;
    const holding = phase > 0.1 && phase < 0.62;
    const hand = [f, mix(-0.29, 0.27, carry), mix(z + left, z + 0.08, carry) + lift];
    return {
      lean: 0.08,
      nod: 0.3,
      turn: mix(0.28, -0.28, 1 - carry) * -1 + 0.1 * chance(seed, round),
      hands: [hand, [f, 0.33 - 0.02 * carry, z + 0.1]],
      prop: { kind: "stacks", at: [f + 0.03, z - 0.03], left, right: 0.05, sheet: holding ? hand : null },
    };
  },

  meldet(t, seed, at, facing) {
    const wave = chance(seed, Math.floor(t / 2.4)) < 0.8 ? swell(t % 2.4, 0.1, 2) : 0;
    const swing = Math.sin(t * 9.5) * wave;
    const up = facing[1] ? 0 : 1;
    const side = up ? 1 : -1;
    const hands = [...(at === "desk" ? ON_TABLE : LAP)];
    hands[up] = [0.04, side * (0.32 + 0.13 * swing), 1.5 + 0.04 * wave];
    return { lean: 0.03, sway: 0.03 * side, nod: -0.1, turn: toViewer(facing) * 0.85, hands, elbows: "up" };
  },

  haelt(t, seed) {
    const breath = Math.sin(t * 0.8 + seed);
    return { lean: -0.32 + 0.012 * breath, nod: 0.1, turn: 0.35, hands: [[0.17, -0.05, 0.68], [0.18, 0.05, 0.7]], feet: [[0.46, -0.05, 0.02], [0.44, 0.07, 0]] };
  },

  ruht(t, seed, at) {
    const glance = chance(seed, Math.floor(t / 9)) < 0.45 ? swell((t % 9) / 9, 0.3, 0.55) : 0;
    const side = chance(seed, Math.floor(t / 9) + 40) < 0.5 ? 1 : -1;
    return { lean: -0.05, nod: 0.02, turn: 0.55 * side * Math.min(1, glance * 1.6), hands: at === "desk" ? ON_TABLE : LAP };
  },

  kaffee(t, seed) {
    const every = 4.6 + chance(seed, 3) * 2.5;
    const phase = (t + chance(seed, 4) * every) % every;
    const sip = soft(clamp(phase / 0.5, 0, 1)) - soft(clamp((phase - 1.3) / 0.5, 0, 1));
    const talk = chance(seed, Math.floor(t / 3.1)) < 0.5 ? swell(t % 3.1, 0.3, 2.4) : 0;
    return {
      lean: 0.02 - 0.07 * sip,
      sway: 0.035 * Math.sin(t * 0.6 + seed),
      nod: 0.05 - 0.2 * sip,
      turn: 0.4 * drift(t * 0.45, seed) * (1 - sip),
      hands: [[0.12 + 0.12 * talk, -0.2 - 0.05 * talk, 0.64 + 0.2 * talk + 0.03 * Math.sin(t * 7) * talk], [mix(0.26, 0.17, sip), mix(0.13, 0.03, sip), mix(0.82, 1.13, sip)]],
      feet: [[0.03, -0.09, 0], [-0.03, 0.1, 0]],
      prop: { kind: "mug" },
    };
  },

  /** Am Tisch von jemandem: Beide Hände erzählen mit, mal die eine, mal die andere, dazwischen kurze Pausen. */
  spricht(t, seed, at, facing, aim) {
    const beat = Math.floor(t / 1.3);
    const pause = chance(seed, beat + 300) < 0.2;
    const lead = chance(seed, beat + 200) < 0.5 ? 0 : 1;
    const stroke = pause ? 0 : swell(t % 1.3, 0.05, 1.25);
    const hand = (index) => {
      const mine = stroke * (index === lead ? 1 : 0.4);
      return [0.2 + 0.14 * mine, (index ? 1 : -1) * (0.13 + 0.09 * mine), 0.7 + 0.22 * mine + 0.02 * Math.sin(t * 8 + index) * mine];
    };
    return {
      lean: 0.06 + 0.03 * stroke,
      sway: 0.03 * Math.sin(t * 0.9 + seed),
      nod: 0.1 + 0.07 * Math.sin(t * 5.2) * (pause ? 0 : 1),
      turn: aim + 0.06 * drift(t, seed),
      hands: [hand(0), hand(1)],
      feet: at === "stand" ? [[0.05, -0.1, 0], [-0.03, 0.1, 0]] : null,
    };
  },

  /** Schaut auf und zu dem, der spricht; ab und zu ein Nicken. */
  hoert_zu(t, seed, at, facing, aim) {
    const nods = chance(seed, Math.floor(t / 2.2) + 60) < 0.7 ? swell(t % 2.2, 0.5, 1.5) : 0;
    return {
      lean: -0.08,
      nod: -0.14 + 0.16 * nods * Math.max(0, Math.sin(t * 9)),
      turn: aim + 0.04 * drift(t * 0.7, seed),
      hands: at === "desk" ? ON_TABLE : LAP,
    };
  },

  /** „Nichts Neues“: kurz den Kopf schütteln, die Hände gehen dabei ein Stück auseinander. */
  verneint(t, seed, at, facing, aim) {
    const share = soft(clamp(swell(t, 0.1, 1.5) * 1.6, 0, 1));
    const open = (side) => [0.27 + 0.03 * share, side * (0.08 + 0.14 * share), 0.6 + 0.12 * share];
    return { lean: 0.02, nod: 0.06 * share, turn: aim + 0.45 * Math.sin(t * 11) * share, hands: [open(-1), open(1)] };
  },

  /** Beugt sich vor und legt einen Zettel auf den Tisch. */
  legt_hin(t) {
    const down = soft(clamp(t / 0.6, 0, 1)) - soft(clamp((t - 0.95) / 0.4, 0, 1));
    const hand = [mix(0.24, 0.42, down), mix(0.12, 0.05, down), mix(0.8, 0.6, down)];
    return {
      lean: 0.05 + 0.3 * down,
      nod: 0.35,
      turn: 0,
      hands: [[0.08, -0.2, 0.6], hand],
      prop: t < 0.8 ? { kind: "note", at: hand } : null,
    };
  },

  /** Sitzt am Tisch und sieht seinem Helfer zu: eine Hand am Kinn, ab und zu ein Nicken. */
  schaut_zu(t, seed, at, facing, aim) {
    const nods = chance(seed, Math.floor(t / 4.2) + 80) < 0.5 ? swell(t % 4.2, 1.2, 2.4) : 0;
    const chin = [0.27, 0.05 + 0.1 * aim, 1.05];
    return {
      lean: 0.16 + 0.02 * drift(t * 0.5, seed),
      nod: 0.2 + 0.1 * nods * Math.max(0, Math.sin(t * 7)),
      turn: aim + 0.08 * drift(t * 0.5, seed),
      hands: [[0.43, -0.12, 0.79], chin],
    };
  },

  /** Ein Helfer liest: Eine Hand schiebt die Seite weiter, der Blick wandert. */
  sichtet(t, seed, at) {
    const every = 1.9 + chance(seed, 5) * 0.8;
    const pull = swell((t + chance(seed, 6) * every) % every, 0.2, 0.9);
    const [f, z] = at === "stool" ? [0.3, 0.645] : [0.44, 0.785];
    return {
      lean: 0.14,
      nod: 0.24 + 0.05 * Math.sin(t * 1.1 + seed),
      turn: 0.14 * Math.sin(t * 2.6),
      hands: [[f - 0.06, -0.15, z], [f + 0.04 - 0.09 * pull, 0.07, z + 0.02 * pull]],
      prop: at === "stool" ? { kind: "laptop" } : null,
    };
  },

  /** Ein Befehl läuft: zurückgelehnt, die Hände ruhen, ein Fuß wippt. */
  wartet_ab(t, seed, at) {
    const tap = 0.04 * Math.max(0, Math.sin(t * 6.4)) * (chance(seed, Math.floor(t / 2.6)) < 0.6 ? 1 : 0);
    const [f, z] = at === "stool" ? [0.24, 0.65] : [0.42, 0.785];
    return {
      lean: -0.06 + 0.02 * drift(t * 0.7, seed),
      nod: 0.2,
      turn: 0.1 * drift(t * 0.6, seed),
      hands: [[f, -0.15, z], [f, 0.15, z]],
      feet: [[0.36, -0.1, 0], [0.38, 0.1, tap]],
      prop: at === "stool" ? { kind: "laptop" } : null,
    };
  },

  /** Ein Helfer denkt nach: eine Hand am Kinn, der Laptop bleibt auf den Knien. */
  gruebelt(t, seed, at) {
    const [f, z] = at === "stool" ? [0.28, 0.645] : [0.43, 0.785];
    const tilt = Math.sin(t * 0.8 + (seed % 6));
    return {
      lean: 0.08,
      sway: 0.03 * tilt,
      nod: 0.02 + 0.07 * tilt,
      turn: 0.3 * drift(t * 0.4, seed),
      hands: [[f, -0.12, z], [0.24, 0.06, 1.06]],
      prop: at === "stool" ? { kind: "laptop" } : null,
    };
  },

  /** Ein Helfer legt sein Ergebnis auf den Tisch: aufschauen, hinüberbeugen, loslassen. */
  bringt(t, seed, at, facing, aim) {
    const down = soft(clamp(t / 0.7, 0, 1)) - soft(clamp((t - 1.05) / 0.45, 0, 1));
    const hand = [mix(0.26, 0.42, down), 0.06, mix(0.8, 0.94, down)];
    return {
      yaw: aim,
      lean: 0.04 + 0.24 * down,
      nod: 0.25,
      hands: [[0.12, -0.18, 0.62], at === "stool" ? hand : [0.5, 0.1, 0.8]],
      prop: t < RESULT_DOWN ? { kind: "result", at: at === "stool" ? hand : [0.5, 0.1, 0.8] } : null,
    };
  },

  /** Abgebrochen oder gescheitert: Laptop zu, unter den Arm, fort. */
  klappt_zu(t, seed, at) {
    const shut = soft(clamp(t / 0.5, 0, 1));
    const [f, z] = at === "stool" ? [0.3, 0.66] : [0.42, 0.8];
    return { lean: 0.1 - 0.06 * shut, nod: 0.34, hands: [[f, -0.14, z + 0.1 * (1 - shut)], [f, 0.14, z + 0.1 * (1 - shut)]], prop: at === "stool" ? { kind: "laptop", shut } : null };
  },

  /** Vor dem schwarzen Brett: beide Hände hoch, den Zettel andrücken, kurz ansehen. */
  haengt_auf(t) {
    const up = soft(clamp(t / 0.5, 0, 1)) - 0.8 * soft(clamp((t - 1.2) / 0.5, 0, 1));
    const press = swell(t, 0.6, 1.1);
    const hand = (side) => [mix(0.2, 0.36, up) + 0.05 * press, side * mix(0.15, 0.2, up), mix(0.62, 1.3, up)];
    return {
      lean: 0.04 + 0.05 * press,
      nod: -0.12 * up,
      turn: -0.25 * soft(clamp((t - 1.1) / 0.4, 0, 1)),
      hands: [hand(-1), hand(1)],
      elbows: "up",
      prop: t < 0.9 ? { kind: "sheet", at: [mix(0.2, 0.36, up) + 0.07, 0, mix(0.62, 1.3, up)] } : null,
    };
  },

  /** Wischt in Zügen vor sich hin und her; danach, wo der Eimer gleich daneben steht, drückt sie den Mopp aus. */
  wischt(t, seed, at, facing, aim, { pail: [pf, ps], wrings }) {
    const round = STROKES + (wrings ? WRINGING : 0);
    const now = t % round;
    const wring = wrings ? soft(clamp((now - STROKES) / 0.5, 0, 1)) - soft(clamp((now - round + 0.4) / 0.4, 0, 1)) : 0;
    // Nach jeder Stelle steht der Mopp wieder in der Mitte: Von dort geht es weiter.
    const width = Math.min(1, now / 0.5, Math.max(0, STROKES - now) / 0.5);
    const swing = Math.sin((TURN * now * 5) / STROKES) * width;
    const press = wring * 0.05 * Math.sin(t * 9);
    const [f, s] = [0.47 + 0.09 * Math.sin((TURN * now * 10) / STROKES) * width, 0.3 * swing];
    const head = [mix(f, pf, wring), mix(s, ps, wring), 0.04 + 0.24 * Math.sin(Math.PI * Math.min(wring, 0.7)) + press];
    const top = [mix(0.2, 0.1 + pf * 0.3, wring), mix(-0.12 + 0.1 * swing, ps * 0.45, wring), 1.14 + press];
    return {
      lean: 0.13 + 0.03 * Math.abs(swing) + 0.08 * wring,
      sway: 0.07 * swing + 0.1 * ps * wring,
      nod: 0.3,
      turn: mix(0.28 * swing, clamp(Math.atan2(ps, pf), -0.9, 0.9), wring),
      hands: [gripped(head, top, 0.9), gripped(head, top, 0.64)],
      feet: [[0.08, -0.12, 0], [-0.06, 0.12, 0]],
      prop: { kind: "mop", head, top },
    };
  },

  /** Hat nichts zu tun: an der Wand, beide Hände auf dem Stiel, der Blick wandert durch den Raum. */
  lehnt(t, seed) {
    const [head, top] = [[0.3, 0.06, 0.04], [0.24, 0, 1.12]];
    return {
      lean: -0.1 + 0.01 * Math.sin(t * 0.8 + seed),
      nod: 0.04,
      turn: 0.5 * drift(t * 0.35, seed),
      hands: [[0.23, -0.03, 0.87], [0.24, 0.03, 0.9]],
      feet: [[0.05, -0.09, 0], [0.17, -0.02, 0]],
      prop: { kind: "mop", head, top },
    };
  },

  /** Angehalten: Der Eimer steht, der Mopp auch, und sie rührt sich nicht. */
  haelt_inne() {
    const [head, top] = [[0.3, -0.2, 0.04], [0.26, -0.2, 1.3]];
    return { nod: 0.08, turn: 0.2, hands: [gripped(head, top, 0.82), [0.05, 0.24, 0.52]], prop: { kind: "mop", head, top } };
  },

  packt(t) {
    const sweep = Math.sin(t * 7);
    return {
      lean: 0.12,
      nod: 0.34,
      turn: 0.2 * sweep,
      hands: [[0.45, -0.2 + 0.1 * sweep, 0.8 + 0.03 * Math.abs(sweep)], [0.45, 0.2 + 0.1 * sweep, 0.8 + 0.03 * Math.abs(sweep)]],
      prop: { kind: "folder", at: [0.45, 0.1 * sweep, 0.79] },
    };
  },
};

/** Wo eine Hand den Stiel hält: `share` ist der Anteil des Wegs vom Kopf des Mopps nach oben. Hände zählen wie im Sitzen. */
function gripped(head, top, share) {
  const [f, s, z] = lerp(head, top, share);
  return [f, s, z - STANDING + SITTING];
}

/** Arbeit im Sinn des Blinzelns: Wer etwas ansieht, blinzelt seltener. */
const RELAXED = new Set(["ruht", "kaffee", "haelt", "denkt", "hoert_zu", "schaut_zu", "gruebelt", "lehnt", "haelt_inne"]);

const SEATED_FEET = [[0.36, -0.1, 0], [0.36, 0.1, 0]];
const STANDING_FEET = [[0, -0.09, 0], [0, 0.09, 0]];

/** Die Haltung einer Tätigkeit an ihrem Ort. `towards` ist der Platz dessen, mit dem jemand spricht. */
function actPose({ act, towards }, t, seed, place) {
  const kind = place.pose === "stand" ? "stand" : place.id.startsWith("besprechung_") || isHelperSeat(place.id) ? "stool" : "desk";
  const usual = MOPPING.has(act) && isGuestPlace(place.id) ? besideDesk(place.facing) : place.facing;
  const facing = towards && isMopPlace(place.id) ? facingGuest(place, placeOf(towards).at) : usual;
  const aim = act === "bringt" ? toTable(place) : towards ? toPlace(place.at, facing, placeOf(towards).at) : 0;
  // Wischen sind ruhige Züge über eine große Fläche: 20 Bilder in der Sekunde reichen dafür und kosten ein Drittel.
  const beat = act === "wischt" ? Math.floor(t * WIPING) / WIPING : t;
  const part = ACTS[act](beat, seed, kind, facing, aim, act === "wischt" ? { pail: ownSpace(place, pailAt(place.id)), wrings: place.wrings } : null);
  const hip = kind === "stand" ? STANDING : SITTING;
  return {
    at: place.at,
    facing: turned(facing, part.yaw ?? 0),
    hip,
    lean: part.lean ?? 0,
    sway: part.sway ?? 0,
    turn: part.turn ?? 0,
    nod: part.nod ?? 0,
    feet: part.feet ?? (kind === "stand" ? STANDING_FEET : SEATED_FEET),
    hands: part.hands.map(([f, s, z]) => [f, s, z + hip - SITTING]),
    elbows: part.elbows ?? "down",
    blink: blinks(beat + (seed % 50), seed, !RELAXED.has(act)),
    prop: part.prop ?? null,
    kind,
  };
}

const turned = ([x, y], angle) => [x * Math.cos(angle) - y * Math.sin(angle), x * Math.sin(angle) + y * Math.cos(angle)];

/** Was jemand beim Gehen trägt und wo die Hände dabei sind; ohne Eintrag schwingt die Hand mit. */
const LOADS = {
  note: () => ({ hands: [null, [0.26, 0.1, STANDING + 0.3]], prop: { kind: "note", at: [0.26, 0.1, STANDING + 0.3 - 0.24] } }),
  gear: () => ({ hands: [[0.2, -0.17, 1.02], [0.04, 0.29, 0.66]], prop: { kind: "gear", head: [-0.36, -0.19, 1.62], top: [0.34, -0.16, 0.82], pail: [0.04, 0.32, 0.33] } }),
  sack: () => ({ hands: [null, [0.14, 0.15, 1.14]], prop: { kind: "sack", at: [-0.27, 0.12, 0.92] } }),
};

/**
 * Die Haltung beim Gehen nach `time` Sekunden auf einer Bahn. `size` ist die Größe der Figur: Wer kleiner gezeichnet wird,
 * setzt die Füße entsprechend weiter, sonst rutschten sie. `carries` ist, was jemand in der Hand trägt.
 */
function walkPose(track, time, seed, size = 1, carries = null) {
  const gone = goneAfter(track, time);
  const at = pointAt(track, gone);
  const facing = headingAt(track, gone);
  const [fx, fy] = facing;
  const feet = feetAt(track, gone).map(({ at: [x, y], lift }) => {
    const [dx, dy] = [x - at[0], y - at[1]];
    return [(dx * fx + dy * fy) / size, (dy * fx - dx * fy) / size, lift];
  });
  // So hoch steht die Hüfte, dass die Beine den Boden gerade erreichen; das ergibt auch das Auf und Ab beim Gehen.
  const spread = Math.max(...feet.map(([f, , lift]) => Math.abs(f) * (1 - lift / LIFT)));
  const pace = clamp((goneAfter(track, time + 0.05) - goneAfter(track, time - 0.05)) / 0.1, 0, 6);
  const quick = clamp((pace - 1.5) / 4, 0, 1);
  const swing = [feet[1][0], feet[0][0]].map((f) => clamp(f, -0.28, 0.28));
  const hands = swing.map((f, hand) => [0.05 + f * (0.75 + 0.2 * quick), (hand ? 1 : -1) * (0.225 - 0.05 * quick), STANDING + 0.02 + 0.13 * quick + 0.06 * Math.abs(f) + (f > 0 ? 0.28 * f : 0)]);
  const load = LOADS[carries]?.();
  if (load) load.hands.forEach((hand, index) => hand && (hands[index] = hand));
  return {
    at,
    facing,
    hip: Math.min(STANDING, 0.08 + Math.sqrt(0.66 ** 2 - spread ** 2)),
    lean: 0.05 * Math.min(1, pace) + 0.13 * quick,
    sway: 0,
    turn: 0,
    nod: -0.02,
    feet,
    hands,
    elbows: "back",
    blink: blinks(time + (seed % 50), seed, true),
    prop: load?.prop ?? null,
    kind: "walk",
  };
}

const lerp = (a, b, share) => (typeof a === "number" ? mix(a, b, share) : a.map((value, index) => lerp(value, b[index], share)));

/** Zwischen zwei Haltungen; gedreht wird auf dem kürzeren Weg. */
export function between(a, b, share) {
  const k = soft(clamp(share, 0, 1));
  const pose = { ...b };
  for (const name of ["at", "hip", "lean", "sway", "turn", "nod", "feet", "hands", ...(a.pivot && b.pivot ? ["pivot"] : [])]) pose[name] = lerp(a[name], b[name], k);
  const [from, to] = [a, b].map(({ facing: [x, y] }) => Math.atan2(y, x));
  const angle = from + (((to - from + Math.PI * 3) % TURN) - Math.PI) * k;
  pose.facing = [Math.cos(angle), Math.sin(angle)];
  if (k < 0.5) Object.assign(pose, { prop: a.prop, elbows: a.elbows });
  return pose;
}

/** Die Haltung einer Person aus `crew.mjs` zur Zeit `now`. */
export function poseOf(member, now) {
  const seed = fingerprint(member.id) % 100_000;
  const pose = plain(member, now, seed);
  if (member.helper) Object.assign(pose, { size: HELPER_SIZE, pivot: pivotOf(pose) });
  pose.bag = member.bag;
  if (!member.before || now - member.since >= member.fade) return pose;
  return between(member.before, pose, (now - member.since) / member.fade);
}

/**
 * Um welchen Punkt des Raums ein Helfer kleiner wird: Er steht auf dem Boden und sitzt mit den Füßen darauf. An einem richtigen
 * Tisch bleiben dagegen seine Hände auf der Platte, dort sitzt er dafür höher auf dem Stuhl.
 */
function pivotOf({ at: [x, y], facing: [fx, fy], kind }) {
  return kind === "desk" ? [x + 0.45 * fx, y + 0.45 * fy, 0.75] : [x, y, 0];
}

function plain(member, now, seed) {
  const size = member.helper ? HELPER_SIZE : 1;
  // Wer kommt, hat den Zettel mit seinem Auftrag in der Hand; wer geht, hat nichts mehr.
  const carries = member.helper && !member.home && member.target !== OUTSIDE ? "note" : member.sack ? "sack" : member.gear === IN_HAND ? "gear" : null;
  if (member.state === "rising") return walkPose(member.track, 0, seed, size, carries);
  if (member.state === "walking") return walkPose(member.track, now - member.starts, seed, size, carries);
  const place = member.place === OUTSIDE ? { ...placeOf(OUTSIDE), facing: FACING.SW } : placeOf(member.place);
  return actPose(member, now - member.began, seed, place);
}
