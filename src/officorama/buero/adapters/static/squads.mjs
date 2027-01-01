// Feste Teams (Spec 8): wer kommt, was das braucht und wie weit der Start ist. Reine Logik; wie es aussieht, steht in
// `panels/squads.mjs`.

import { gigabytes, lately, moment, percent } from "./amounts.mjs";
import { invitation } from "./dayend.mjs";
import { choiceName, chosenFor } from "./models.mjs";
import { sameRole, usual } from "./roles.mjs";
import { list, text } from "./texts.mjs";

/** Diese Grenzen kennt auch der Server. */
export const LONGEST_NAME = 40;
export const LONGEST_TASK = 2000;

/** Wer noch kommt. */
const COMING = ["wartet", "startet"];
/** Je Stand der Schlüssel des Satzes dazu. Bei „gescheitert“ steht der Grund da. */
const STANDS = {
  wartet: "squads.stand_waiting",
  startet: "squads.stand_starting",
  still: "squads.stand_silent",
  da: "squads.stand_here",
  war_da: "squads.stand_already",
  abgebrochen: "squads.stand_cancelled",
};
/** Je Grund, warum jemand jetzt nicht starten kann, der Satz dazu. */
const REASONS = { here: "squads.is_here", hidden: "squads.is_hidden", missing: "squads.is_missing" };

/** Diese Rollen hat jemand. Wessen Start scheiterte, sitzt noch da, aber seine Rolle ist frei. */
const present = ({ personen }) => new Set(personen.filter(({ zustand, ohne_sitzung: lost }) => zustand !== "weg" && !lost).map(({ rolle }) => rolle));

/** Das Team, das gemeint ist: das gewünschte, solange es das gibt, sonst das Standardteam. */
export const chosenSquad = ({ teams }, name) => teams.find((each) => each.name === name) ?? teams[0] ?? null;

/**
 * Wer mit diesem Team käme, so wie es vor dem Start dasteht.
 * @param {Set<string>} off wen der Nutzer heute abgewählt hat
 * @param {object | null} outlook Antwort auf `teams/bedarf`; `null`, solange sie fehlt
 * @returns {{id: string, state: "here" | "free" | "hidden" | "missing", ticked: boolean, about: string, task: string, ram: number | null, duty: string}[]}
 *   `duty`: was eine Rolle macht, die hier fehlt; leer, wenn es niemand weiß
 */
export function candidates(state, office, squad, off, outlook) {
  const here = present(office);
  return squad.mitglieder.map((member) => {
    const { rolle, auftrag } = member;
    const where = whereIs(office, here, rolle);
    return {
      id: rolle,
      state: where,
      ticked: where === "free" && !off.has(rolle),
      about: where === "free" ? about(office, member, outlook, state.zeit) : text(REASONS[where]),
      task: auftrag,
      ram: where === "free" ? (outlook?.ram_mb[rolle] ?? outlook?.ram_mb_sonst ?? null) : null,
      duty: where === "missing" ? dutyOf(state, office, rolle) : "",
    };
  });
}

function whereIs({ rollen, rollen_ausgeblendet: hidden }, here, role) {
  if (here.has(role)) return "here";
  if (rollen.some(({ name }) => name === role)) return "free";
  return hidden.some(({ name }) => name === role) ? "hidden" : "missing";
}

function about({ modelle }, { rolle, mit, fortsetzen, auftrag }, outlook, now) {
  const next = outlook && !auftrag ? continues(outlook.macht_weiter[rolle], fortsetzen, now) : "";
  const cards = outlook?.karten[rolle] ?? [];
  const brings = cards.length ? text("squads.brings", { cards: list(cards.map(String)), count: cards.length }) : "";
  // Ohne altes Gespräch sagt das schon genug: Neu beginnt sie dann immer.
  const how = fortsetzen || !next ? begins(rolle, fortsetzen, outlook, now) : "";
  return [how, next, brings, choiceName(mit ?? chosenFor(modelle, rolle))].filter(Boolean).join(" · ");
}

/** Was sie ohne eigenen Auftrag tut. @param {string} [handover] wann ihre Rolle zuletzt am Board übergab */
function continues(handover, resume, now) {
  if (!handover) return text("squads.waits");
  return text(resume ? "squads.with_handover" : "squads.carries_on", { time: lately(handover, now) });
}

function begins(role, resume, outlook, now) {
  if (!resume) return text("squads.fresh");
  if (!outlook?.gespraeche) return text("squads.resumes");
  const talk = outlook.gespraeche[role];
  return talk ? text("squads.resumes_talk", { title: talk.titel, time: moment(talk.zeit, now) }) : text("squads.no_talk");
}

/** Was so eine Rolle macht: aus einem anderen Büro, sonst das Übliche. */
function dutyOf({ bueros }, office, role) {
  const known = bueros.flatMap(({ rollen }) => rollen).find(({ name, aufgabe }) => aufgabe && sameRole(name, role));
  return known?.aufgabe ?? usual(office, role);
}

/**
 * Was die Ausgewählten brauchen und was gerade da ist.
 * @returns {{lines: string[], short: boolean}} `short`: Der Speicher reicht nicht
 */
export function cost({ rechner, limits }, rows, outlook) {
  const ticked = rows.filter(({ ticked }) => ticked);
  const lines = [];
  const free = rechner ? Math.max(0, rechner.ram_gesamt_mb - rechner.ram_mb) : null;
  const known = ticked.length > 0 && ticked.every(({ ram }) => ram !== null);
  const need = known ? ticked.reduce((sum, { ram }) => sum + ram, 0) : null;
  const short = need !== null && free !== null && need > free;
  if (ticked.length && outlook) lines.push(memory(need, free));
  if (short) lines.push(text("squads.ram_short"));
  if (limits?.woche) lines.push(text("squads.limit", { used: percent(limits.woche.prozent), time: moment(limits.woche.neu_um, limits.stand) }));
  return { lines, short };
}

function memory(need, free) {
  if (need === null) return free === null ? text("squads.ram_unknown") : text("squads.ram_unmeasured", { free: gigabytes(free) });
  if (free === null) return text("squads.ram_need", { need: gigabytes(need) });
  return text("squads.ram", { need: gigabytes(need), free: gigabytes(free) });
}

/** Ob gerade ein Team kommt. */
export const isComing = ({ teamstart }) => Boolean(teamstart?.laeuft);

/** Wie weit der Start ist, in der Reihenfolge, in der sie kommen. */
export const arrivals = ({ teamstart }) =>
  teamstart.mitglieder.map(({ rolle, stand, grund, neu_begonnen: fresh }) => ({
    id: rolle,
    stand,
    about: [grund ?? text(STANDS[stand]), fresh && text("squads.stand_fresh")].filter(Boolean).join(" · "),
    failed: stand === "gescheitert",
  }));

/** Überschrift über dem Start. */
export function progress({ teamstart: { name, mitglieder } }) {
  const count = (...stands) => mitglieder.filter(({ stand }) => stands.includes(stand)).length;
  const open = count(...COMING);
  if (open) return text("squads.coming", { name, done: mitglieder.length - open, count: mitglieder.length });
  if (count("gescheitert")) return text("squads.some_failed", { name });
  if (count("abgebrochen")) return text("squads.was_cancelled", { name });
  return text(count("still") ? "squads.some_silent" : "squads.all_here", { name });
}

/**
 * Der Knopf in der Leiste und der große mitten im leeren Büro. Zu sehen ist höchstens einer, außer nach einem Feierabend: Dann
 * macht der große dort weiter (`resumes`), und in der Leiste startet man stattdessen ein festes Team.
 */
export function callers(office) {
  const nothing = { bar: "", middle: "", note: "", resumes: false };
  if (!office?.gefunden || !office.rollen.length) return nothing;
  if (isComing(office)) {
    const { mitglieder } = office.teamstart;
    const done = mitglieder.filter(({ stand }) => !COMING.includes(stand)).length;
    return { ...nothing, bar: text("squads.bar_coming", { done, count: mitglieder.length }) };
  }
  if (office.personen.some(({ zustand }) => zustand !== "weg")) return { ...nothing, bar: text("squads.open") };
  const again = invitation(office);
  if (again) return { ...nothing, ...again, bar: text("squads.open"), resumes: true };
  const [first] = office.teams;
  if (!first) return { ...nothing, middle: text("squads.compose"), note: text("squads.compose_note") };
  return { ...nothing, middle: text("squads.start"), note: text("squads.start_note", { name: first.name, count: first.mitglieder.length }) };
}

/** Das erste Team eines Büros: wer gerade da ist, sonst alle Rollen. */
export function proposal(office, all = false) {
  const here = present(office);
  const roles = office.rollen.map(({ name }) => name);
  const those = all ? [] : roles.filter((name) => here.has(name));
  const members = (those.length ? those : roles).map(plain);
  return { name: text("squads.everyone"), mitglieder: members };
}
/** Ob der Vorschlag nur nennt, wer gerade da ist. */
export const someAreHere = (office) => {
  const here = present(office);
  const count = office.rollen.filter(({ name }) => here.has(name)).length;
  return count > 0 && count < office.rollen.length;
};

/** Jemand, der neu beginnt, mit dem, was für seine Rolle gewählt ist. */
const plain = (rolle) => ({ rolle, mit: null, fortsetzen: false, auftrag: "" });
/** Ein Team, zu dem jemand dazukommt. */
export const withMember = ({ name, mitglieder }, role) => ({ name, mitglieder: [...mitglieder, plain(role)] });

/** Alle, die sich für ein Team wählen lassen: die Rollen des Büros und wen es außerdem nennt. */
export function selectable({ rollen }, { mitglieder }) {
  const known = rollen.map(({ name }) => name);
  return [...known, ...mitglieder.map(({ rolle }) => rolle).filter((role) => !known.includes(role))];
}

/** Wohin sich ein Team kopieren lässt. */
export const others = ({ bueros }, office) => bueros.filter(({ id, gefunden }) => gefunden && id !== office.id).map(({ id, name }) => ({ id, name }));
