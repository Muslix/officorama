// Was jemandem auffiel (Spec 3.9, ADR 0057): welche Beiträge die Ansicht zeigt, was aus jedem wurde und wer Neues in den
// Kasten steckt. Reine Logik; wie es aussieht, steht in `panels/observations.mjs`.

import { isYou, nameOf } from "./kanban.mjs";
import { list, text } from "./texts.mjs";

const WAYS = { jetzt: "observed.now", technik: "knowledge.technique", stolperfalle: "knowledge.pitfall", ablauf: "observed.workflow" };
export const WAY_IDS = Object.keys(WAYS);
export const wayName = (way) => text(WAYS[way]);
/** So lang darf ein Beitrag sein, wie am Server. */
export const LONGEST = 300;

export const isOpen = ({ ausgang }) => ausgang === "wartet" || ausgang === "vorgemerkt";

/** Das Neueste zuerst, und was offen ist, vor allem anderen. @param {boolean} all auch, was schon verteilt oder geschlossen ist */
export const shownOf = (observations, all) =>
  observations.filter((each) => all || isOpen(each)).toSorted((a, b) => Number(isOpen(b)) - Number(isOpen(a)) || b.nummer - a.nummer);

/** Beim Nutzer „Du“, sonst die Rolle: Sie bleibt, auch wenn die Sitzung wechselt. */
const roleOf = (actor) => (isYou(actor.id) ? nameOf(actor) : actor.rolle ?? actor.name);
const together = (actors) => list([...new Set(actors.map(roleOf))]);

/** Wem dasselbe auch auffiel, je mit seinen Worten: „Auch Industrie“. */
export const voicesOf = ({ auch }) => auch.map(({ wer, text: words, beleg }) => [text("observed.also", { who: roleOf(wer) }), [words, beleg].filter(Boolean).join(" · ")]);

/** Welchen Rollen ein Eintrag im Wissen unabhängig von seinem Verfasser auch auffiel; leer, wenn niemandem. */
export function alsoAt(insight, observations = []) {
  const others = observations.filter(({ wissen }) => wissen === insight.nummer)
    .flatMap(({ von, auch }) => [von, ...auch.map(({ wer }) => wer)])
    .filter(({ id }) => id !== insight.von.id);
  return others.length ? together(others) : "";
}

/** Was aus einem Beitrag wurde, in einem Satz. */
export function outcomeOf({ ausgang, fuer, bekamen, wissen, geschlossen }) {
  if (ausgang === "geschlossen") return geschlossen.grund ? text("observed.closed", { reason: geschlossen.grund }) : text("observed.withdrawn");
  if (ausgang === "vorgemerkt") return text("observed.kept");
  if (ausgang === "beschlossen") return text("observed.decided");
  if (ausgang === "wartet") return fuer.length ? text("observed.waits_for", { roles: list(fuer) }) : text("observed.waits");
  return wissen === null ? text("observed.shared_with", { who: together(bekamen.map(({ wer }) => wer)) }) : text("observed.in_knowledge", { number: String(wissen) });
}

/**
 * Wer seit dem letzten Stand etwas meldete: Er steckt einen Zettel in den Kasten.
 * @param {number | null} known die höchste Nummer, die wir kennen; `null`, wenn wir dieses Board eben erst sehen
 * @returns {{key: string, person: string}[]} je Person einer, auch wenn sie mehreres zugleich meldet
 */
export function slipsSince(board, known) {
  if (known === null || !board) return [];
  const fresh = board.beitraege.filter(({ nummer }) => nummer > known);
  return [...new Map(fresh.map(({ nummer, von }) => [von, { key: `beitrag:${nummer}`, person: von }])).values()];
}

/** Die höchste Nummer in diesem Stand; `null` ohne Board. */
export const latestOf = (board) => (board ? Math.max(0, ...board.beitraege.map(({ nummer }) => nummer)) : null);
