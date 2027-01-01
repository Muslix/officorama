// Was beim Zusammenführen dasteht (Spec 3.4). Reine Logik; gezeichnet wird in `panels/merging.mjs`.

import { text } from "./texts.mjs";

/** So oft fragt die Seite nach, solange es läuft, in Millisekunden. */
export const EVERY = 700;
/** So viele Zeichen einer Kennung reichen, um einen Commit wiederzuerkennen. */
const SHORT = 8;
const STAGES = { holt: "merge.fetching", fuehrt_zusammen: "merge.joining", prueft: "merge.checking", prueft_haupt: "merge.checking_main", pusht: "merge.pushing" };

/** Was es gerade tut, mit dem Branch davor. */
export const stageOf = ({ schritt, branch }) => text(STAGES[schritt], { branch });

export const shortId = (commit) => commit.slice(0, SHORT);

export const isRunning = (offer) => Boolean(offer?.lauf && offer.lauf.ergebnis === null);

/** Ob an einer Karte überhaupt etwas dazu zu sagen ist. */
export const worthShowing = (offer) => Boolean(offer && (offer.branch || offer.fehlt || offer.commit || offer.lauf));

/**
 * Alles, was dazu dasteht.
 * @returns {{kind: "running" | "done" | "failed" | "blocked" | "ready", words: string, more: string, files: string[], output: string, page: string | null,
 *   canBegin: boolean, canCancel: boolean}} `more` steht leiser darunter
 */
export function told(offer) {
  const { branch, fehlt, seite, pruefbefehl, commit, lauf } = offer;
  const nothing = { more: "", files: [], output: "", page: null, canBegin: false, canCancel: false };
  if (isRunning(offer)) {
    const stage = stageOf(lauf);
    const words = lauf.versuch > 1 ? text("merge.again", { stage, attempt: lauf.versuch }) : stage;
    return { ...nothing, kind: "running", words, output: lauf.ausgabe, canCancel: lauf.schritt !== "pusht" };
  }
  if (commit) {
    return { ...nothing, kind: "done", words: text("merge.done", { commit: shortId(commit) }), more: lauf?.hauptordner ?? "", output: lauf?.ausgabe ?? "" };
  }
  const canBegin = Boolean(branch) && !fehlt;
  if (lauf?.satz) {
    const files = lauf.weitere ? [...lauf.dateien, text("merge.more_files", { count: lauf.weitere })] : lauf.dateien;
    return { ...nothing, kind: "failed", words: lauf.satz, more: fehlt ?? "", files, output: lauf.ausgabe, page: seite, canBegin };
  }
  if (!canBegin) return { ...nothing, kind: "blocked", words: fehlt ?? "", page: seite };
  return { ...nothing, kind: "ready", words: text(pruefbefehl ? "merge.ready" : "merge.ready_unchecked", { branch }), page: seite, canBegin };
}
