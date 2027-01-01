// Was ein Büro weiß (Spec 3.9): Entscheidungen, Techniken und Stolperfallen vom Board, gesucht, gefiltert und als Zettel
// fürs schwarze Brett. Reine Logik; wie es aussieht, steht in `panels/knowledge.mjs`.

import { isYou, nameOf } from "./kanban.mjs";
import { text } from "./texts.mjs";

const KINDS = { entscheidung: "knowledge.decision", technik: "knowledge.technique", stolperfalle: "knowledge.pitfall" };
export const KIND_IDS = Object.keys(KINDS);
export const kindName = (kind) => text(KINDS[kind]);

const sameRole = (one, other) => one.toLowerCase() === other.toLowerCase();

export const NO_FILTER = { kind: "", role: "", words: "", outdated: false, check: false };
export const isFiltered = ({ kind, role, words, check }) => Boolean(kind || role || words.trim() || check);

/** Wie am Server (`board/domain/knowledge.py`): „Türen“, „TÜREN“ und „tueren“ sind gleich, egal wie das „ü“ gebaut ist. */
const PLAIN = { ä: "ae", ö: "oe", ü: "ue", ß: "ss" };
export const folded = (words) => words.normalize("NFC").toLowerCase().replace(/[äöüß]/g, (letter) => PLAIN[letter]);

/** Gilt noch, aber so lange hat ihn niemand gelesen, dass ihn jemand prüfen soll. */
export const isUnread = ({ ueberholt, pruefen_ab }, now) => !ueberholt && Date.parse(pruefen_ab) <= Date.parse(now);

/**
 * Was die Ansicht zeigt, das Neueste zuerst.
 * @param {object[]} insights `wissen` vom Board
 * @param {typeof NO_FILTER} filter
 * @param {string} now `zeit` aus dem Stand
 */
export function found(insights, { kind, role, words, outdated, check }, now) {
  const wanted = folded(words).split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  const fits = (each) => {
    if (each.ueberholt && !outdated) return false;
    if (check && !isUnread(each, now)) return false;
    if (kind && each.art !== kind) return false;
    if (role && each.fuer.length && !each.fuer.some((name) => sameRole(name, role))) return false;
    const content = folded([each.nummer, each.titel, each.text, each.grund, each.beleg, ...each.fuer].join("\n"));
    return wanted.every((word) => content.includes(word));
  };
  return insights.filter(fits).toSorted((a, b) => Date.parse(b.zeit) - Date.parse(a.zeit) || b.nummer - a.nummer);
}

/** Für wen ein Eintrag sein kann: die Rollen im Büro und die, die schon irgendwo stehen. */
export function rolesOf({ rollen = [], kanban }) {
  const names = [];
  for (const name of [...rollen.map((role) => role.name), ...(kanban?.wissen ?? []).flatMap(({ fuer }) => fuer)]) {
    if (!names.some((known) => sameRole(known, name))) names.push(name);
  }
  return names;
}

/** Was der Nutzer mit einem Eintrag tun kann. */
export function stepsFor(insight, now) {
  if (insight.ersetzt_durch !== null) return [];
  if (insight.ueberholt) return ["gilt"];
  return [...(insight.vorschlag || isUnread(insight, now) ? ["gilt"] : []), "ersetzen", "ueberholt"];
}

/** Die Zettel am schwarzen Brett im Raum, der neueste zuletzt; `null`, solange das Büro kein Board hat oder es noch nicht da ist. */
export function notesOf({ board, kanban }) {
  if (!board || !kanban) return null;
  return kanban.wissen.filter(({ ueberholt }) => !ueberholt).toSorted((a, b) => a.nummer - b.nummer).map(({ nummer, von }) => ({
    key: `wissen:${nummer}`, column: "brett", who: isYou(von.id) ? "" : von.rolle ?? von.name, person: von.id,
  }));
}

/** Wer ihn schrieb, für die Karte in der Ansicht. */
export const authorOf = ({ von }) => ({ id: von.id, name: nameOf(von), role: von.rolle ?? "" });
