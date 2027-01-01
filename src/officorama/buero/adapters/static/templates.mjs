// Vorlagen für den ersten Auftrag (Spec 8): die fertigen, die eigenen und wie „Worum geht es?“ in den Text kommt. Reine
// Logik; wie es aussieht, steht in `panels/assignment.mjs`.

import { nearest, sameRole } from "./roles.mjs";
import { text, textFor } from "./texts.mjs";

/** So lang darf ein Auftrag sein, wie jede Nachricht. Diese Grenzen kennt auch der Server. */
export const LONGEST_TASK = 8000;
export const LONGEST_NAME = 40;

/**
 * Jede hat eine eigene Rolle, mit der jedes Büro startet (`GUESTS` im Server): So nimmt sie niemandem aus dem Team den Platz.
 * `mit` ist `null`, wenn gilt, was für alle gewählt ist.
 */
const READY = [
  { id: "ideas", name: "templates.ideas", rolle: { de: "Ideen", en: "Ideas" }, mit: { modell: "sonnet", aufwand: "medium" }, task: (office) => textFor(office, "templates.ideas_task", { where: textFor(office, "templates.ideas_as_cards") }) },
  { id: "review", name: "templates.review", rolle: { de: "Durchsicht", en: "Review" }, mit: null, task: (office) => textFor(office, "templates.review_task") },
  { id: "explain", name: "templates.explain", rolle: { de: "Auskunft", en: "Guide" }, mit: { modell: "sonnet", aufwand: "medium" }, task: (office) => textFor(office, "templates.explain_task") },
];

/** Eine Rolle, die das Team schon hat, behält ihren Namen, auch wenn das Büro inzwischen die andere Sprache spricht. */
const called = ({ rollen, sprache = "de" }, names) => rollen.find(({ name }) => Object.values(names).some((each) => sameRole(each, name)))?.name ?? names[sprache];

const ownId = (name) => `own:${name}`;

/**
 * Alle Vorlagen eines Büros, die fertigen zuerst.
 * @returns {{id: string, name: string, rolle: string, mit: object | null, auftrag: string, own: boolean}[]}
 */
export const templatesOf = (office) => [
  ...READY.map(({ id, name, rolle, mit, task }) => ({ id, name: text(name), rolle: called(office, rolle), mit, auftrag: task(office), own: false })),
  ...office.vorlagen.map((each) => ({ ...each, id: ownId(each.name), own: true })),
];

const isGuest = (role) => READY.some(({ rolle }) => Object.values(rolle).includes(role));

/** Die Rolle, mit der hier jemand startet: die gewünschte, wenn es sie gibt, sonst die erste. */
export const startable = (office, wanted) => office.rollen.find(({ name }) => sameRole(name, wanted))?.name ?? (isGuest(wanted) ? wanted : nearest(office, wanted));

/** Das Büro, wie es zur Auswahl steht. Zu einer fertigen Vorlage gehört ihre Rolle fest dazu, darum steht dann nur sie da, außer das Team hat sie selbst. */
export function withRole(office, role) {
  if (!isGuest(role) || office.rollen.some(({ name }) => name === role)) return office;
  return { ...office, rollen: [{ name: role, aufgabe: null, tisch: null }] };
}

const topicLine = (office, topic) => textFor(office, "templates.topic_line", { topic });

/**
 * Setzt in den Auftrag ein, worum es geht, und ersetzt, was dort vorher davon stand. Alles andere gehört dem Nutzer.
 * @param {string} before womit die Zeile zuletzt entstand; leer, wenn es noch keine gibt
 */
export function withTopic(office, task, before, after) {
  const lines = task.split("\n");
  const at = before ? lines.lastIndexOf(topicLine(office, before)) : -1;
  if (at < 0) return after ? [task.trimEnd(), topicLine(office, after)].filter(Boolean).join("\n\n") : task;
  if (after) return lines.with(at, topicLine(office, after)).join("\n");
  const [above, below] = [lines.slice(0, at).join("\n").trimEnd(), lines.slice(at + 1).join("\n").trimStart()];
  return [above, below].filter(Boolean).join("\n\n");
}

/**
 * Hat der Nutzer etwas geschrieben, das er beim Schließen nicht verlieren will? Eine Vorlage nur anzusehen, zählt nicht.
 * @param {Map<string, string>} drafts Texte je Kennung ihrer Vorlage, ohne Thema; leere Kennung: ohne Vorlage
 */
export const written = (templates, drafts, topic) =>
  topic !== "" || [...drafts].some(([id, task]) => task.trim() !== (templates.find((each) => each.id === id)?.auftrag ?? ""));

/** Die eigene Vorlage, die beim Speichern unter diesem Namen ersetzt wird: nur die gewählte, nie nebenbei eine andere. */
export const replaced = (picked, name) => (picked?.own && picked.name.localeCompare(name.trim(), "de", { sensitivity: "accent" }) === 0 ? picked.name : null);

/** Kennung der Vorlage, die der Server unter diesem Namen gespeichert hat. */
export const savedId = (name) => ownId(name.trim().replace(/\s+/g, " "));
