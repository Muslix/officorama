// Wer sich wo starten lässt, und was „Meeting“ der Leitung sagt (Spec 8). Reine Logik.

import { DESKS } from "./room/floorplan.mjs";
import { isLead } from "./roles.mjs";
import { text, textFor } from "./texts.mjs";

const here = ({ personen }) => personen.filter(({ zustand }) => zustand !== "weg");

/**
 * Die leeren Tische eines Büros mit der Rolle, die dort naheliegt. Wer weg ist, behält seinen.
 * @returns {{id: string, desk: string, role: string, title: string}[]} `id` ist eindeutig neben den Personen
 */
export function vacancies(office) {
  if (!office.gefunden) return [];
  const taken = new Set(office.personen.map(({ tisch }) => tisch));
  const present = new Set(here(office).map(({ rolle }) => rolle));
  const missing = ({ name }) => !present.has(name);
  return DESKS.filter(({ id }) => !taken.has(id)).map(({ id }) => {
    const own = office.rollen.find(({ tisch }) => tisch === id)?.name;
    return { id: `leer-${id}`, desk: id, role: own ?? spare(office, missing), title: own ? text("office.start_role", { role: own }) : text("office.start_here") };
  });
}

/**
 * Für einen Tisch, der hier niemandem gehört. Hat das Büro ein Team, zuerst wer dort keinen eigenen hat, vor allem der Prüfer,
 * der nichts darauf stehen hätte. Sonst, und wenn die alle da sind, die erste Rolle, die noch niemand hat.
 */
function spare({ rollen, team }, missing) {
  const roaming = team ? rollen.filter(({ tisch }) => !tisch).sort((a, b) => Boolean(a.ausstattung) - Boolean(b.ausstattung)) : [];
  return ([...roaming, ...rollen].find(missing) ?? roaming[0] ?? rollen[0]).name;
}

/** Die Leitung eines Büros, wenn sie da ist; bei mehreren zuerst eine, der das Büro schreiben kann. Dieselbe Regel wie `lead_of` im Server. */
export function leaderOf(office) {
  const leaders = here(office).filter(({ rolle }) => isLead(rolle));
  return leaders.find(({ steuerbar }) => steuerbar) ?? leaders[0] ?? null;
}

/** „Meeting einberufen“ in einem Büro ohne Team: Dort fragt die Leitung herum. Der Nutzer liest es und schickt es selbst ab. */
export const meetingWords = (office) => textFor(office, "start.meeting");

/** Hängt etwas Vorbereitetes an einen Entwurf, ohne ihn zu verlieren und ohne es zu verdoppeln. */
export const added = (draft, words) => (draft.includes(words) ? draft : draft.trim() ? `${draft.trimEnd()}\n\n${words}` : words);

/** Was nach „Fenster nach vorn“ zu sagen ist. @param {string | null} tab Name des Reiters, wenn dort mehrere sind @param {boolean} [own] es ist ein Terminal im Hintergrund */
export const inFront = (tab, copied, own = false) =>
  [tab ? text("start.tabs", { tab }) : text("start.in_front"), copied && text("start.copied"), own && text("terminal.exit")].filter(Boolean).join(" ");

/**
 * Holt das Fenster einer Person nach vorn und kopiert vorher den Text für sie. Danach dürfte der Browser das nicht mehr: Er ist dann nicht mehr vorn.
 * @param {{copy: (text: string) => Promise<void>, showWindow: (person: string) => Promise<object>, isOwn?: (person: string) => boolean}} actions
 * @param {string} words leer, wenn es nichts zu kopieren gibt
 * @returns {Promise<{trouble: string} | {said: string}>}
 */
export async function toFront({ copy, showWindow, isOwn = () => false }, person, words) {
  try {
    if (words) await copy(words);
  } catch {
    return { trouble: text("crew.copy_failed") };
  }
  const { answer, trouble } = await showWindow(person);
  if (trouble) return { trouble: words ? text("start.copied_anyway", { trouble }) : trouble };
  return { said: inFront(answer.reiter, words !== "", isOwn(person)) };
}
