// Filme und bewegte Bilder (Spec 3.11): wo sie stehen und was ein Schritt ist. Reine Logik.

import { text } from "./texts.mjs";

/** Ob es sich lohnt, die Datei auszupacken: Ein GIF oder WebP kann sich bewegen. PNG gibt es zu viele, da muss der Server den Eintrag für einen Film halten. */
export const mayMove = ({ name }, { art }) => /\.(gif|webp)$/i.test(name) || (art === "film" && /\.png$/i.test(name));

/** „0:03,4“ */
export function clock(seconds) {
  const tenths = Math.floor(Math.max(0, seconds) * 10 + 1e-6);
  return text("film.clock", { minutes: Math.floor(tenths / 600), seconds: String(Math.floor(tenths / 10) % 60).padStart(2, "0"), tenths: tenths % 10 });
}

/** So lang ist ein Bild in den üblichen Filmen, in Sekunden, das kürzeste zuerst. */
export const USUAL = [120, 60, 50, 30, 25, 24, 15, 12, 10, 5, 2].map((each) => 1 / each);

/**
 * Wohin ein Schritt führt: in die Mitte des nächsten Bildes, denn genau auf der Grenze zeigt der Browser mal das eine und mal das andere. Am Ende geht es vorn weiter.
 * @param {number} at in Sekunden @param {number} by so viele Bilder, auch mehr, als er hat @param {number} frame so lang ist ein Bild @param {number} whole so lang ist der Film
 */
export function stepped(at, by, frame, whole) {
  const count = Math.max(1, Math.round(whole / frame));
  const next = (((Math.floor(at / frame + 0.01) + by) % count) + count) % count;
  return Math.min((next + 0.5) * frame, whole);
}

/** Wie lange ein Bild steht. Fast keine Zeit heißt bei einem GIF: Niemand hat eine gesetzt, und jeder Browser nimmt eine Zehntelsekunde. @param {number | null} microseconds */
export const stands = (microseconds) => (microseconds > 10_000 ? microseconds / 1e6 : 0.1);

/** Weiter dürfen zwei Filme nicht auseinander sein, in Sekunden: laufend und angehalten. */
const APART = { true: 0.12, false: 0.005 };

/**
 * Was der Film von früher tun muss, damit er dieselbe Stelle zeigt. Ist er kürzer, wartet er am Ende.
 * @param {{at: number, playing: boolean}} now @param {{at: number, length: number}} before
 * @returns {{playing: boolean, seek: number | null}}
 */
export function alongside(now, before) {
  const over = now.at >= before.length;
  const at = Math.min(now.at, before.length);
  const playing = now.playing && !over;
  return { playing, seek: Math.abs(before.at - at) > APART[playing] ? at : null };
}
