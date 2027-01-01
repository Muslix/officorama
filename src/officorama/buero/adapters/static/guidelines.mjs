// Die Arbeitsregeln in Worten (Spec 6): was gilt, für wen, von wem und was damit geschah. Reine Logik.

import { lately, shortDate } from "./amounts.mjs";
import { plain } from "./markdown.mjs";
import { audience } from "./ruling.mjs";
import { compare, list, text } from "./texts.mjs";

export const LONGEST_RULE = 1000;

/** Am Anfang der Kennung steht, woher sie kommt. Beide Reihen zählen ab 1. */
const FROM_MEETING = /^m/;
const FIRM = "fest";
const DECLINED = "abgelehnt";
const STEPS = {
  angelegt: "rulebook.created",
  vorgeschlagen: "rulebook.proposed",
  geaendert: "rulebook.changed",
  rolle_umbenannt: "rulebook.role_renamed",
  bestaetigt: "rulebook.confirmed",
  abgelehnt: "rulebook.declined",
  abgeschafft: "rulebook.dropped",
  zurueckgeholt: "rulebook.returned",
};

const whose = ({ meeting, von, seit, stand }) => {
  const day = shortDate(seit);
  if (meeting !== null) return text(stand === FIRM ? "rulebook.from_meeting_firm" : "rulebook.from_meeting", { number: `${meeting}`, day });
  return von.id === "du" ? text("rulebook.from_you", { day }) : text("rulebook.from", { who: von.rolle || von.name, day });
};

/** Jede Regel, die gilt, in der Reihenfolge des Nutzers. Für wen, sagt ihre Gruppe. */
export const rules = ({ regeln }) =>
  regeln.map((each) => ({
    id: each.id,
    number: each.nummer,
    words: each.text,
    /** Zum Vorlesen, ohne die Zeichen des Markdowns. */
    spoken: plain(each.text),
    roles: each.fuer,
    about: whose(each),
    version: each.fassung,
    meeting: FROM_MEETING.test(each.id),
  }));

/**
 * Was gilt, geordnet danach, für wen: zuerst für alle, dann je Rolle, dann für mehrere. Jede Regel steht genau einmal da, in ihrer Gruppe in der Reihenfolge des Nutzers.
 * @param {string[]} crew die Rollen des Büros; was es davon nicht mehr gibt, steht dahinter
 */
export function groups(facts, crew) {
  const place = (role) => (crew.includes(role) ? crew.indexOf(role) : crew.length);
  const found = new Map();
  for (const rule of rules(facts)) {
    const roles = [...rule.roles].sort((a, b) => place(a) - place(b) || compare(a, b));
    const id = JSON.stringify(roles);
    if (!found.has(id)) found.set(id, { id, roles, rows: [] });
    found.get(id).rows.push(rule);
  }
  const before = (a, b) => a.roles.length - b.roles.length || a.roles.reduce((sum, role, at) => sum || place(role) - place(b.roles[at]) || compare(role, b.roles[at]), 0);
  return [...found.values()].sort(before).map(({ id, roles, rows }) => ({
    id,
    title: roles.length ? list(roles) : text("ruling.for_all"),
    rows: rows.map((rule, at) => ({ ...rule, first: at === 0, last: at === rows.length - 1 })),
  }));
}

/** Was die Leitung vorschlug, wie `rulingForm` es nimmt. */
export const proposals = ({ vorschlaege }, office) =>
  vorschlaege.map((each) => ({
    id: each.id,
    words: each.text,
    about: `${audience(each.fuer)}. ${whose(each)}`,
    ruling: { office: office.id, number: each.nummer, change: each.text, roles: each.fuer, crew: crewOf(office), open: true, valid: false },
  }));

/** Was nicht mehr gilt oder nie galt, das Neueste zuerst. */
export const former = ({ frueher }) =>
  frueher.map((each) => {
    const { zeit, grund } = each.entschieden ?? { zeit: each.seit, grund: "" };
    const about = text(each.stand === DECLINED ? "rulebook.declined_on" : "rulebook.dropped_on", { day: shortDate(zeit) });
    return { id: each.id, number: each.nummer, words: each.text, about, reason: grund ? text("ruling.reason", { reason: grund }) : "" };
  });

export const crewOf = (office) => office.rollen.map(({ name }) => name);

/**
 * Alle Kennungen, wenn diese in ihrer Gruppe um einen Platz wandert. Sie tauscht mit ihrer Nachbarin: Was in anderen Gruppen steht, behält seinen Platz, und hin und zurück ist wieder dasselbe.
 * @param {string[]} group die Kennungen ihrer Gruppe
 * @param {-1 | 1} by
 */
export function moved(ids, group, id, by) {
  const other = group.includes(id) ? group[group.indexOf(id) + by] : undefined;
  if (!other) return ids;
  return ids.map((each) => (each === id ? other : each === other ? id : each));
}

/** Für wen nicht alle in den Einstieg passen; leer, wenn sie passen. */
export const tooMany = ({ zu_viel_fuer: roles }) => (roles.length ? text("rulebook.too_many", { roles: list(roles) }) : "");

/** Was mit einer Regel geschah, das Älteste zuerst. */
export const story = (entries, now) =>
  entries.map(({ zeit, wer, schritt, vorher, grund }, at) => ({
    id: `${at}`,
    line: text("rulebook.step", { when: lately(zeit, now), what: text(STEPS[schritt]), who: wer.id === "du" ? text("rulebook.you") : wer.rolle || wer.name }),
    before: vorher && schritt !== "abgeschafft" && schritt !== "bestaetigt" && schritt !== "abgelehnt" ? text("rulebook.before", { words: plain(vorher.text), whom: audience(vorher.fuer) }) : "",
    reason: grund ? text("ruling.reason", { reason: grund }) : "",
  }));
