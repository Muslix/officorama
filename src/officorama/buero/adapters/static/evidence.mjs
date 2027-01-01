// Der Nachweis an einer abgegebenen Karte (Spec 3.9), für den, der prüft. Reine Logik.

import { shortId } from "./merging.mjs";
import { text } from "./texts.mjs";

const WITHOUT = {
  commit: "evidence.without_commit", nicht_committet: "evidence.without_clean", push: "evidence.without_push",
  befehl: "evidence.without_quiet", pruefung: "evidence.without_proof",
};
const UNSURE = { git: "evidence.unsure_git", geteilt: "evidence.unsure_shared", befehle: "evidence.unsure_commands", hereingeholt: "evidence.unsure_merged" };

/**
 * Was davon zu zeigen ist, solange jemand danach urteilt oder noch nachsieht.
 * @param {object} card @param {{id: string}[]} [arrived] was sie beim Abgeben auch anhängte: Das steht schon unter „Zum Prüfen“
 * @returns {{proof: string, media: object[], size: string, commits: {id: string, title: string}[], more: string, without: string[], reason: string, unsure: string[]} | null}
 */
export function evidenceOf({ spalte, nachweis, abgegeben }, arrived = []) {
  if (!nachweis || !["pruefen", "fertig"].includes(spalte)) return null;
  const { geprueft, grund, ohne, unklar, commits, anzahl, geaendert, medien = [] } = nachweis;
  const size = [abgegeben?.branch && text("evidence.on_branch", { branch: abgegeben.branch }), text("evidence.size", { commits: anzahl, files: geaendert })];
  return {
    proof: geprueft,
    media: medien.filter(({ id }) => !arrived.some((each) => each.id === id)),
    size: anzahl ? size.filter(Boolean).join(" · ") : "",
    commits: commits.map(({ commit, titel }) => ({ id: shortId(commit), title: titel })),
    more: anzahl > commits.length ? text("evidence.more", { count: anzahl - commits.length }) : "",
    without: ohne.map((each) => text(WITHOUT[each])),
    reason: grund ? text("evidence.reason", { text: grund }) : "",
    unsure: unklar.map((each) => text(UNSURE[each])),
  };
}
