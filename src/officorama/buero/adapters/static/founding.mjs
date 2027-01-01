// „Team einrichten“ (Spec 10): wann das Büro es anbietet, welche Rollen gewählt sind und was danach dasteht. Reine
// Logik; wie es aussieht, steht in `panels/founding.mjs`.

import { isBuiltIn, sameRole, usual } from "./roles.mjs";
import { list, text, textFor } from "./texts.mjs";

/** Warum es hier nichts einzurichten gibt, als Satz; leer, wenn es geht. */
export function obstacle(office) {
  if (!office) return text("view.no_office");
  if (!office.gefunden) return text("founding.no_folder");
  return office.team ? text("founding.already") : "";
}

/** Ob das Büro es anbietet. Solange es noch nie nachgesehen hat, weiß es nicht, ob es schon ein Team gibt. */
export function offers({ quellen }, office) {
  const source = quellen.find(({ name }) => name === "Team");
  return !obstacle(office) && Boolean(source?.ok || source?.zuletzt);
}

/** Dieselben Grenzen zieht der Server. */
export const LONGEST_ROLE = 40;
export const LONGEST_TASK = 200;

const KINDS = {
  spiel: "founding.kind_game",
  programm: "founding.kind_software",
  texte: "founding.kind_texts",
  unklar: "founding.kind_unclear",
};
export const kindName = (art) => text(KINDS[art]);

/** Was auf dem Tisch einer eigenen Rolle stehen kann, Namen wie `ausstattung` in der Schnittstelle. */
const OUTFITS = {
  programmierung: "outfit.programming",
  gestaltung: "outfit.design",
  texte: "outfit.texts",
  recherche: "outfit.research",
  ton: "outfit.sound",
  reinigung: "outfit.cleaning",
  tester: "outfit.tester",
  spiel: "outfit.game",
  grafik: "outfit.art",
  industrie: "outfit.industry",
  performance: "outfit.performance",
  leitung: "outfit.lead",
};
/** Was eine Rolle, die das Büro kennt, selbst mitbringt, unter ihren Namen in beiden Sprachen; leer: nichts. */
const USUAL_OUTFITS = {
  Leitung: "leitung",
  Lead: "leitung",
  Spiel: "spiel",
  Game: "spiel",
  Grafik: "grafik",
  Graphics: "grafik",
  Industrie: "industrie",
  Industry: "industrie",
  Performance: "performance",
  Tester: "tester",
  Programmierung: "programmierung",
  Programming: "programmierung",
  Gestaltung: "gestaltung",
  Design: "gestaltung",
  Test: "tester",
  Texte: "texte",
  Writing: "texte",
  Recherche: "recherche",
  Research: "recherche",
  Ton: "ton",
  Sound: "ton",
  Prüfer: "",
  Examiner: "",
};
/** Wer so heißt, bekommt Mopp und Eimer vorgeschlagen; ändern lässt es sich trotzdem. */
const CLEANERS = ["Putzkraft", "Reinigung", "Hausmeister", "Cleaner"];
/** Zur Auswahl; ohne Namen ist es der neutrale Tisch. */
export const outfits = () => [{ id: "", name: text("outfit.none") }, ...Object.entries(OUTFITS).map(([id, key]) => ({ id, name: text(key) }))];

/**
 * Was gewählt ist: der Vorschlag und darüber, was der Nutzer selbst geändert hat.
 * @typedef {{art: string | null, rollen: string[], zu_zweit: string[]}} Kind
 * @typedef {{name: string, own: boolean, tick: boolean | null, task: string | null, outfit: string | null}} Row `null` heißt: wie vorgeschlagen
 * @typedef {{sprache: "de" | "en", kind: Kind, picked: boolean, two: boolean, rows: Row[], rules: Record<string, {on?: boolean, words?: string}>}} Choice `sprache`: die des Büros; `picked`: Die Art hat der Nutzer bestimmt; `rules`: was er an den vorgeschlagenen Regeln änderte
 * @typedef {{text: string, fuer: string[]}} Rule wie in der Schnittstelle
 */
/** @type {Choice} */
export const NOTHING_YET = { sprache: "de", kind: { art: null, rollen: [], zu_zweit: [] }, picked: false, two: false, rows: [], rules: {} };

const fresh = (name) => ({ name, own: false, tick: null, task: null, outfit: null });
const changed = ({ own, tick, task }) => own || tick !== null || task !== null;

function ofKind(choice, kind) {
  const mine = choice.rows.filter(changed);
  const others = mine.filter(({ name }) => !kind.rollen.some((role) => sameRole(role, name)));
  return { ...choice, kind, rows: [...kind.rollen.map((role) => mine.find(({ name }) => sameRole(name, role)) ?? fresh(role)), ...others] };
}
/** Der Vorschlag des Servers. Beim zweiten Öffnen kann er anders sein; was der Nutzer geändert hat, bleibt. */
export function renewed(choice, { art, arten }) {
  const wanted = choice.picked ? choice.kind.art : art;
  return ofKind(choice, arten.find((kind) => kind.art === wanted) ?? NOTHING_YET.kind);
}
/** Der Nutzer stellt die Art um. */
export const picked = (choice, { arten }, art) => renewed({ ...choice, picked: true, kind: { ...choice.kind, art } }, { art, arten });
/** Zu zweit anfangen oder doch mit allen: Die Häkchen folgen wieder dem Vorschlag, die Sätze bleiben. */
export const inTwo = (choice, two) => ofKind({ ...choice, two, rows: choice.rows.map((row) => ({ ...row, tick: null })) }, choice.kind);

export const isChosen = ({ kind, two }, { name, tick }) => tick ?? (!two || kind.zu_zweit.includes(name));
/** Was im Feld neben einer Rolle steht. */
export const taskOf = (choice, { name, task }) => task ?? usual(choice, name);

const withRow = (choice, name, change) => ({ ...choice, rows: choice.rows.map((row) => (sameRole(row.name, name) ? { ...row, ...change } : row)) });
export const ticked = (choice, name, tick) => withRow(choice, name, { tick });
export const described = (choice, name, task) => withRow(choice, name, { task: task === usual(choice, name) ? null : task });
export const furnished = (choice, name, outfit) => withRow(choice, name, { outfit: outfit || null });
/** Was auf dem Tisch einer Rolle steht, die das Büro kennt; `null` bei einer eigenen, die sucht es sich aus. */
export function usualOutfit(role) {
  const known = Object.keys(USUAL_OUTFITS).find((name) => sameRole(name, role));
  return known ? USUAL_OUTFITS[known] : null;
}
/** Womit die Auswahl bei einer eigenen Rolle beginnt; `null`: mit dem neutralen Tisch. */
export const suggestedOutfit = (role) => (CLEANERS.some((name) => sameRole(name, role)) ? "reinigung" : null);
export const canChooseOutfit = ({ name }) => usualOutfit(name) === null;
/** Was sich das Büro vor dem Anlegen merkt. */
export const chosenOutfits = (choice) =>
  choice.rows.filter((row) => isChosen(choice, row) && canChooseOutfit(row)).map(({ name, outfit }) => ({ name, outfit }));
/** Nimmt eine Rolle dazu. Steht sie schon da, wird sie nur angehakt und bekommt den neuen Satz. */
export function withRole(choice, typed, said) {
  const name = typed.trim().replace(/\s+/g, " ");
  const task = said.trim();
  if (choice.rows.some((row) => sameRole(row.name, name))) return withRow(choice, name, { tick: true, ...(task && { task }) });
  return { ...choice, rows: [...choice.rows, { name, own: true, tick: true, task: task || null, outfit: suggestedOutfit(name) }] };
}

/** Das Team, wie es der Server bekommt. Ein geleertes Feld heißt: der übliche Satz, wenn es einen gibt. */
export const crew = (choice) =>
  choice.rows.filter((row) => isChosen(choice, row)).map((row) => ({ name: row.name, aufgabe: taskOf(choice, row).trim() || usual(choice, row.name) }));

/** Warum genau diese Rollen dastehen. */
export function reason({ art, weil, leer }, { kind, picked: byHand }) {
  if (byHand) return text("founding.because_you");
  if (art === "spiel") return text("founding.because_game", { path: weil });
  if (art === "programm") return text("founding.because_software", { path: weil });
  if (art === "texte") return text("founding.because_texts");
  if (!kind.art) return "";
  return leer ? text("founding.because_empty") : text("founding.because_unclear");
}

/** Die Regeln zum Anfangen, wie der Nutzer sie gerade will. Was er änderte, bleibt, solange sie vorgeschlagen sind. */
export const rules = (choice, offered) =>
  offered.map(({ text: words, fuer }) => ({ id: words, on: true, words, whom: fuer.length ? text("founding.rule_for", { roles: list(fuer) }) : "", fuer, ...choice.rules[words] }));
export const ruled = (choice, id, change) => ({ ...choice, rules: { ...choice.rules, [id]: { ...choice.rules[id], ...change } } });
/** Was davon ans Board kommt. @returns {Rule[]} */
export const wantedRules = (choice, offered) =>
  rules(choice, offered).filter(({ on, words }) => on && words.trim()).map(({ words, fuer }) => ({ text: words.trim(), fuer }));

/** Womit der Nutzer die erste Sitzung beginnt, und was er mit Rollen tut, die das Büro nicht am ersten Satz erkennt. */
export function nextSteps(choice) {
  const team = crew(choice).map(({ name }) => name);
  const unknown = team.filter((name) => !isBuiltIn(name)).map((name) => text("founding.quoted", { name }));
  const first = team.find((name) => isBuiltIn(name)) ?? team[0];
  return {
    greeting: textFor(choice, "founding.greeting", { role: first }), // Nur so erkennt das Büro sie.
    unknown: unknown.length ? text("founding.unknown", { names: list(unknown) }) : "",
  };
}
