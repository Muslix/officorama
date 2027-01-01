// Vorher und nachher (Spec 3.11): welche Fassungen zur Wahl stehen und wie zwei übereinander liegen. Reine Logik.

import { madeBy } from "./media.mjs";
import { text } from "./texts.mjs";

export const MODES = ["neben", "schieber"];

/** @typedef {{id: string, branch: string | null, datei: string, titel: string, zeit: string, person: string | null, rolle: string | null}} Version */

export const keyOf = ({ id, branch }) => `${branch ?? ""}:${id}`;

/** Frühere und neuere, jede Gruppe mit ihren Zeilen; leere fehlen. @param {Version[]} versions */
export function choices(versions, office, now) {
  const row = (version) => ({ id: keyOf(version), words: version.branch ? text("comparing.in_branch", { branch: version.branch, made: madeBy(office, version, now) }) : madeBy(office, version, now) });
  return [
    { id: "frueher", name: text("comparing.earlier"), rows: versions.filter(({ branch }) => !branch).map(row) },
    { id: "branches", name: text("comparing.branches"), rows: versions.filter(({ branch }) => branch).map(row) },
  ].filter(({ rows }) => rows.length);
}

/** „Im Branch ‚rot‘ gibt es eine neuere Fassung.“; leer, wenn keiner eine hat. */
export function newer(versions) {
  const names = versions.filter(({ branch }) => branch).map(({ branch }) => branch);
  return names.length ? text("comparing.newer", { count: names.length, names: names.join(", ") }) : "";
}

/** So viel dürfen die Seitenverhältnisse auseinander sein, und es ist noch dasselbe Bild. */
const ALIKE = 0.02;

/**
 * Wie groß die andere Fassung neben der jetzigen ist, in deren Pixeln. Ist sie nur größer oder kleiner gerendert, liegt sie genau darüber, sonst bleibt Pixel auf Pixel.
 * @param {[number, number]} other @param {[number, number]} now @returns {[number, number]}
 */
export function boxOf(other, now) {
  const [one, two] = [other, now].map(([width, height]) => width / height);
  return Math.abs(one / two - 1) <= ALIKE ? now : other;
}

/** Was von der oberen Fassung zu sehen ist, wenn der Schieber bei `percent` steht: links davon das Ältere. @param {boolean} newer oben liegt die neuere */
export const cut = (percent, newer) => (newer ? `inset(0 0 0 ${percent}%)` : `inset(0 ${100 - percent}% 0 0)`);

/** Wo der Schieber steht, wenn die Maus dort ist. */
export const slid = (x, { left, width }) => Math.round(Math.min(100, Math.max(0, ((x - left) / width) * 100)));
