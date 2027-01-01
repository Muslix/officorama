// Eine Änderung aus einem Meeting in Worten (Spec 6): was der Nutzer entscheidet, für wen sie gilt und wer sie schon kennt. Reine Logik.

import { shortDate } from "./amounts.mjs";
import { list, text } from "./texts.mjs";

const PROPOSED = "vorgeschlagen";
const LEAD = "leitung";
const IN_FORCE = ["gilt", "fest"];
const STANDINGS = { [PROPOSED]: "ruling.proposed", gilt: "ruling.valid", fest: "ruling.firm", abgelehnt: "ruling.declined", verworfen: "ruling.dropped" };

/** „Für Grafik und Industrie“. @param {string[]} roles leer: für alle */
export const audience = (roles) => (roles.length ? text("ruling.for", { roles: list(roles) }) : text("ruling.for_all"));

/** Worauf sie noch wartet; `null`, wenn sie entschieden ist. */
export const waiting = ({ regel }) => (regel?.stand === PROPOSED ? text(byLead(regel) ? "ruling.waits_lead" : "ruling.waits") : null);

/** Überlässt der Nutzer diese der Leitung? Er kann ihr zuvorkommen. */
export const byLead = ({ entscheidet }) => entscheidet === LEAD;

const decided = ({ wer, zeit }) => (wer.id === "du" ? text("ruling.by_you", { day: shortDate(zeit) }) : text("ruling.by", { who: wer.rolle || wer.name, day: shortDate(zeit) }));

/** Was unter einer Änderung steht, die aus einem Meeting kommt; `null` für jede andere. */
export function ruleOf({ nummer, was, regel }) {
  if (!regel) return null;
  const { meeting, stand, fuer, bekommen, entschieden } = regel;
  const valid = IN_FORCE.includes(stand);
  const known = [...new Set(bekommen.map(({ wer, zeit }) => text("ruling.knows", { who: wer.rolle || wer.name, day: shortDate(zeit) })))];
  return {
    open: stand === PROPOSED,
    /** Der Nutzer kann sie wieder beenden. */
    valid,
    number: nummer,
    change: was,
    roles: fuer,
    lines: [
      text(byLead(regel) ? "ruling.proposed_lead" : STANDINGS[stand], { number: `${meeting}` }),
      audience(fuer),
      valid ? (known.length ? text("ruling.known", { who: known.join(", ") }) : text("ruling.known_none")) : "",
      entschieden ? decided(entschieden) : "",
      entschieden?.grund ? text("ruling.reason", { reason: entschieden.grund }) : "",
    ].filter(Boolean),
  };
}

/** Alle Rollen zum Ankreuzen: die des Büros und die, die es dort inzwischen nicht mehr gibt. */
export const choices = (crew, roles) => [...new Set([...crew, ...roles])].map((name) => ({ id: name, on: roles.includes(name) }));

/** Was der Server bekommt, wenn der Nutzer sie geändert hat. */
export const amended = (change, roles) => ({ art: "bestaetigen", was: change.trim(), fuer: roles });
