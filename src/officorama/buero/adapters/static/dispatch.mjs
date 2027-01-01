// Nächste Aufgabe von selbst: was die Liste „An alle im Büro“, die Karte einer Person und das Board dazu sagen (Spec 8). Reine Logik.

import { since } from "./amounts.mjs";
import { isExaminer } from "./roles.mjs";
import { either, list, text } from "./texts.mjs";

const HALTS = {
  feierabend: () => text("dispatch.halt_resting"),
  wochenlimit: ({ woche }) => text("dispatch.halt_week", { percent: woche }),
  voll: ({ zugleich }) => text("dispatch.halt_full", { count: zugleich }),
};

/**
 * Für das ganze Büro.
 * @param {object | null} limits aus dem Stand. Ohne bekannte Woche gilt die Grenze nicht, und das steht dann dabei
 * @returns {{line: string, resting: boolean} | null} `null`: Es hat kein Board. `resting`: Es geht erst weiter, wenn der Nutzer es sagt
 */
export function dispatchFacts({ zustellen }, limits) {
  if (!zustellen) return null;
  const { an, halt } = zustellen;
  const runs = () => [text("dispatch.runs"), !limits?.woche && text("dispatch.no_limit")].filter(Boolean).join(" ");
  const line = an ? (HALTS[halt]?.(zustellen) ?? runs()) : text("dispatch.off");
  return { line, resting: an && halt === "feierabend" };
}

/**
 * Für eine Person.
 * @param {string} now Zeit des Stands
 * @returns {{title: string, line: string, offered: boolean} | null} `offered`: Sie kommt nicht von selbst, ein Knopf gibt sie ihr
 */
export function nextCardFacts({ naechste_karte: next, zugestellt: out, frisch: fresh }, { zustellen }, now) {
  if (saysFresh(fresh, next, out)) return null;
  if (out) return { title: "", line: text("dispatch.delivered", { number: String(out.nummer), since: since(out.seit, now) }), offered: false };
  if (!next) return null;
  const title = text("dispatch.card", { number: String(next.nummer), title: next.titel });
  const offered = Boolean(zustellen?.halt) || !next.von_selbst;
  // Hält noch etwas anderes an, steht der Grund dafür beim Schalter.
  const stuck = !zustellen?.halt && next.haelt_auf !== null && text("dispatch.held_up", { number: String(next.haelt_auf) });
  const beware = next.belegt.length > 0 && text("dispatch.collides", { what: takenLine(next.belegt) });
  const lines = [next.pruefen && text("dispatch.to_check"), offered ? stuck : text("dispatch.comes"), beware];
  return { title, line: lines.filter(Boolean).join(" "), offered };
}

/** „Nach der Karte“ bietet dieselbe Karte schon an oder leert dafür gerade den Kontext. Zweimal soll es nicht dastehen. */
function saysFresh(fresh, next, out) {
  if (!fresh) return false;
  if (out) return fresh.schritt === "laeuft";
  const offers = fresh.schritt === "bereit" || (fresh.schritt === "gescheitert" && !fresh.fehlt.length);
  return offers && fresh.naechste === next?.nummer;
}

/** So viele Namen stehen höchstens da, wenn eine Karte auf mehrere wartet. */
const NAMES = 3;

/** Wer eine Karte unter „Prüfen“ prüft oder auf wen sie wartet. Woanders leer. */
export function checkLine({ nummer, spalte }, { zustellen }) {
  const check = spalte === "pruefen" && zustellen?.pruefungen.find((each) => each.nummer === nummer);
  if (!check) return "";
  const { stand, wer, tester, tester_baute: built, beschaeftigt: busy } = check;
  if (stand === "niemand") return text(built ? "check.nobody_else" : "check.nobody");
  if (stand === "prueft") return text(built ? "check.instead" : "check.by", { who: wer[0] });
  if (tester) return text(busy ? "check.tester_busy" : "check.tester");
  const who = wer.length > NAMES ? text("check.anyone") : either(wer);
  if (built) return text("check.waits_instead", { who });
  return busy ? text("check.waits_busy", { who, count: wer.length }) : text("check.waits", { who });
}

/** Ob sich für eine Karte jemand starten lässt: Sie ist für eine Rolle außer dem Prüfer, wartet auf nichts und ist zu niemandem unterwegs. Das letzte Wort hat der Server. */
export function canEnlist({ nummer, spalte, fuer, wartet_auf: waits, ausgeblendet: hidden }, { git, zustellen }) {
  if (!git || hidden || spalte !== "als_naechstes" || waits.length) return false;
  return Boolean(fuer && !fuer.person && !isExaminer(fuer.name)) && !zustellen?.unterwegs?.includes(nummer);
}

/**
 * Eine Karte in Arbeit, deren Sitzung nicht mehr da ist, während hier jemand mit derselben Rolle sitzt (Spec 8).
 * @returns {{line: string, heirs: {id: string, name: string}[]} | null} `heirs`: wem der Nutzer sie geben kann
 */
export function orphanOf({ nummer }, { zustellen }) {
  const orphan = zustellen?.verwaist.find((each) => each.nummer === nummer);
  return orphan?.an.length ? { line: text("kanban.orphaned", { who: orphan.hatte }), heirs: orphan.an } : null;
}

/** Dass die Leitung eine Karte zurückgestellt hat, und warum. */
export function shelvedLine({ entschieden, zurueckgestellt_weil: reason }) {
  if (entschieden !== "zurueckgestellt") return "";
  return reason ? text("kanban.shelved_because", { reason }) : text("kanban.shelved");
}

/** Was unter dem Titel einer Karte am Board steht: ob sie zurückgestellt ist, worauf sie wartet, wer sie prüft, zu wem sie unterwegs ist oder dass sie frei wurde. */
export function cardLine(card, office) {
  return [shelvedLine(card), orphanOf(card, office)?.line, checkLine(card, office) || waitLine(card, office)].filter(Boolean).join(" · ");
}

/** So viele Dateien stehen höchstens da, wenn ein Branch mit dem Hauptbranch zusammenstößt. */
const FILES = 3;
const filesOf = ({ dateien }) => list(dateien.slice(0, FILES)) + (dateien.length > FILES ? " …" : "");

const REACHES = {
  offen: "kanban.reach_waiting", konflikt: "kanban.reach_clashing", im_hauptbranch: "kanban.reach_there",
  kommt_nicht: "kanban.reach_never", unbekannt: "kanban.reach_unknown",
};
const FINAL = ["im_hauptbranch", "kommt_nicht"];

/** Welcher Stand zu prüfen ist. Danach steht es noch da, solange andere auf den Hauptbranch warten. */
export function standLine({ spalte, abgegeben: handed }) {
  if (!handed || !(spalte === "pruefen" || (spalte === "fertig" && !FINAL.includes(handed.stand)))) return "";
  const { commit, branch, stand } = handed;
  if (!commit) return text("kanban.handed_in_silent");
  const said = { commit: commit.slice(0, 7), where: text(REACHES[stand], { files: filesOf(handed) }) };
  return branch ? text("kanban.handed_in", { ...said, branch }) : text("kanban.handed_in_loose", said);
}

const NEEDS = { offen: "kanban.need_unmerged", konflikt: "kanban.need_clashing", unbekannt: "kanban.need_unknown" };

const GATES = {
  offen: "kanban.need_only", andere_antwort: "kanban.need_refused", eigene_worte: "kanban.need_own_words", ausgeblendet: "kanban.need_hidden", keine_frage: "kanban.need_gone",
};
const SHORT = 60;
const brief = (words) => (words.length > SHORT ? `${words.slice(0, SHORT - 1).trimEnd()}…` : words);
/** So stehen mehrere Antworten in einem Satz, wie beim Server. */
export const answersIn = (answers) => answers.join(" / ");

/** Worauf eine Karte wartet, und wo es nicht einfach noch offen ist, warum. Sonst nur die Nummer. @param {object[]} gates `nur_bei` dieser Karte */
export function needLine(number, { kanban }, gates = []) {
  const gate = gates.find(({ nummer }) => nummer === number);
  if (gate) return GATES[gate.stand] ? text(GATES[gate.stand], { number: String(number), only: answersIn(gate.antworten), answer: brief(gate.antwort ?? "") }) : String(number);
  const card = kanban?.karten.find(({ nummer }) => nummer === number);
  const words = card?.spalte === "fertig" && !card.ausgeblendet && card.abgegeben && NEEDS[card.abgegeben.stand];
  return words ? text(words, { number: String(number), files: filesOf(card.abgegeben) }) : String(number);
}

/** Woran die Karte noch hängt. Mehrere trennt ein Strichpunkt: In den Gründen stehen schon Kommas. */
export function needsLine(numbers, office, gates) {
  const each = numbers.map((number) => needLine(number, office, gates));
  return each.every((words) => /^\d+$/.test(words)) ? list(each) : each.join("; ");
}

/** Was davon fertig ist, ohne dass Git gerade sagt, ob es im Hauptbranch ist. Niemand wartet darauf, aber es soll dastehen. */
export function unsureLine(numbers, office, gates = []) {
  const plain = numbers.filter((number) => !gates.some(({ nummer }) => nummer === number));
  return needsLine(plain.filter((number) => needLine(number, office) !== String(number)), office);
}

/** Wer gerade dieselben Dateien ändert. Ohne Karte ist es ein Branch, ohne den ein Worktree, und sonst liegt es im Hauptordner. */
function takenLine(taken) {
  return taken.map(({ karte, branch, worktree, dateien, weitere }) => {
    const files = list(dateien.slice(0, FILES)) + (weitere || dateien.length > FILES ? " …" : "");
    if (karte !== null) return text("kanban.card_changes", { number: String(karte), files });
    if (branch !== null) return text("kanban.branch_changes", { branch, files });
    return worktree === null ? text("kanban.folder_changes", { files }) : text("kanban.worktree_changes", { worktree, files });
  }).join("; ");
}

/** Warum eine Karte nicht hinausgeht, obwohl sonst nichts fehlt (Spec 8). Sonst leer. */
export function filesLine({ nummer }, { zustellen }) {
  const waits = zustellen?.dateien.find((each) => each.nummer === nummer);
  return waits ? text("kanban.files_wait", { what: takenLine(waits.belegt) }) : "";
}

/** Ob niemand gesagt hat, welche Dateien sie berührt: Dann weiß das Büro nicht, ob sie jemandem in die Quere kommt. Was fertig ist, kommt niemandem mehr in die Quere. */
export const filesUnknown = ({ ohne_dateien: unknown, spalte }) => unknown && spalte !== "fertig";

function waitLine(card, office) {
  const { nummer, spalte, braucht, wartet_auf: waits, nur_bei: gates, entschieden } = card;
  const { personen: people } = office;
  if (waits.length) return text("kanban.waits_on", { needs: needsLine(waits, office, gates) });
  const receiver = people.find(({ zugestellt }) => zugestellt?.nummer === nummer);
  if (receiver) return text("kanban.delivered_to", { who: receiver.name });
  const taken = filesLine(card, office);
  if (taken) return taken;
  // Eine zurückgestellte Karte wurde nicht frei: Ob sie wieder drankommt, entscheidet die Leitung.
  if (entschieden === "zurueckgestellt") return "";
  if (!braucht.length || !["ideen", "als_naechstes"].includes(spalte)) return "";
  const unsure = unsureLine(braucht, office, gates);
  if (unsure) return unsure;
  return text("kanban.free", { needs: list(braucht.map(String)), count: braucht.length });
}
