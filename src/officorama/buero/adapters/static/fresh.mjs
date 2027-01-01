// Nach der Karte frisch weitermachen: was die Karte einer Person dazu sagt und anbietet (Spec 8). Reine Logik.
// Was noch fehlt und warum etwas nicht ging, schickt der Server als ganze Sätze.

import { since, tokens } from "./amounts.mjs";
import { text } from "./texts.mjs";

/** Wie es im Büro nach jeder Karte weitergeht, in der Reihenfolge der Auswahl. */
export const WAYS = ["aus", "fragen", "von_selbst"];

const STEPS = {
  wartet: ({ karte, fehlt }) => ({ lines: [...handedIn(karte), text("fresh.missing")], missing: fehlt }),
  bereit: (fresh) => ({ lines: [...handedIn(fresh.karte), ...unclear(fresh), ready(fresh)], hint: follows(fresh), ...offers(fresh) }),
  von_hand: (fresh) => ({ lines: [...handedIn(fresh.karte), ...unclear(fresh), fresh.unklar ? text("fresh.by_hand_unclear") : text("fresh.by_hand")] }),
  laeuft: () => ({ lines: [text("fresh.running")] }),
  gescheitert: (fresh) => ({
    lines: [text("fresh.failed", { reason: fresh.warum }), ...unclear(fresh), text("fresh.instead")],
    missing: fresh.fehlt,
    ...(fresh.fehlt.length ? {} : offers({ ...fresh, behalten: null })),
  }),
  frisch: ({ zeit, tokens: before, davor }, now) => ({
    lines: [before === null ? text("fresh.done", { since: since(zeit, now) }) : text("fresh.done_from", { since: since(zeit, now), tokens: tokens(before) })],
    hint: davor ? text("fresh.kept") : "",
  }),
  weiter: ({ zeit, naechste }, now) => ({ lines: [text("fresh.went_on", { since: since(zeit, now), number: naechste })] }),
};

const handedIn = (card) => (card === null ? [] : [text("fresh.handed_in", { number: card })]);
/** Uncommittetes, das von ihr sein kann: Ob es das ist, weiß nur der Nutzer. */
const unclear = ({ unklar }) => (unklar ? [unklar] : []);
function ready({ behalten, unklar }) {
  if (behalten) return text("fresh.keeps", { reason: behalten });
  return unklar ? text("fresh.ready_unclear") : text("fresh.ready");
}
const follows = ({ naechste }) => (naechste === null ? text("fresh.nothing_next") : text("fresh.next", { number: naechste }));

/** Der erste ist der, zu dem das Büro rät. Ohne nächste Karte gibt es im selben Gespräch nichts zu tun. */
function offers({ behalten, naechste }) {
  const fresh = { fresh: true, label: text("fresh.start") };
  const same = { fresh: false, label: text("fresh.same") };
  if (naechste === null) return { buttons: [fresh] };
  return { buttons: behalten ? [same, fresh] : [fresh, same] };
}

/**
 * @param {string} now Zeit des Stands
 * @returns {{step: string, lines: string[], missing: string[], hint: string, buttons: {fresh: boolean, label: string}[], talk: string | null} | null}
 *   `null`: Es gibt nichts zu sagen. `talk`: Dieses frühere Gespräch lässt sich jetzt wieder öffnen
 */
export function freshFacts({ frisch: fresh, zustand }, now) {
  if (!fresh) return null;
  const facts = { step: fresh.schritt, missing: [], hint: "", buttons: [], talk: null, ...STEPS[fresh.schritt](fresh, now) };
  // Solange sie da ist, liefe es doppelt: dieselbe Rolle an derselben Karte.
  if (zustand !== "weg" || !fresh.davor) return facts;
  return { ...facts, lines: [text("fresh.earlier")], hint: "", talk: fresh.davor };
}

/** Was statt „frei“ auf dem Schild steht, sonst leer. */
export function freshSign({ frisch: fresh, zustand }) {
  if (zustand !== "frei") return "";
  return { bereit: text("fresh.sign_ready"), laeuft: text("fresh.sign_running"), gescheitert: text("fresh.sign_failed") }[fresh?.schritt] ?? "";
}
