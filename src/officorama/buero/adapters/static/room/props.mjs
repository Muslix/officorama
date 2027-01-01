// Kleine Dinge auf den Tischen, je Ausstattung. An ihnen erkennt man eine Rolle auch bei leerem Stuhl.
// `to(f, q, z)` rechnet in den Raum um: `f` von der Person weg, `q` zur Seite, vom Betrachter weg positiv.

import { circle } from "./pen.mjs";
import { nearness } from "./projection.mjs";

const TOP = 0.752;

export function mug(pen, [x, y], z, hex) {
  pen.loft(x, y, [[z, 0.032], [z + 0.085, 0.037]], hex, { top: "#5b4a42" });
  pen.limb([[x + 0.035, y - 0.02, z + 0.065], [x + 0.06, y - 0.035, z + 0.045], [x + 0.035, y - 0.02, z + 0.02]], 0.008, hex);
}

export function pot(pen, [x, y], z, size, hex = "#e7ebea") {
  pen.loft(x, y, [[z, 0.045 * size], [z + 0.1 * size, 0.062 * size]], hex, { top: "#55483f" });
  const leaves = 9;
  const tips = Array.from({ length: leaves }, (_, i) => {
    const angle = i * 2.4;
    const reach = (0.09 + 0.05 * ((i * 7) % 3)) * size;
    return [x + Math.cos(angle) * reach, y + Math.sin(angle) * reach, z + (0.17 + 0.05 * ((i * 5) % 4)) * size];
  });
  for (const tip of tips.sort((a, b) => nearness(a) - nearness(b))) {
    pen.leaf([x, y, z + 0.1 * size], tip, 0.35, "#5e9a72");
  }
}

function paper(pen, to, [f0, q0, f1, q1], z = TOP, hex = "#fbfbf8") {
  pen.face([to(f0, q0, z), to(f0, q1, z), to(f1, q1, z), to(f1, q0, z)], pen.colour(hex, 0.8));
}

function written(pen, to, [f0, q0, f1, q1], lines) {
  const z = TOP + 0.002;
  paper(pen, to, [f0, q0, f1, q1], z);
  for (let line = 1; line <= lines; line += 1) {
    const f = f0 + ((f1 - f0) * line) / (lines + 1);
    const end = q1 - (q1 - q0) * (line % 3 === 0 ? 0.45 : 0.15);
    pen.line([to(f, q0 + (q1 - q0) * 0.14, z), to(f, end, z)], pen.colour("#8fa3a8"), 0.9);
  }
}

function cupOfPens(pen, to, f, q, colours) {
  const [x, y] = to(f, q);
  colours.forEach((hex, i) => {
    const lean = (i - (colours.length - 1) / 2) * 0.02;
    pen.limb([[x + lean * 0.3, y - lean * 0.3, TOP + 0.05], [x + lean, y - lean, TOP + 0.17 + (i % 2) * 0.02]], 0.007, hex);
  });
  pen.loft(x, y, [[TOP, 0.036], [TOP + 0.09, 0.04]], "#dfe5e5", { top: null });
}

function lens(pen, to, f, q) {
  const [x, y] = to(f, q);
  pen.limb([to(f + 0.07, q - 0.06, TOP + 0.014), to(f + 0.17, q - 0.13, TOP + 0.014)], 0.013, "#46525a");
  pen.prism(circle(x, y, 0.072), TOP, TOP + 0.02, "#46525a");
  pen.prism(circle(x, y, 0.055), TOP + 0.02, TOP + 0.021, "#d9ebee", { edge: 0 });
}

/** Namen wie `ausstattung` in der Schnittstelle. */
const SETS = {
  leitung(pen, to) {
    written(pen, to, [0.62, -0.36, 0.95, -0.12], 5);
    for (let sheet = 0; sheet < 4; sheet += 1) paper(pen, to, [0.72, 0.02 + sheet * 0.006, 1.0, 0.2], TOP + sheet * 0.008);
    cupOfPens(pen, to, 1.0, -0.42, ["#1f7072", "#33414a", "#8fb6b5"]);
  },
  spiel(pen, to) {
    // Ein kleiner Kran als Modell und ein Gamepad
    const [x, y] = to(0.92, -0.3);
    pen.loft(x, y, [[TOP, 0.07], [TOP + 0.025, 0.07]], "#cfd9e3");
    pen.limb([[x, y, TOP + 0.02], [x, y, TOP + 0.34]], 0.013, "#3f74b8");
    pen.limb([to(1.0, -0.42, TOP + 0.33), to(0.8, -0.1, TOP + 0.33)], 0.011, "#3f74b8");
    pen.line([to(0.81, -0.12, TOP + 0.33), to(0.81, -0.12, TOP + 0.17)], pen.colour("#47545c"), 0.9);
    pen.box([...to(0.79, -0.15, TOP + 0.11), ...to(0.84, -0.09, TOP + 0.17)], "#a9bccb", { round: 0.005 });
    const grip = [to(0.68, -0.44, TOP + 0.025), to(0.62, -0.38, TOP + 0.035), to(0.62, -0.32, TOP + 0.035), to(0.68, -0.26, TOP + 0.025)];
    pen.limb(grip, 0.026, "#3a4650");
  },
  grafik(pen, to) {
    // Zeichentablett, Stifte und ein Leuchtturm aus Gips
    pen.box([...to(0.62, -0.42, TOP), ...to(0.92, -0.04, TOP + 0.014)], "#46525a", { round: 0.02 });
    paper(pen, to, [0.65, -0.37, 0.89, -0.09], TOP + 0.016, "#dfe9ec");
    pen.line([to(0.72, -0.3, TOP + 0.018), to(0.8, -0.25, TOP + 0.018), to(0.74, -0.18, TOP + 0.018), to(0.84, -0.13, TOP + 0.018)], pen.colour("#c2668f"), 1.6);
    const [x, y] = to(1.02, -0.46);
    pen.loft(x, y, [[TOP, 0.05], [TOP + 0.2, 0.03]], "#f2f2ee", { top: null });
    pen.loft(x, y, [[TOP + 0.2, 0.042], [TOP + 0.215, 0.042]], "#c2668f");
    pen.loft(x, y, [[TOP + 0.215, 0.022], [TOP + 0.255, 0.022], [TOP + 0.285, 0.003]], "#dfe6e6", { top: null });
    cupOfPens(pen, to, 1.02, 0.08, ["#c2668f", "#3f74b8", "#5fa877", "#7a6cb0", "#33414a"]);
  },
  industrie(pen, to) {
    // Schutzhelm und ein Stück Förderband mit Kisten
    const [x, y] = to(0.82, -0.4);
    pen.loft(x, y, [[TOP, 0.135], [TOP + 0.018, 0.135]], "#eef1ee");
    pen.cap([x, y, TOP + 0.015], 0.112, [0, 0, 1], 1.5, "#f4f6f3");
    pen.box([...to(0.66, -0.14, TOP), ...to(1.02, 0.02, TOP + 0.05)], "#55626a", { round: 0.03 });
    for (const [f, hex] of [[0.7, "#7f8f45"], [0.82, "#a9b37c"], [0.93, "#7f8f45"]]) {
      pen.box([...to(f, -0.1, TOP + 0.05), ...to(f + 0.07, -0.03, TOP + 0.12)], hex, { round: 0.008 });
    }
  },
  performance(pen, to) {
    // Messkurve auf Papier und eine Stoppuhr
    const sheet = [0.6, -0.42, 0.98, -0.06];
    paper(pen, to, sheet);
    const curve = [0.9, 0.86, 0.88, 0.76, 0.8, 0.7, 0.66].map((f, i) => to(f, -0.38 + i * 0.048, TOP + 0.002));
    pen.line([to(0.64, -0.39, TOP + 0.002), to(0.94, -0.39, TOP + 0.002), to(0.94, -0.09, TOP + 0.002)], pen.colour("#8fa3a8"), 0.9);
    pen.line(curve, pen.colour("#7a6cb0"), 1.8);
    const [x, y] = to(1.0, 0.1);
    pen.prism(circle(x, y, 0.06), TOP, TOP + 0.03, "#cfd6da", { top: "#ffffff" });
    pen.line([[x, y, TOP + 0.031], [x - 0.03, y + 0.02, TOP + 0.031]], pen.colour("#33414a"), 1.2);
  },
  tester(pen, to) {
    // Prüfliste mit Haken und eine Lupe
    paper(pen, to, [0.6, -0.4, 1.0, -0.12]);
    for (let row = 0; row < 5; row += 1) {
      const f = 0.65 + row * 0.07;
      pen.line([to(f, -0.3, TOP + 0.002), to(f, -0.16, TOP + 0.002)], pen.colour("#8fa3a8"), 0.9);
      if (row < 3) pen.line([to(f - 0.01, -0.37, TOP + 0.002), to(f + 0.012, -0.355, TOP + 0.002), to(f - 0.022, -0.335, TOP + 0.002)], pen.colour("#4d9166", -0.4), 1.4);
    }
    lens(pen, to, 0.85, 0.06);
  },
  programmierung(pen, to, used) {
    // Ein zweiter, niedriger Schirm mit Code, zum Raum gedreht, und davor eine zweite Tastatur
    pen.box([...to(0.8, -0.34, TOP), ...to(0.92, -0.14, TOP + 0.012)], "#9aa7ac", { round: 0.02 });
    pen.plate(to, 0.845, 0.875, [-0.46, TOP + 0.03, 0.0, TOP + 0.3], 0.02, "#27343c", { edge: "#4a5960" });
    const rows = [[0, 0.5, "#8fd0cd"], [0.12, 0.62, "#c5b8ee"], [0.12, 0.45, "#e6ebeb"], [0.24, 0.8, "#a9cf9f"], [0.12, 0.36, "#8fd0cd"]];
    const { light } = pen;
    if (used) pen.light = 1;
    rows.forEach(([from, end, hex], row) => {
      const z = TOP + 0.262 - row * 0.048;
      pen.line([to(0.877, -0.43 + from * 0.4, z), to(0.877, -0.43 + end * 0.4, z)], hex, 1.5);
    });
    pen.light = light;
    pen.box([...to(0.95, -0.44, TOP), ...to(1.07, -0.08, TOP + 0.016)], "#46525a", { round: 0.02 });
    for (const f of [0.98, 1.01, 1.04]) pen.line([to(f, -0.41, TOP + 0.018), to(f, -0.11, TOP + 0.018)], pen.colour("#a9b8bc"), 1.2);
  },
  gestaltung(pen, to) {
    // Skizzen und ein aufgeklappter Farbfächer
    paper(pen, to, [0.62, -0.46, 0.94, -0.16]);
    paper(pen, to, [0.68, -0.2, 0.98, 0.08], TOP + 0.004);
    const z = TOP + 0.007;
    pen.line([to(0.67, -0.42, z), to(0.67, -0.22, z), to(0.78, -0.22, z), to(0.78, -0.42, z), to(0.67, -0.42, z)], pen.colour("#7f9296"), 1.1);
    for (const f of [0.83, 0.88]) pen.line([to(f, -0.42, z), to(f, -0.24, z)], pen.colour("#8fa3a8"), 0.9);
    pen.line(circle(0, 0, 0.075).map(([a, b]) => to(0.83 + a, -0.06 + b, z)), pen.colour("#c2668f"), 1.4);
    ["#3f74b8", "#5fa3a3", "#5fa877", "#b3bd62", "#c98fb0", "#7a6cb0"].forEach((hex, card) => {
      const angle = -1.25 + card * 0.36;
      const [along, aside] = [[Math.cos(angle), Math.sin(angle)], [-Math.sin(angle), Math.cos(angle)]];
      const at = (far, wide) => to(0.93 + along[0] * far + aside[0] * wide, -0.36 + along[1] * far + aside[1] * wide, TOP + 0.01 + card * 0.004);
      pen.face([at(0, -0.022), at(0.19, -0.034), at(0.19, 0.034), at(0, 0.022)], pen.colour(hex, 0.4));
    });
  },
  texte(pen, to) {
    // Ein Manuskript mit Rotstift, der nicht rot ist, und ein Stapel Bücher
    for (let sheet = 0; sheet < 3; sheet += 1) paper(pen, to, [0.62, -0.13 + sheet * 0.008, 0.98, 0.13 + sheet * 0.008], TOP + sheet * 0.006);
    const z = TOP + 0.014;
    for (let line = 0; line < 6; line += 1) pen.line([to(0.67 + line * 0.05, -0.08, z), to(0.67 + line * 0.05, line % 3 === 2 ? 0.0 : 0.1, z)], pen.colour("#8fa3a8"), 0.9);
    pen.limb([to(0.72, 0.06, z + 0.01), to(0.9, 0.12, z + 0.01)], 0.008, "#7a6cb0");
    [["#5f8f93", 0], ["#b98fa3", 0.025], ["#8aa0b5", -0.012], ["#93a37a", 0.018]].forEach(([hex, shift], book) => {
      const low = TOP + book * 0.045;
      pen.box([...to(0.68 + shift, -0.5 - shift, low), ...to(0.98 + shift, -0.26 - shift, low + 0.042)], hex, { round: 0.012 });
    });
  },
  recherche(pen, to) {
    // Drei Ordner im Stehen, ein Blatt mit Fundstellen und eine Lupe
    written(pen, to, [0.66, -0.22, 0.98, 0.04], 5);
    lens(pen, to, 0.88, 0.1);
    const folders = ["#5f8f93", "#c5b9a7", "#8aa0b5"].map((hex, folder) => [hex, -0.52 + folder * 0.085]);
    folders.sort(([, a], [, b]) => nearness([...to(0.84, a), 0]) - nearness([...to(0.84, b), 0]));
    folders.forEach(([hex, q]) => {
      pen.box([...to(0.7, q, TOP), ...to(0.98, q + 0.075, TOP + 0.3)], hex, { round: 0.01 });
      pen.face([to(0.982, q + 0.018, TOP + 0.13), to(0.982, q + 0.057, TOP + 0.13), to(0.982, q + 0.057, TOP + 0.25), to(0.982, q + 0.018, TOP + 0.25)], pen.colour("#fbfbf8", -0.3));
    });
  },
  reinigung(pen, to) {
    // Sprühflasche, ein gefaltetes Tuch und eine Rolle Papier; Mopp und Eimer stehen davor
    const [x, y] = to(0.94, -0.36);
    pen.loft(x, y, [[TOP, 0.042], [TOP + 0.13, 0.042], [TOP + 0.165, 0.016], [TOP + 0.19, 0.016]], "#8ec3cf", { top: null });
    pen.limb([to(0.97, -0.36, TOP + 0.2), to(0.89, -0.36, TOP + 0.205)], 0.014, "#f4f6f5");
    pen.limb([to(0.92, -0.36, TOP + 0.19), to(0.905, -0.36, TOP + 0.155)], 0.007, "#f4f6f5");
    pen.box([...to(0.64, -0.42, TOP), ...to(0.82, -0.18, TOP + 0.022)], "#e8c46a", { round: 0.02 });
    pen.box([...to(0.65, -0.41, TOP + 0.022), ...to(0.81, -0.2, TOP + 0.042)], "#efd287", { round: 0.02 });
    const [a, b] = to(1.0, -0.12);
    pen.loft(a, b, [[TOP, 0.055], [TOP + 0.16, 0.055]], "#f6f7f4", { top: "#cdbfa8" });
  },
  ton(pen, to) {
    // Mischpult mit Reglern und ein Kopfhörer
    pen.box([...to(0.64, -0.46, TOP), ...to(0.96, -0.06, TOP + 0.045)], "#3a4650", { round: 0.02 });
    const z = TOP + 0.047;
    [0.3, 0.7, 0.5, 0.2, 0.6].forEach((share, slider) => {
      const q = -0.41 + slider * 0.075;
      pen.line([to(0.68, q, z), to(0.84, q, z)], pen.colour("#8d9ba1"), 1);
      const f = 0.69 + share * 0.13;
      pen.box([...to(f, q - 0.018, z), ...to(f + 0.028, q + 0.018, z + 0.016)], "#eef1f0", { round: 0.004 });
      const [x, y] = to(0.91, q);
      pen.prism(circle(x, y, 0.017), z, z + 0.014, ["#8fd0cd", "#c5b8ee"][slider % 2]);
    });
    const ear = (q) => to(0.92, q, TOP + 0.035);
    pen.limb([ear(0.02), to(0.8, 0.0, TOP + 0.03), to(0.72, 0.09, TOP + 0.03), to(0.8, 0.18, TOP + 0.03), ear(0.16)], 0.013, "#5a6b75");
    for (const q of [0.02, 0.16]) pen.ball(ear(q), 0.04, "#2f3a42");
  },
};

function plain(pen, to) {
  pen.box([...to(0.66, -0.36, TOP), ...to(0.94, -0.14, TOP + 0.022)], "#a9b8bc", { round: 0.015 });
}

/**
 * Was die Rolle auf dem Tisch hat; auf einem neutralen liegt nur ein Notizbuch.
 * @param {string | null} outfit
 * @param {boolean} used ob jemand daran sitzt
 */
export function belongings(pen, outfit, to, used) {
  (SETS[outfit] ?? plain)(pen, to, used);
}
