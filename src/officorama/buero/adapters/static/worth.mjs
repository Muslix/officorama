// Ob sich die Meetings lohnen, in Worten (Spec 6): was das letzte kostete, was die letzten drei brachten und ob das Büro vorschlägt, seltener zu tagen. Reine Logik.

import { tokens } from "./amounts.mjs";
import { list, text } from "./texts.mjs";

const RARER = { woche: "meeting.rarer_week", knopf: "meeting.rarer_button" };

/** Was fehlt, ist nicht messbar und nie 0. */
function cost({ gemessen, verbrauch }) {
  if (!gemessen) return text("meeting.cost_soon");
  return verbrauch === null ? text("meeting.cost_unknown") : text("meeting.cost", { amount: tokens(verbrauch) });
}

function sum({ meetings, gemessen, verbrauch, nicht_messbar: unknown }) {
  const numbers = list(meetings.map(String));
  if (!gemessen) return text("meeting.sum_soon", { numbers });
  if (verbrauch === null) return text("meeting.sum_unknown", { numbers });
  const amount = tokens(verbrauch);
  return unknown ? text("meeting.sum_partly", { numbers, amount, count: unknown }) : text("meeting.sum", { numbers, amount });
}

/** Was noch nicht messbar ist, steht für sich: Es half weder, noch half es nicht. */
function effects({ geholfen: helped, nicht_geholfen: failed, offen: open }) {
  const total = helped + failed;
  if (!total) return open ? text("meeting.open_all", { count: open }) : text("meeting.effects_none");
  const judged = !failed ? text("meeting.helped_all", { count: helped })
    : helped ? text("meeting.helped_some", { count: helped, total })
    : text("meeting.helped_none", { count: failed });
  return open ? `${judged} ${text("meeting.open_more", { count: open })}` : judged;
}

/** @param {{letztes: object | null, bilanz: object | null}} facts vom Server */
export const worth = ({ letztes: last, bilanz: found }) => ({
  /** Steht unter dem letzten Meeting; `null`, solange am Board keines gehalten ist. */
  cost: last && cost(last),
  /** Erst nach dreien. */
  sum: found && `${sum(found)} ${effects(found)}`,
  /** Der Rhythmus, den das Büro vorschlägt, und nach welchem Meeting. */
  rarer: found?.seltener ? { rhythm: found.seltener, name: text(RARER[found.seltener]), after: found.meetings.at(-1) } : null,
});
