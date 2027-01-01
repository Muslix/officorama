// Die Arbeitsregeln aus den Dateien des Teams aufs Board holen (Spec 3.13): was die Ansicht aus der Vorschau des Servers macht und was davon der
// Nutzer will. Reine Logik; wie es aussieht, steht in `panels/bringing.mjs`.

import { audience } from "./ruling.mjs";
import { list, text } from "./texts.mjs";

/** Warum das keine Regel mehr sein muss, je `regelt_buero`. */
const REASONS = {
  rollen: "bringing.by_roles",
  board: "bringing.by_board",
  uebergabe: "bringing.by_handover",
  meeting: "bringing.by_meeting",
  zugleich: "bringing.by_at_once",
  datei: "bringing.by_file",
  offen: "bringing.was_open",
  kommentar: "bringing.was_comment",
  durchgestrichen: "bringing.was_struck",
};

/** @typedef {{on: boolean, words: string, roles: string[]}} Choice was der Nutzer mit einem Absatz will */

/** So schlägt es der Server vor. @returns {Record<string, Choice>} je `id` */
export const begun = ({ absaetze }) => Object.fromEntries(absaetze.map(({ id, text: words, fuer, angehakt }) => [id, { on: angehakt, words, roles: fuer }]));

/** Steht in der Datei inzwischen etwas anderes, bleibt, was der Nutzer an den Absätzen wollte, die es noch gibt. */
export function kept(choices, preview) {
  const fresh = begun(preview);
  return Object.fromEntries(Object.entries(fresh).map(([id, each]) => [id, choices[id] ?? each]));
}

/** @param {Partial<Choice>} change */
export const chosen = (choices, id, change) => ({ ...choices, [id]: { ...choices[id], ...change } });

/** Am Board gilt dasselbe schon, aber nicht für dieselben wie in der Datei. */
const isForOthers = ({ am_board: there, am_board_fuer: board, fuer }) => there && [...board].sort().join("\n") !== [...fuer].sort().join("\n");

const why = (each) => {
  const { regelt_buero: by, am_board: there, gesehen: seen, uebersehen: missed } = each;
  if (isForOthers(each)) return text("bringing.there_for_others", { board: audience(each.am_board_fuer), file: audience(each.fuer) });
  if (there) return text("bringing.there");
  if (by) return text(REASONS[by]);
  if (missed) return text("bringing.missed");
  return seen ? text("bringing.seen") : "";
};

const titleOf = ({ datei, ueberschriften }) => ({ file: datei, title: ueberschriften.join(" › ") });

/**
 * Was in den Dateien steht, unter seinen Überschriften und in ihrer Reihenfolge.
 * @returns {{id: string, file: string, title: string, rows: object[]}[]}
 */
export function groups({ absaetze }, choices) {
  const found = new Map();
  for (const each of absaetze) {
    const place = titleOf(each.stellen[0]);
    const id = JSON.stringify(place);
    if (!found.has(id)) found.set(id, { id, ...place, rows: [] });
    found.get(id).rows.push(rowOf(each, choices[each.id]));
  }
  return [...found.values()];
}

const rowOf = (each, { on, words, roles }) => ({
  id: each.id,
  on: on || each.am_board,
  words,
  roles,
  whom: audience(roles),
  why: why(each),
  there: each.am_board,
});

/** Was dort bliebe, auch für wen es dort gilt, solange der Nutzer das nicht schon einmal sah. Der Nutzer soll es noch einmal gesehen haben, bevor niemand mehr hineinsieht. */
export const staying = ({ absaetze }, choices) =>
  absaetze
    .filter((each) => (each.am_board ? isForOthers(each) && !each.gesehen : !choices[each.id].on))
    .map((each) => ({ id: each.id, words: each.text, why: why(each) || text("bringing.not_wanted") }));

/** Was in `AUFGABEN.md` außer Regeln steht und oben fehlt; leer, wenn nichts. */
export function beside({ ausserdem: more }) {
  if (!more) return "";
  const parts = more.abschnitte.map((title) => text("bringing.section", { title }));
  return text("bringing.beside", { file: more.datei, what: list(more.kopf ? [text("bringing.head"), ...parts] : parts) });
}

/** Was der Server bekommt, in der Reihenfolge der Dateien. */
export const wanted = ({ absaetze }, choices) =>
  absaetze.filter(({ id, am_board: there }) => !there && choices[id].on).map(({ id }) => ({ text: choices[id].words.trim(), fuer: choices[id].roles }));

/** Ein Satz dazu, was gleich geschieht. */
export function counted(preview, choices) {
  const there = preview.absaetze.filter(({ am_board: known }) => known).length;
  const count = text("bringing.counted", { count: wanted(preview, choices).length, all: `${preview.absaetze.length}` });
  return there ? `${count} ${text("bringing.counted_there", { count: there })}` : count;
}

/** Warum es so nicht geht; leer, wenn doch. */
export function obstacle(preview, choices) {
  const rules = wanted(preview, choices);
  if (rules.some(({ text: words }) => !words)) return text("bringing.empty");
  return rules.length > preview.platz ? text("bringing.no_room", { count: rules.length - preview.platz, room: `${preview.platz}` }) : "";
}

/** Was auf dem Knopf steht. */
export function pressWords(preview, choices) {
  const count = wanted(preview, choices).length;
  return count ? text("bringing.go", { count }) : text("bringing.go_none");
}

/** Was der Nutzer nach dem Übernehmen liest. @param {number} count */
export const done = (count) => (count ? text("bringing.done", { count }) : text("bringing.done_none"));

/**
 * Über den Arbeitsregeln: ob eine Datei noch gilt oder dort Neues steht. `null`, wenn nichts zu holen ist.
 * @returns {{words: string, press: string} | null}
 */
export function notice(office) {
  const waiting = office?.regeldateien;
  if (!waiting) return null;
  const files = list(waiting.dateien);
  if (waiting.uebernommen_am) return { words: text("bringing.newer", { count: waiting.neu, files }), press: text("bringing.look") };
  return { words: text("bringing.still_valid", { count: waiting.dateien.length, files }), press: text("bringing.open") };
}

/** Warum die Ansicht nichts zeigen kann; leer, wenn doch. */
export function nothing(office) {
  if (!office) return text("view.no_office");
  return office.regeldateien ? "" : text("bringing.nothing_left");
}
