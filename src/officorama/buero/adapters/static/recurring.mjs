// Wiederkehrende Karten in Worten (Spec 3.9): wann sie kommen und wie es um die nächste steht. Reine Logik.

import { shortDate, wall } from "./amounts.mjs";
import { date, text } from "./texts.mjs";

export const EVERY = ["tag", "woche", "monat"];
const MONDAY = "2024-01-01T00:00:00";
const ONE_DAY = 24 * 60 * 60_000;
const RHYTHMS = { tag: "recurring.daily", woche: "recurring.weekly", monat: "recurring.monthly" };

/** @param {number} day 1 ist Montag */
const weekdayName = (day) => date(wall(MONDAY) + (day - 1) * ONE_DAY, { weekday: "long" });

/** Woraus der Nutzer den Tag wählt; leer, wenn sie jeden Tag kommt. @returns {{id: string, name: string}[]} */
export function daysFor(every) {
  if (every === "tag") return [];
  const name = every === "woche" ? weekdayName : (day) => text("recurring.day_of_month", { day: `${day}` });
  return Array.from({ length: every === "woche" ? 7 : 31 }, (_, at) => ({ id: `${at + 1}`, name: name(at + 1) }));
}

/** „Jeden Montag um 08:00“ */
export const rhythm = ({ jeden, tag, um }) => text(RHYTHMS[jeden], { day: jeden === "woche" ? weekdayName(tag) : `${tag}`, time: um });

function stateOf({ angehalten, offen, karte, naechste }) {
  if (angehalten) return text("recurring.is_paused");
  if (offen) return text("recurring.still_open", { number: `${karte}` });
  const day = `${naechste}T00:00:00`;
  return text("recurring.next", { weekday: date(wall(day), { weekday: "long" }), day: shortDate(day) });
}

/** Eine Zeile je wiederkehrender Karte. */
export const rows = ({ karten }) =>
  karten.map((each) => ({
    id: `${each.nummer}`,
    number: each.nummer,
    title: each.titel,
    about: `${rhythm(each)}. ${each.rolle ? text("recurring.for_role", { role: each.rolle }) : text("recurring.for_lead")}`,
    state: stateOf(each),
    paused: each.angehalten,
    facts: each,
  }));

/** Was an den Server geht; `fields` sind die Werte aus dem Formular, alle als Text. */
export const wanted = ({ titel, beschreibung, fertig_wenn, rolle, prioritaet, jeden, tag, um }) => ({
  titel, beschreibung, fertig_wenn, rolle: rolle || null, prioritaet, jeden, tag: jeden === "tag" ? null : Number(tag), um,
});

/** Womit das Formular beginnt: Montagmorgen, wenn nichts anderes dasteht. */
export const START = { titel: "", beschreibung: "", fertig_wenn: "", rolle: null, prioritaet: "normal", jeden: "woche", tag: 1, um: "08:00" };
