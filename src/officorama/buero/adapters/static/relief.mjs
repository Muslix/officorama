// Übergeben und frisch weitermachen: was die Karte dazu anbietet und wie weit es ist (Spec 8). Reine Logik.
// Was noch fehlt, weiß der Server und schickt es als ganze Sätze.

import { since } from "./amounts.mjs";
import { choiceName, chosenFor, sameChoice } from "./models.mjs";
import { nearlyFull } from "./spending.mjs";
import { text } from "./texts.mjs";

/** Nur dann kann das Büro prüfen, ob sie übergeben hat. */
const CHECKED = ["geschrieben", "keine"];

/** Solange sie im selben Fenster frisch weitermachen kann, wäre die Ablösung nur der längere Weg. */
const SHORTER = ["bereit", "laeuft"];

const possible = ({ steuerbar, rolle, uebergabe, frisch }, { rollen }) =>
  steuerbar && !SHORTER.includes(frisch?.schritt) && CHECKED.includes(uebergabe?.stand) && rollen.some(({ name }) => name === rolle);

/**
 * @param {string} now Zeit des Stands
 * @returns {{step: "wartet" | "bereit" | "abgeloest" | "offen", urgent?: boolean, sprache?: "de" | "en", lines?: string[], missing?: string[], hint?: string,
 *   choice?: {model: object, label: string} | null} | null} `null`: Hier geht es nicht. `offen`: Es lässt sich beginnen, `urgent` bei
 *   vollem Kontext oder wenn er sich nicht leeren ließ, `sprache`: in der sie gebeten wird. `choice`: Für die Rolle ist etwas anderes gewählt, als hier läuft
 */
export function reliefFacts(person, office, now) {
  const { abloesung: relief, zustand } = person;
  if (!relief) return possible(person, office) ? { step: "offen", sprache: office.sprache, urgent: nearlyFull(person) || person.frisch?.schritt === "gescheitert" } : null;
  const facts = { step: relief.schritt, missing: relief.fehlt, hint: relief.hinweis ?? "", choice: null };
  if (relief.schritt === "abgeloest") {
    const away = zustand === "weg";
    // Im Hintergrund hat sie kein Fenster, das er schließen könnte, und gezeigt ist das X aus.
    const over = person.terminal ? text("relief.done_terminal") : text("relief.done");
    return { ...facts, lines: [away ? text("relief.done_away") : over], hint: away ? "" : facts.hint };
  }
  if (relief.schritt === "wartet") return { ...facts, lines: [text("relief.asked_since", { since: since(relief.seit, now) }), text("relief.missing")] };
  const chosen = chosenFor(office.modelle, person.rolle);
  const model = { modell: chosen.modell, aufwand: chosen.aufwand };
  return {
    ...facts,
    lines: [text("relief.ready"), text("relief.starts_with", { model: choiceName(relief.mit) })],
    choice: sameChoice(relief.mit, model) ? null : { model, label: text("relief.use_choice", { model: choiceName(model) }) },
  };
}

/** Was statt „frei“ auf dem Schild steht, sonst leer. */
export function reliefSign({ abloesung, zustand, terminal }) {
  if (zustand !== "frei") return "";
  return { bereit: text("relief.sign_ready"), abgeloest: terminal ? text("relief.sign_done_terminal") : text("relief.sign_done") }[abloesung?.schritt] ?? "";
}
