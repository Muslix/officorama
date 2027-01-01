// Welche Rollen ein Büro anbietet und was sie machen (Spec 4 und 8). Reine Logik; wie es aussieht, steht in `panels/roles.mjs`.

import { text, textFor } from "./texts.mjs";

/** Wofür die Rollen da sind, die das Büro kennt, mit ihren Namen in beiden Sprachen. Es gilt, solange am Board nichts dazu steht. */
const DOES = {
  Leitung: "role.does_lead",
  Lead: "role.does_lead",
  Spiel: "role.does_game",
  Game: "role.does_game",
  Grafik: "role.does_art",
  Graphics: "role.does_art",
  Industrie: "role.does_industry",
  Industry: "role.does_industry",
  Performance: "role.does_performance",
  Tester: "role.does_tester",
  Prüfer: "role.does_examiner",
  Examiner: "role.does_examiner",
  Programmierung: "role.does_programming",
  Programming: "role.does_programming",
  Gestaltung: "role.does_design",
  Design: "role.does_design",
  Test: "role.does_test",
  // Die Rollen der fertigen Vorlagen für den ersten Auftrag.
  Ideen: "role.does_ideas",
  Ideas: "role.does_ideas",
  Durchsicht: "role.does_review",
  Review: "role.does_review",
  Auskunft: "role.does_explain",
  Guide: "role.does_explain",
};
/** Rollen, die das Büro außerdem vorschlägt. Es erkennt sie nur am Namen der Sitzung. */
const ALSO = {
  Ton: "role.does_sound",
  Sound: "role.does_sound",
  Recherche: "role.does_research",
  Research: "role.does_research",
  Texte: "role.does_texts",
  Writing: "role.does_texts",
};
/** So viele Zeichen stehen da, der Rest im Tooltip. */
export const LONGEST = 100;

export const sameRole = (a, b) => a.localeCompare(b, "de", { sensitivity: "accent" }) === 0;
/** Ob das Büro die Rolle kennt, auch ohne Team-Dateien. */
export const isBuiltIn = (role) => Object.keys(DOES).some((known) => sameRole(known, role));
const sentenceOf = (role) => Object.entries({ ...DOES, ...ALSO }).find(([known]) => sameRole(known, role))?.[1];
/** Was jemand mit dieser Rolle üblicherweise macht, in der Sprache der Oberfläche; leer, wenn das Büro es nicht weiß. */
export const builtIn = (role) => (sentenceOf(role) ? text(sentenceOf(role)) : "");
/** Dieselbe Regel wie im Server (`is_lead` in `shared/roles.py`): beide Namen, in jeder Schreibweise. @param {string | null} role */
export const isLead = (role) => ["Leitung", "Lead"].some((name) => sameRole(name, role ?? "")); // kein Text: So heißt die Rolle in den Team-Dateien.
/** Wie `is_examiner` im Server. Er bekommt nie eine Karte (Spec 8). @param {string | null} role */
export const isExaminer = (role) => ["Prüfer", "Examiner"].some((name) => sameRole(name, role ?? "")); // kein Text: So heißt die Rolle in den Team-Dateien.
/** Wie die Leitung in diesem Büro heißt, auch wenn es keine hat. */
export const leadOf = ({ rollen, sprache }) => rollen.find(({ name }) => isLead(name))?.name ?? (sprache === "en" ? "Lead" : "Leitung"); // kein Text: So heißt die Rolle in den Team-Dateien.

/** Derselbe Satz in der Sprache dieses Büros, wie er ans Board kommt. */
export const usual = (office, role) => (sentenceOf(role) ? textFor(office, sentenceOf(role)) : "");

/** Endet an einem Wort, wenn dafür nicht zu viel wegfällt. */
export function shortened(words) {
  if (words.length <= LONGEST) return words;
  const start = words.slice(0, LONGEST - 1);
  const space = start.lastIndexOf(" ");
  return `${(space > LONGEST / 2 ? start.slice(0, space) : start).replace(/[\s,;:–-]+$/, "")}…`;
}

/** Ein Satz, wie er dasteht; `whole` ist der ganze, wenn etwas fehlt. */
const line = (words) => ({ does: shortened(words), whole: words.length > LONGEST ? words : "" });

/** Die Rollen eines Büros zur Auswahl, jede mit einem Satz, was sie macht. */
export const choices = ({ rollen }) =>
  rollen.map(({ name, aufgabe, tisch }) => ({ id: name, name, desk: tisch, ...line(aufgabe ?? (builtIn(name) || text("role.does_unknown"))) }));

/** Was jemand mit dieser Rolle hier macht; leer, wenn es nirgends steht. */
export const purpose = ({ rollen }, role) => line((role && (rollen.find(({ name }) => sameRole(name, role))?.aufgabe ?? builtIn(role))) || "");

/** Die gewünschte Rolle, wenn es sie hier gibt, sonst die erste. */
export const nearest = ({ rollen }, wanted) => (rollen.find(({ name }) => name === wanted) ?? rollen[0]).name;
