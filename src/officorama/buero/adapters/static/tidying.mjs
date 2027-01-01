// „Aufräumen“ in der Mediathek (Spec 3.11) als Sätze: was gefunden ist, warum, und was die Leitung dazu liest. Reine Logik.

import { fileSize, LONGEST } from "./steering.mjs";
import { numberFor, text, textFor } from "./texts.mjs";

const KINDS = [
  { id: "unbenutzt", title: "tidying.unused", hint: "tidying.unused_hint", order: "tidying.order_unused" },
  { id: "doppelt", title: "tidying.twice", hint: "tidying.twice_hint", order: "tidying.order_twice" },
  { id: "gross", title: "tidying.large", hint: "tidying.large_hint", order: "tidying.order_large" },
  { id: "unvollstaendig", title: "tidying.incomplete", hint: "tidying.incomplete_hint", order: "tidying.order_incomplete" },
  { id: "ohne_herkunft", title: "tidying.uncredited", hint: "tidying.uncredited_hint", order: "tidying.order_uncredited" },
];
/** So viele Dateien nennt eine Zeile, die übrigen zählt sie nur. */
const FILES_SHOWN = 3;
/** So viel Platz bleibt in der Nachricht frei, falls der Nutzer etwas dazuschreibt. */
const SPARE = 1000;
const SHEET = "aufraeumen.md"; // kein Text: So heißt die Datei am Anhang.

/** @typedef {{id: string, art: string, name: string, eintrag: string | null, dateien: string[], gleich: string[][], groesse: number, ueblich: number | null, fehlt: string[], genannt_in: string[], in_ordnung: boolean}} Finding */

/** Was gefunden ist, je Art, ohne was in Ordnung ist. Arten ohne Fund fehlen. @param {{befunde: Finding[]}} answer */
export function sections({ befunde }) {
  return KINDS.map(({ id, title, hint }) => ({ id, title: text(title), hint: text(hint), findings: befunde.filter(({ art, in_ordnung }) => art === id && !in_ordnung) })).filter(({ findings }) => findings.length);
}

export const settled = ({ befunde }) => befunde.filter(({ in_ordnung }) => in_ordnung);
export const kindName = ({ art }) => text(KINDS.find(({ id }) => id === art).title);

/** „a.png, b.png und 3 weitere“ */
function some(paths, most, quote = (path) => path) {
  const names = paths.slice(0, most).map(quote).join(", ");
  return paths.length > most ? text("tidying.and_more", { names, count: paths.length - most }) : names;
}

/** Was an diesem Fund auffällt, in einem Satz; leer, wenn es schon in der Überschrift steht. @param {Finding} finding */
export function reason({ art, groesse, ueblich, gleich, fehlt, genannt_in }) {
  if (art === "unbenutzt" || art === "ohne_herkunft") return fileSize(groesse);
  if (art === "doppelt") return text("tidying.spare", { count: gleich.flat().length - gleich.length, size: fileSize(groesse) });
  if (art === "gross") return text("tidying.usual", { size: fileSize(groesse), usual: fileSize(ueblich) });
  const lost = some(fehlt, FILES_SHOWN);
  return genannt_in.length ? text("tidying.lost_named", { names: lost, by: some(genannt_in, FILES_SHOWN) }) : text("tidying.lost", { names: lost });
}

/** Welche Dateien es sind. Bei Fehlendem steht das Wichtige schon im Satz. @param {Finding} finding */
export const files = ({ dateien }) => some(dateien, FILES_SHOWN);

/** „Es fehlt etwas“, „ohne Code“ oder „nichts gefunden“, was davon zutrifft. */
export function remarks(answer) {
  const nothing = !sections(answer).length;
  return [answer.code ? "" : text("tidying.no_code"), answer.vollstaendig ? "" : text("tidying.not_everything"), nothing ? text("tidying.nothing") : ""].filter(Boolean).join(" ");
}

const quoted = (path) => `\`${path}\``;

/** Was die Leitung dazu liest: alle Dateien, denn sie muss sie finden. Bei Doppeltem je Inhalt eine Zeile, denn aus jeder bleibt eine Datei. */
function line({ art, groesse, ueblich, dateien, gleich, fehlt, genannt_in }, say) {
  if (art === "doppelt") return gleich.map((same) => `- ${same.map(quoted).join(", ")}`).join("\n");
  const all = dateien.map(quoted).join(", ");
  if (art === "gross") return `- ${all}: ${say("tidying.usual", { size: fileSize(groesse, say), usual: fileSize(ueblich, say) })}`;
  if (art !== "unvollstaendig") return `- ${all}`;
  const lost = fehlt.map(quoted).join(", ");
  return `- ${genannt_in.length ? say("tidying.lost_named", { names: lost, by: genannt_in.map(quoted).join(", ") }) : say("tidying.lost", { names: lost })}`;
}

/**
 * „Aufräumen lassen“: eine Nachricht an die Leitung. Ist die Liste dafür zu lang, hängt sie als Datei daran.
 * @param {{befunde: Finding[]}} answer
 * @param {Set<string>} chosen Kennungen
 * @param {{sprache: "de" | "en"}} office in seiner Sprache liest die Leitung sie
 * @returns {{words: string, sheet: {name: string, content: string} | null} | null} `null`, wenn nichts gewählt ist
 */
export function order(answer, chosen, office) {
  const say = (key, values) => textFor(office, key, values);
  const wanted = sections(answer).map((section) => ({ ...section, findings: section.findings.filter(({ id }) => chosen.has(id)) })).filter(({ findings }) => findings.length);
  if (!wanted.length) return null;
  const heading = ({ id }) => say(KINDS.find((kind) => kind.id === id).order);
  const list = wanted.map((section) => [heading(section), ...section.findings.map((finding) => line(finding, say))].join("\n")).join("\n\n");
  const whole = [say("tidying.order"), list, say("tidying.order_check")].join("\n\n");
  if (whole.length <= LONGEST - SPARE) return { words: whole, sheet: null };
  const titled = ({ id }) => say(KINDS.find((kind) => kind.id === id).title);
  const short = wanted.map((section) => `- ${titled(section)}: ${numberFor(office, section.findings.length)}`).join("\n");
  return { words: [say("tidying.order_attached", { file: SHEET }), short, say("tidying.order_check")].join("\n\n"), sheet: { name: SHEET, content: `${list}\n` } };
}
