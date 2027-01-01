// Klänge anhören (Spec 3.11): welche zusammengehören, welcher der nächste ist und wie eine Wellenform aussieht. Reine Logik.

import { number, text } from "./texts.mjs";

/** Diese Vorsilben sagen, wozu ein Klang da ist, und stehen vorn. */
const PURPOSES = { music: "sounds.music", loop: "sounds.loops", ui: "sounds.ui" };
const LAST = "";
/** Namen von Dateien, in jeder Sprache gleich: `kiste_10` nach `kiste_9`, wie beim Server. */
const { compare } = new Intl.Collator("de", { numeric: true });

/** Das erste Wort eines Namens: `mg` bei `mg_fire`, `tank` bei `Tank2 Motor`. */
const stem = (name) => name.toLowerCase().match(/^\p{L}+/u)?.[0] ?? LAST;

/**
 * Wozu die Klänge gehören: Musik, Schleifen, Oberfläche, dann alle mit demselben ersten Wort. Wer allein bliebe, steht mit den anderen am Ende.
 * @param {object[]} all alle Klänge, nicht nur die gefundenen: Sonst zögen sie beim Suchen um
 * @returns {(entry: object) => string}
 */
export function families(all) {
  const count = new Map();
  for (const { name } of all) count.set(stem(name), (count.get(stem(name)) ?? 0) + 1);
  return ({ name }) => (Object.hasOwn(PURPOSES, stem(name)) || count.get(stem(name)) > 1 ? stem(name) : LAST);
}

const PLACES = Object.keys(PURPOSES);
const placeOf = (family) => (family === LAST ? PLACES.length + 1 : PLACES.includes(family) ? PLACES.indexOf(family) : PLACES.length);

/**
 * @param {object[]} entries was zu sehen sein soll
 * @param {object[]} all siehe `families`
 * @param {((one: object, other: object) => number) | undefined} rank ohne ihn nach Namen
 * @returns {{id: string, name: string, entries: object[]}[]}
 */
export function byFamily(entries, all, rank) {
  const familyOf = families(all);
  const found = new Map();
  for (const entry of [...entries].sort(rank ?? ((one, other) => compare(one.name, other.name)))) {
    const family = familyOf(entry);
    if (!found.has(family)) found.set(family, []);
    found.get(family).push(entry);
  }
  const sections = [...found].map(([family, some]) => ({ id: `klang:${family}`, family, name: Object.hasOwn(PURPOSES, family) ? text(PURPOSES[family]) : family || text("sounds.others"), entries: some }));
  sections.sort((one, other) => (rank ? rank(one.entries[0], other.entries[0]) : placeOf(one.family) - placeOf(other.family) || compare(one.family, other.family)));
  return sections.map(({ id, name, entries: some }) => ({ id, name, entries: some }));
}

/** @typedef {{entry: object, file: object}} Track eine Datei und der Eintrag, zu dem sie gehört */

/** Was von einem Eintrag spielt, solange niemand eine Variante wählt: die erste Datei, die hier geht. @param {(file: object) => boolean} plays */
export const trackOf = (entry, plays) => ({ entry, file: entry.dateien.find(plays) ?? entry.dateien[0] });

/**
 * Der Klang, zu dem eine Pfeiltaste führt: rechts und links jede Variante, auf und ab der nächste Eintrag. Am Ende geht es vorn weiter.
 * @param {(file: object) => boolean} plays siehe `trackOf`
 * @returns {Track | null}
 */
export function nextTrack(entries, now, key, plays) {
  const step = key === "ArrowRight" || key === "ArrowDown" ? 1 : -1;
  const tracks = entries.flatMap((entry) => (key === "ArrowUp" || key === "ArrowDown" ? [trackOf(entry, plays)] : entry.dateien.map((file) => ({ entry, file }))));
  if (!tracks.length) return null;
  const same = tracks.findIndex(({ file }) => file.id === now?.file.id);
  const at = same < 0 ? tracks.findIndex(({ entry }) => entry.id === now?.entry.id) : same;
  if (at < 0) return tracks[0];
  return tracks[(at + step + tracks.length) % tracks.length];
}

/** Was auf dem Knopf einer Variante steht: ihre Nummer, sonst der Name der Datei. */
export function variantName({ dateien }, { name, variante }) {
  return variante !== null && dateien.filter((file) => file.variante === variante).length === 1 ? String(variante) : name;
}

/** Je Endung: als was der Browser sie kennt, und wievielmal so groß sie ausgepackt ungefähr ist, falls niemand die Dauer weiß. */
const FORMATS = {
  ogg: ["audio/ogg", 24], opus: ["audio/ogg; codecs=opus", 24], mp3: ["audio/mpeg", 24], m4a: ["audio/mp4", 24], wma: ["audio/x-ms-wma", 24],
  wav: ["audio/wav", 2], flac: ["audio/flac", 4], aif: ["audio/aiff", 2], aiff: ["audio/aiff", 2],
};
/** So viel Speicher darf ein ausgepackter Klang brauchen, in Bytes: gut eine Viertelstunde Musik. */
export const LARGEST = 400_000_000;
/** So viel braucht eine Sekunde: zwei Kanäle, je 48 000 Werte zu 4 Byte. */
const SECOND = 384_000;
/** Bis zu dieser Größe passt ein Klang immer: Auch mit nur 16 kbit/s dauert er keine Viertelstunde. */
const SMALL = 2_000_000;

const suffixOf = (name) => name.toLowerCase().match(/\.(\w+)$/)?.[1] ?? "";

/**
 * Warum der Browser das Format einer Datei nicht abspielt; leer, wenn es geht.
 * @param {(type: string) => string} canPlay `HTMLMediaElement.canPlayType`
 */
export function hindrance({ name }, canPlay) {
  const suffix = suffixOf(name);
  const [type] = FORMATS[suffix] ?? [""];
  return type && canPlay(type) ? "" : text("sounds.unknown_format", { format: suffix });
}

/**
 * Ob ein Klang ausgepackt zu groß ist. Wie groß er wird, sagt seine Dauer, nicht die Datei.
 * @param {() => Promise<number | null>} lasts die Dauer in Sekunden; gefragt wird nur, wenn es darauf ankommt
 */
export async function tooLarge({ name, groesse }, lasts) {
  if (groesse <= SMALL) return false;
  const seconds = await lasts();
  return (seconds ? seconds * SECOND : groesse * FORMATS[suffixOf(name)][1]) > LARGEST;
}

/** Der lauteste Punkt je Abschnitt, von 0 bis 1. @param {Float32Array[]} channels */
export function peaksOf(channels, count) {
  const length = channels[0].length;
  return Array.from({ length: count }, (_, part) => {
    let loudest = 0;
    const from = Math.floor((part * length) / count);
    const to = Math.min(length, Math.max(from + 1, Math.floor(((part + 1) * length) / count)));
    for (const channel of channels) for (let at = from; at < to; at += 1) loudest = Math.max(loudest, Math.abs(channel[at]));
    return Math.min(1, loudest);
  });
}

/** Ein leiser Klang soll auch zu sehen sein, aber nicht so tun, als wäre er laut. */
const LEAST = 0.02;

/** Die Wellenform als Pfad für SVG, 1 breit je Abschnitt und 2 hoch. @param {number[]} peaks */
export function waveform(peaks) {
  const bar = (peak, at) => {
    const high = Math.max(LEAST, peak);
    return `M${at + 0.15} ${(1 - high).toFixed(3)}h.7v${(2 * high).toFixed(3)}h-.7z`;
  };
  return peaks.map(bar).join("");
}

/** Bis zu dieser Länge zählt man in Zehntelsekunden: Ein Klick dauert sonst „0:00“. */
const SHORT = 10;

/** „0,4 / 1,5 s“ oder „0:12 / 3:05“ */
export function played(at, whole) {
  if (whole < SHORT) return text("sounds.seconds", { at: tenths(at), whole: tenths(whole) });
  return text("sounds.minutes", { at: minutes(at), whole: minutes(whole) });
}
const tenths = (seconds) => number(Math.round(seconds * 10) / 10, { minimumFractionDigits: 1 });
const minutes = (seconds) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
