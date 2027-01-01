// Neues in der Mediathek und was der Nutzer davon hält (Spec 3.11) als Sätze, Listen und Ausschnitte. Reine Logik.

import { moment } from "./amounts.mjs";
import { leaderOf } from "./starting.mjs";
import { text } from "./texts.mjs";

const NEWS = { neu: "news.new", geaendert: "news.changed" };
const OPINIONS = { gefaellt: "verdict.like", aendern: "verdict.change" };

const all = (list) => list.gruppen.flatMap(({ eintraege }) => eintraege);

/** Was die Marke an einem Eintrag sagt; leer, wenn der Nutzer ihn so schon kennt. */
export const newsName = ({ neu }) => (neu ? text(NEWS[neu]) : "");
export const newOnes = (list) => all(list).filter(({ neu }) => neu);
/** Was `POST …/gesehen` braucht: je Eintrag die Fassung, die der Nutzer vor sich hat. */
export const stampsOf = (entries) => Object.fromEntries(entries.map(({ id, stempel }) => [id, stempel]));

/** Urteile, die noch niemand bekommen hat. */
export const openOnes = (list) => all(list).filter(({ urteil }) => urteil && !urteil.abgeschickt);
/** Was `POST …/urteile/…` braucht: je Eintrag die Marke des Urteils, das der Nutzer vor sich hat. */
export const marksOf = (entries) => Object.fromEntries(entries.map(({ id, urteil }) => [id, urteil.marke]));

/**
 * Was von dem, was der Nutzer kopiert hat, noch genau so offen ist: Nur das kann er abhaken.
 * @param {Record<string, string>} copied Marken @param {object[]} open
 */
export function stillCopied(copied, open) {
  const now = marksOf(open);
  return Object.fromEntries(Object.entries(copied).filter(([id, mark]) => now[id] === mark));
}

/** Wem das Büro gerade schreiben kann, als ein Wort zum Vergleichen. */
export const reachable = ({ personen }) => personen.filter(({ steuerbar, zustand }) => steuerbar && zustand !== "weg").map(({ id }) => id).sort().join(" ");

export const opinion = ({ art }) => text(OPINIONS[art]);
/** Unter einer Kachel ist wenig Platz: Nur ein erledigtes Urteil sagt mehr als sich selbst. */
export const inBrief = (verdict) => (verdict.abgeschickt ? text("verdict.done", { verdict: opinion(verdict) }) : opinion(verdict));
export const whether = ({ abgeschickt }, now) => (abgeschickt ? text("verdict.sent", { time: moment(abgeschickt, now) }) : text("verdict.unsent"));

/** Ein früheres Urteil in einer Zeile. */
export function formerly(verdict, now) {
  const said = verdict.text ? text("verdict.with_words", { verdict: opinion(verdict), words: verdict.text }) : opinion(verdict);
  return text("verdict.formerly", { verdict: said, time: moment(verdict.zeit, now) });
}

/**
 * Wie die offenen Urteile hinausgehen.
 * @param {object} office Büro aus dem Stand
 * @param {{id: string}[]} open
 * @param {Set<string>} stuck für diese war eben niemand zu erreichen
 * @returns {{byHand: boolean, words: string, why: string}} `words` steht auf dem Knopf
 */
export function outgoing(office, open, stuck) {
  const lead = leaderOf(office);
  if (lead?.steuerbar) return { byHand: false, words: text("outbox.to_lead"), why: "" };
  if (lead) return { byHand: true, words: text("foryou.copy"), why: text("outbox.by_hand") };
  const nobody = open.length > 0 && open.every(({ id }) => stuck.has(id));
  if (nobody) return { byHand: true, words: text("outbox.copy"), why: text("outbox.nobody") };
  return { byHand: false, words: text("outbox.to_makers"), why: text("outbox.no_lead") };
}

/** So viele Punkte breit und hoch ist ein Ausschnitt höchstens. */
const CUTOUT = 240;
/** So viel von einem großen Bild zeigt er: Sonst erkennt niemand, wo das ist. */
const SHARE = 0.25;

/**
 * Welches Stück eines Bildes die Stelle zeigt.
 * @param {[number, number]} size @param {[number, number]} point beides in Bildpunkten
 * @returns {{left: number, top: number, width: number, height: number, scale: number, at: [number, number]}} `at`: wo die Stelle im fertigen Ausschnitt liegt
 */
export function cutout(size, point) {
  const edge = Math.max(CUTOUT, Math.round(Math.max(...size) * SHARE));
  const [width, height] = size.map((whole) => Math.min(whole, edge));
  const [left, top] = point.map((value, axis) => Math.min(size[axis] - [width, height][axis], Math.max(0, Math.round(value - [width, height][axis] / 2))));
  const larger = CUTOUT / Math.max(width, height);
  // Kleine Bilder nur in ganzen Schritten größer, damit ihre Bildpunkte scharf bleiben.
  const scale = larger >= 1 ? Math.floor(larger) : larger;
  return { left, top, width, height, scale, at: [(point[0] - left + 0.5) * scale, (point[1] - top + 0.5) * scale] };
}
