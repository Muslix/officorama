// Die Ansicht „Team“ (Spec 10): welche Rollen es gibt, wer sie hat und ob in `ABLAUF.md` noch eine Tabelle der Rollen steht.
// Reine Logik; wie es aussieht, steht in `panels/casting.mjs`.

import { dayOf, dayTitle, shifted } from "./day.mjs";
import { LONGEST_TASK, usualOutfit } from "./founding.mjs";
import { builtIn, isLead, usual } from "./roles.mjs";
import { clock } from "./sentences.mjs";
import { leaderOf } from "./starting.mjs";
import { list, text, textFor } from "./texts.mjs";

/** Wer eine Rolle hat, sonst seit wann sie niemand mehr hatte. Weiß das niemand mehr, steht auch nichts davon da. */
function held({ personen }, { name, zuletzt }, now) {
  const mine = personen.filter(({ rolle }) => rolle === name);
  const here = mine.filter(({ zustand }) => zustand !== "weg");
  if (here.length) return text("crew.has", { names: list(here.map((person) => text("founding.quoted", { name: person.name }))) });
  const gone = mine.map(({ seit }) => seit).sort().at(-1);
  if (gone) return text("crew.nobody_since", { time: clock(gone) });
  if (!zuletzt) return text("crew.nobody");
  const today = dayOf(now);
  if (zuletzt === today) return text("crew.nobody_today");
  if (zuletzt === shifted(today, -1)) return text("crew.nobody_since_yesterday");
  return text("crew.nobody_since_day", { day: dayTitle(zuletzt, today).name });
}

/**
 * Die Rollen eines Büros, wie sie dastehen.
 * @returns {{id: string, name: string, does: string, held: string, taken: boolean, lead: boolean, hidden: boolean, model: object | null, outfit: string | null, checks: "ja" | "nein" | "nie" | null, draft: {name: string, task: string}}[]}
 *   `draft`: was beim Ändern in den Feldern steht; `model`: womit sie startet, `null`: wie alle; `hidden`: Sie steht nur noch da, solange jemand sie hat;
 *   `outfit`: was auf ihrem Tisch steht, leer ist er neutral; `null`: Sie bringt es selbst mit, zu wählen gibt es nichts;
 *   `checks`: ob sie Karten mitprüft, wenn der Tester nicht kann, „nie“ beim Prüfer; `null` beim Tester selbst
 */
export const rows = (office, now) => office.rollen.map((role) => row(office, role, now));
export const hiddenRows = (office, now) => office.rollen_ausgeblendet.map((role) => row(office, role, now));

/** Was der Nutzer einer Rolle gab, bevor das Büro ihren englischen Namen kannte, gilt weiter (`outfit_of` im Server). Also darf er es auch ändern. */
function chosenOutfit({ name, ausstattung }) {
  const brought = usualOutfit(name);
  return brought === null || (ausstattung && ausstattung !== brought) ? (ausstattung ?? "") : null;
}

function row(office, role, now) {
  const { name, aufgabe, ausgeblendet = true } = role;
  const does = aufgabe ?? builtIn(name);
  return {
    id: name,
    name,
    does: does || text("role.does_unknown"),
    held: held(office, role, now),
    taken: office.personen.some(({ rolle, zustand }) => rolle === name && zustand !== "weg"),
    lead: isLead(name),
    hidden: ausgeblendet,
    model: office.modelle.rollen.find(({ rolle }) => rolle === name) ?? null,
    outfit: chosenOutfit(role),
    checks: role.prueft_mit ?? null,
    draft: { name, task: aufgabe ?? usual(office, name) },
  };
}

/** Woran zu erkennen ist, dass eine Rolle löscht, in beiden Sprachen: Die Aufgabe schreibt der Nutzer, wie er will. „Entfernung“ ist keine. */
const DELETING = /lösch|entfern(?!ung)|aufräum|aufzuräum|räum\p{L}*\s(?:.*\s)?auf(?!\p{L})|bereinig|wegwerf|wegwirf|(?<!\p{L})(?:delet|remov|eras|purg|prun|wip(?:e|ing)|tid(?:y|ie)|clean\p{L}*[ -]up)/iu; // kein Text: Hier wird nur gelesen.
export const deletes = (task) => DELETING.test(task);

/** Der Zusatz, wie er in die Aufgabe kommt: in der Sprache des Büros. */
const askingFirst = (office) => textFor(office, "crew.ask_first");
/** So viel darf der Nutzer schreiben, damit der Zusatz noch hineinpasst. */
export const roomForTask = (office, ask) => (ask ? LONGEST_TASK - askingFirst(office).length - 2 : LONGEST_TASK);

/**
 * Eine neue Rolle, wie sie der Server bekommt. Ohne Satz gilt der übliche, wenn es einen gibt.
 * @param {boolean} [ask] ob dazukommt, dass sie vor dem Löschen fragt
 */
export function wanted(office, name, task, ask = false) {
  const said = task.trim();
  if (!said) return { name, aufgabe: usual(office, name.trim()) };
  return { name, aufgabe: ask ? `${said.replace(/[\s.;,]+$/, "")}. ${askingFirst(office)}` : said };
}

/** Was der Nutzer wissen muss, bevor er einer laufenden Sitzung eine andere Rolle gibt; leer, wenn ihre bisherige niemandem fehlen wird. */
export function vacated({ personen }, { id, rolle, zustand }) {
  const alone = rolle && zustand !== "weg" && !personen.some((each) => each.id !== id && each.rolle === rolle && each.zustand !== "weg");
  return alone ? text("role.vacates", { role: rolle }) : "";
}

/** Eine geänderte. Steht der Satz nur eingebaut da und bleibt er, bekommt ihn auch die umbenannte Rolle. */
export function rewritten(office, role, name, task) {
  const { aufgabe } = office.rollen.find((each) => each.name === role) ?? { aufgabe: null };
  const kept = aufgabe === null && name.trim() === role && task.trim() === usual(office, role);
  return { name, aufgabe: kept ? "" : task };
}

/** Die Nachricht an die Leitung, die Tabelle durch einen Satz zu ersetzen; leer, solange es nichts zu ersetzen gibt. */
export function letter(office) {
  const table = office.team?.rollentabelle;
  if (!table || table.anders.length || table.alte_uebergaben) return "";
  return ["crew.tell_table", "crew.tell_sentence", "crew.tell_rest"].map((key) => textFor(office, key)).join("\n\n");
}

/** Was das Büro aus der Tabelle nahm und was nicht, in ganzen Sätzen. */
function adopted({ uebernommen_am, rollen, ausgelassen }, now) {
  if (!uebernommen_am) return [];
  const day = dayTitle(dayOf(uebernommen_am), dayOf(now)).name;
  return [
    text("crew.table_adopted", { day, names: list(rollen.map(quoted)) }),
    ausgelassen.length && text("crew.table_left_out", { names: list(ausgelassen.map(quoted)) }),
  ].filter(Boolean);
}
const quoted = (name) => text("founding.quoted", { name });

/**
 * Was rechts steht: wo die Rollen stehen und was mit einer Tabelle in `ABLAUF.md` zu tun ist.
 * @returns {{title: string, notes: string[], words: string, press: "lead" | "copy" | "take" | null}}
 */
export function errand(office, now) {
  const table = office.team?.rollentabelle;
  if (!table) return { title: text("crew.files"), notes: [text("crew.only_here")], words: "", press: null };
  if (table.anders.length) {
    const words = table.anders.map(({ name, aufgabe }) => (aufgabe ? text("crew.table_row", { name, task: aufgabe }) : quoted(name))).join("\n");
    return { title: text("crew.table_other"), notes: [text("crew.table_other_hint")], words, press: "take" };
  }
  const told = adopted(table, now);
  if (table.alte_uebergaben) return { title: text("crew.files"), notes: [...told, text("crew.table_waits")], words: "", press: null };
  return { title: text("crew.letter"), notes: [...told, text("crew.letter_hint")], words: letter(office), press: leaderOf(office)?.steuerbar ? "lead" : "copy" };
}
