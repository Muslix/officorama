// Was Karte, Schilder und Leiste über Helfer sagen: Codex und Unteragenten von Claude (Spec 3.12). Reine Logik.

import { ago, gigabytes, percent, since, tokens } from "./amounts.mjs";
import { staleness } from "./facts.mjs";
import { runningName } from "./models.mjs";
import { text } from "./texts.mjs";

const CODEX = "Codex";
/** So heißt die Quelle in der Schnittstelle. */
const SOURCE = "Helfer"; // kein Text: So heißt die Quelle in der Schnittstelle.
const DOING = { liest: "person.reads", schreibt: "person.writes", fuehrt_aus: "aide.runs", denkt: "person.thinks" };
const ENDED = { fertig: "aide.finished", gescheitert: "aide.broke", abgebrochen: "aide.cut" };

/** „Codex“ oder die Art des Unteragenten. */
export const helperName = ({ name }) => name || text("aide.nameless");

/** @returns {{helper: object, person: object | null, office: object} | null} `person` ist, für wen er arbeitet */
export function findHelper(state, id) {
  for (const office of state.bueros) {
    for (const person of office.personen) {
      const helper = (person.helfer ?? []).find((each) => each.id === id);
      if (helper) return { helper, person, office };
    }
    const guest = (office.gaeste ?? []).find((each) => each.id === id);
    if (guest) return { helper: guest, person: null, office };
  }
  return null;
}

/** „Codex arbeitet seit 12 min: Leuchtturm“ */
export function helperLine(helper, now) {
  const [name, task] = [helperName(helper), helper.auftrag];
  if (helper.stand === "arbeitet") return text("aide.works", { name, since: since(helper.seit, now), task });
  return text("aide.ended", { name, how: text(ENDED[helper.stand]), ago: ago(helper.beendet, now), task });
}

/** Wer gerade für eine Person arbeitet. */
export const workingHelpers = ({ helfer = [] }) => helfer.filter(({ stand }) => stand === "arbeitet");

/** Wer für eine Person arbeitet, für die Leiste: „Codex“, bei mehreren „Codex +1“; leer ohne Helfer. */
export function helpersShort(person) {
  const [first, ...rest] = workingHelpers(person).map(helperName);
  if (!first) return "";
  return rest.length ? text("aide.and_more", { name: first, count: rest.length }) : first;
}

/** Was Codex gerade braucht, steht bei der Sitzung, die ihn startete. Alles andere ist nicht einzeln zu messen, und das steht dann da. */
function load({ helper, person }) {
  if (helper.stand !== "arbeitet") return { amounts: "", note: text("aide.load_over") };
  if (helper.art !== "codex") return { amounts: "", note: person ? text("aide.load_inside", { name: person.name }) : text("aide.load_unknown") };
  const row = person?.last?.programme?.find(({ name }) => name === CODEX);
  if (!row) return { amounts: "", note: text("aide.load_unknown") };
  const together = workingHelpers(person).filter(({ art }) => art === "codex").length > 1;
  return {
    amounts: text("aide.load", { cpu: percent(row.cpu), gpu: percent(row.gpu), ram: gigabytes(row.ram_mb) }),
    note: together ? text("aide.load_together", { name: person.name }) : "",
  };
}

/** Alles für die Karte eines Helfers aus dem Stand; `null`, wenn es ihn nicht mehr gibt. Auftrag, Modell und Ergebnis kommen dazu aus `/api/helfer/<id>`. */
export function helperCard(state, id) {
  const found = findHelper(state, id);
  if (!found) return null;
  const { helper, person } = found;
  const works = helper.stand === "arbeitet";
  return {
    id,
    name: helperName(helper),
    kind: helper.art === "codex" ? text("aide.kind_codex") : text("aide.kind_claude"),
    person: person && { id: person.id, name: person.name },
    works,
    now: {
      condition: works ? text(DOING[helper.taetigkeit] ?? "person.works") : text(ENDED[helper.stand]),
      since: works ? since(helper.seit, state.zeit) : ago(helper.beendet, state.zeit),
      sentence: helper.satz,
      stale: staleness(state, SOURCE),
    },
    task: helper.auftrag,
    tokens: helper.tokens === null ? "" : tokens(helper.tokens),
    load: load(found),
    why: person ? text("aide.no_steering", { name: person.name }) : text("aide.no_steering_guest"),
  };
}

/**
 * Was auf Abruf dazukommt, in Worten.
 * @param {object | null} more die Antwort des Servers, `null`, solange sie fehlt; `ended`, ob er beim Fragen schon zu Ende war. Eine von
 *   vorher weiß nichts über sein Ergebnis.
 */
export function helperDetails(more, { works, task }) {
  return {
    task: more?.ganzer_auftrag || task,
    model: more?.modell ? runningName(more.modell) : "",
    result: more?.ergebnis ?? "",
    none: !more ? "" : works ? text("aide.no_result_yet") : more.ended ? text("aide.no_result") : "",
  };
}
