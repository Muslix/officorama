// Was von der Merge-Schlange dasteht (Spec 3.4): was läuft, was wartet, wie lange es dauert und warum sie hält. Reine Logik; gezeichnet wird in
// `panels/queue.mjs`.

import { duration, since } from "./amounts.mjs";
import { stageOf } from "./merging.mjs";
import { text } from "./texts.mjs";

/** Diese Halte enden erst, wenn der Nutzer weitermacht. */
const LASTING = ["von_hand", "hauptbranch_rot", "abgelehnt", "geschuetzt"];
/** Den hat er selbst gewählt, die anderen dauerhaften nicht: Dort ist er dran. */
const HIS_OWN = "von_hand";

/**
 * @param {{schlange: object | null}} office
 * @param {string} now Zeit des Stands
 * @returns {{kind: "running" | "halted" | "yours" | "idle", words: string, more: string, waiting: {id: string, number: number, title: string, missing: string}[],
 *   canHalt: boolean, canGoOn: boolean} | null} `null`: Hier führt nichts von selbst zusammen, und es läuft auch nichts
 */
export function queueFacts({ schlange }, now) {
  if (!schlange) return null;
  const { von_selbst: alone, halt, satz, laeuft, wartet, dauerte } = schlange;
  const waiting = wartet.map(({ karte, titel, fehlt }) => ({ id: String(karte), number: karte, title: titel, missing: fehlt ?? "" }));
  const lasting = LASTING.includes(halt);
  const took = dauerte === null ? "" : text("queue.lasted", { duration: duration(dauerte) });
  const facts = { waiting, canHalt: alone && !lasting, canGoOn: alone && lasting };
  if (laeuft) {
    const words = text("queue.running", { number: String(laeuft.karte), stage: stageOf(laeuft) });
    // Was läuft, geht zu Ende, auch wenn sie danach hält.
    return { ...facts, kind: "running", words, more: told(since(laeuft.seit, now), took, satz) };
  }
  if (halt) return { ...facts, kind: lasting && halt !== HIS_OWN ? "yours" : "halted", words: satz, more: "" };
  return { ...facts, kind: "idle", words: idle(waiting), more: took };
}

function idle(waiting) {
  const next = waiting.find(({ missing }) => !missing);
  if (next) return text("queue.next", { number: String(next.number) });
  return text(waiting.length ? "queue.stuck" : "queue.empty");
}

const told = (...parts) => parts.filter(Boolean).join(" · ");
