// Bilder, Filme und Klänge, von denen an Karte und Frage die Rede ist (Spec 3.9): wie sie im Text heißen, wo ihre Kachel steht und was daran auffällt. Reine Logik.

import { isDrawing } from "./media.mjs";
import { text } from "./texts.mjs";

/** @typedef {{id: string, name: string, art: "bild" | "klang" | "film", geaendert: string, geschrieben: string[], neuer: boolean, fehlt: boolean}} Exhibit */

const base = (office, { id }) => `/api/bueros/${encodeURIComponent(office)}/genannt/${encodeURIComponent(id)}`;
/** Ändert sich die Datei, ändert sich die Adresse. Sonst zeigte der Browser weiter das alte Bild. */
const asOf = ({ geaendert }) => `?v=${encodeURIComponent(geaendert)}`;
export const exhibitAddress = (office, exhibit) => `${base(office, exhibit)}${asOf(exhibit)}`;
/** Von SVG gibt es kein Vorschaubild, und es ist selbst klein. */
export const exhibitPreview = (office, exhibit) => (isDrawing(exhibit) ? exhibitAddress(office, exhibit) : `${base(office, exhibit)}/vorschau${asOf(exhibit)}`);

/** Ein Block Code, vom Zaun bis zum Zaun. Ein Befehl darin gilt nur mit seinem ganzen Pfad. */
const FENCED = /(^ {0,3}```[^\n]*\n[\s\S]*?^ {0,3}```[^\n]*$)/m;
/** Ohne den Bindestrich: Ihn zu maskieren, verbietet der Schalter `u` außerhalb einer Zeichenklasse. */
const special = /[\\^$.*+?()[\]{}|/]/g;

/** Derselbe Text, aber statt langer Pfade nur die Namen: Die Datei selbst steht als Kachel darunter. @param {string} words @param {Exhibit[]} [media] */
export function named(words, media = []) {
  const names = new Map(media.flatMap(({ name, geschrieben }) => geschrieben.map((written) => [written, name])));
  if (!words || !names.size) return words;
  try {
    const known = pattern([...names.keys()]);
    return words.split(FENCED).map((part, index) => (index % 2 ? part : part.replace(known, (path) => names.get(path)))).join("");
  } catch {
    // Etwa bei einem Muster, das dem Browser zu lang ist. Ein Text mit langen Pfaden ist besser als eine Tafel, die stehen bleibt.
    return words;
  }
}

/** Der längste zuerst: „art/kran.webp“ steckt auch in „alt/art/kran.webp“. @param {string[]} paths */
function pattern(paths) {
  const known = paths.sort((one, other) => other.length - one.length).map((each) => each.replace(special, "\\$&"));
  return new RegExp(`(?<![\\p{L}\\p{N}_.\\\\/-])(?:${known.join("|")})(?![\\p{L}\\p{N}_])`, "gu");
}

/**
 * Verteilt die Kacheln auf die Texte einer Karte. Jede steht einmal, unter dem ersten Text, der sie nennt, sonst unter dem letzten.
 * @param {Exhibit[]} media @param {string[]} texts @returns {Exhibit[][]}
 */
export function shareOut(media, texts) {
  const shares = texts.map(() => []);
  for (const each of media) {
    const at = texts.findIndex((words) => each.geschrieben.some((written) => words.includes(written)));
    shares.at(at).push(each);
  }
  return shares;
}

/** Was an der Kachel auffällt, sonst leer. @param {Exhibit} exhibit */
export const remarkOn = ({ neuer, fehlt }) => (fehlt ? text("exhibits.gone") : neuer ? text("exhibits.changed") : "");

/** „kran.webp und 2 weitere“ @param {Exhibit[]} media */
export const inShort = ([first, ...more]) => (more.length ? text("exhibits.and_more", { name: first.name, count: more.length }) : first.name);
