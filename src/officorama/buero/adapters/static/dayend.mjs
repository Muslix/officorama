// „Tagesabschluss“ in Worten (Spec 8): was geschafft ist, wo es weitergeht und ob der PC aus kann. Reine Logik.
// Was nicht belegt ist, steht als fehlend da und nie als erledigt.

import { tokens, wall } from "./amounts.mjs";
import { closing } from "./facts.mjs";
import { choiceName, chosenFor } from "./models.mjs";
import { clock } from "./sentences.mjs";
import { date, list, text } from "./texts.mjs";

const LONG = { weekday: "long", day: "numeric", month: "long" };

const isHere = ({ zustand }) => zustand !== "weg";
const isRunning = ({ feierabend }) => Boolean(feierabend) && !feierabend.vorbei;

/** „Montag, 28. Dezember“ */
export const dayName = (day) => date(wall(`${day}T00:00:00`), LONG);

/** Wer beim Weitermachen käme; leer, solange noch Feierabend ist oder alle da sind. */
export const returning = (office) => (office && !isRunning(office) && office.gefunden ? (office.tagesabschluss?.weiter ?? []) : []);

/** Wer käme, und mit welchem Modell, wenn es vom Abend ist und nicht das der Rolle. */
export function carryOnNote(office) {
  const own = new Map(office.tagesabschluss.modelle.map((each) => [each.rolle, choiceName(each)]));
  const named = (role) => (own.has(role) ? text("dayend.role_with", { role, model: own.get(role) }) : role);
  return text("dayend.carry_on_note", { roles: list(returning(office).map(named)) });
}

/** Der große Knopf mitten im leeren Büro; `null`, wo es nichts weiterzumachen gibt. */
export function invitation(office) {
  if (!returning(office).length || office.personen.some(isHere)) return null;
  return { middle: text("dayend.carry_on"), note: carryOnNote(office) };
}

/** Ob es sich lohnt, die Seite noch einmal zu lesen: Bei jedem anderen Wert steht vielleicht etwas Neues darin. */
export const edition = (office) => JSON.stringify([office.tagesabschluss, office.feierabend, office.personen.map(({ heimweg }) => heimweg?.stufe ?? null)]);

/** Die Ampel. Nur solange der Abend läuft, gilt sie noch; danach steht da, wie es am Schluss war. */
function light(end, state, office) {
  if (end.tag === office.tagesabschluss?.tag && office.feierabend) {
    const { ready, text: words, reasons } = closing(state);
    return { ready, words, lines: reasons.map(({ office: place, text: why }) => (place ? `${place}: ${why}` : why)) };
  }
  return { ready: end.pc_kann_aus, words: text(end.pc_kann_aus ? "dayend.pc_was_ready" : "dayend.pc_was_busy"), lines: end.laeuft };
}

function standing(end, office) {
  const time = clock(end.stand);
  if (end.fertig) return text("dayend.finished", { time });
  return text(end.tag === office.tagesabschluss?.tag && isRunning(office) ? "dayend.still_running" : "dayend.broken_off", { time });
}

function meeting({ meeting: held }) {
  if (!held) return { words: text("dayend.meeting_none"), why: "" };
  const { stufe: stage, aenderung: change, warum } = held;
  if (stage === "gehalten") return change ? { words: text("dayend.meeting_change", { change }), why: "" } : { words: text("dayend.meeting_no_change"), why: "" };
  const ends = { ausgefallen: "dayend.meeting_skipped", gescheitert: "dayend.meeting_failed" };
  // An diesem Tag war schon einmal Feierabend mit Meeting. Was dort beschlossen wurde, gilt weiter.
  const earlier = change ? text("dayend.meeting_earlier", { change }) : "";
  return { words: text(ends[stage] ?? "dayend.meeting_open"), why: [warum, earlier].filter(Boolean).join(" ") };
}

/** Womit diese Person weitermacht, wenn es nicht das Modell ihrer Rolle ist. */
function ownModel(person, day, { tagesabschluss: latest, modelle }) {
  const own = latest?.tag === day && latest.modelle.find((each) => each.person === person);
  return own ? text("dayend.evening_model", { model: choiceName(own), choice: choiceName(chosenFor(modelle, own.rolle)) }) : "";
}

function step({ person, name, rolle, aufgabe, schritt, uebergabe, fehlt }, day, office) {
  const old = uebergabe && fehlt ? text("dayend.old_handover", { date: uebergabe.slice(0, 10) === day ? clock(uebergabe) : dayName(uebergabe.slice(0, 10)) }) : "";
  const missing = fehlt ? text("dayend.handover_missing") : "";
  return {
    id: person,
    name: name === rolle || !rolle ? name : `${rolle}: ${name}`,
    task: aufgabe ?? "",
    words: schritt ?? text("dayend.no_step"),
    known: schritt !== null,
    model: ownModel(person, day, office),
    lacks: [missing, old].filter(Boolean).join(" "),
  };
}

/** Alles, was auf der Seite steht. @param {object} end `abschluss` vom Server */
export function page(end, state, office) {
  return {
    light: light(end, state, office),
    standing: standing(end, office),
    done: (end.geschafft ?? []).map(({ zeit, text: words, wer }, index) => ({ id: `${index}`, time: clock(zeit), words, who: wer ?? "" })),
    doneEmpty: end.geschafft === null ? text("dayend.done_unread") : end.geschafft.length ? "" : text("dayend.done_nothing"),
    steps: end.weiter.map((each) => step(each, end.tag, office)),
    stepsEmpty: end.weiter.length ? "" : text("dayend.steps_nobody"),
    questions: end.fragen,
    questionsEmpty: end.fragen.length ? "" : text("dayend.questions_none"),
    meeting: meeting(end),
    spent: end.verbrauch === null ? text("dayend.spent_unknown") : text("dayend.spent", { tokens: tokens(end.verbrauch) }),
  };
}
