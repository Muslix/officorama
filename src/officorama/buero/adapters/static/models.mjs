// Modell und Aufwand: wie sie heißen, was für wen gewählt ist und ob es schon gilt (Spec 4 und 8). Reine Logik.

import { text } from "./texts.mjs";

/** Gilt, wo der Nutzer nichts gewählt hat. Diese Listen kennt auch der Server. */
export const PRESET = { modell: "opus", aufwand: "xhigh" };

/** `why` ist der Schlüssel des Satzes, wofür es gut ist. */
export const MODELS = {
  opus: { name: "Opus", why: "model.opus" },
  sonnet: { name: "Sonnet", why: "model.sonnet" },
  haiku: { name: "Haiku", why: "model.haiku" },
  fable: { name: "Fable", why: "model.fable" },
};

/** Je Stufe der Schlüssel des Satzes, wofür sie gut ist. */
export const EFFORTS = {
  low: "model.low",
  medium: "model.medium",
  high: "model.high",
  xhigh: "model.xhigh",
  max: "model.max",
};

/** Datum und Größe des Kontexts gehören nicht zum Namen. */
const bare = (id) => id.replace(/\[\w+\]$/, "").replace(/-\d{8}$/, "");

/** Aus `claude-opus-5-6` werden Familie und Version, aus einem Namen wie `opus` nur die Familie. */
function parts(id) {
  if (Object.hasOwn(MODELS, id)) return { family: id, version: "" };
  const [, family, version] = /^claude-([a-z]+)-(\d+(?:-\d+)?)$/.exec(bare(id)) ?? [];
  return Object.hasOwn(MODELS, family ?? "") ? { family, version: version.replace("-", ".") } : { family: null, version: "" };
}

/** „Opus 5.6“; was sich nicht lesen lässt, steht da, wie es heißt. */
export function modelName(id) {
  const { family, version } = parts(id);
  return family ? [MODELS[family].name, version].filter(Boolean).join(" ") : id;
}

const together = (model, effort) => [model, effort].filter(Boolean).join(", ");
/** „Sonnet 5.6, medium“ @param {{kennung: string, aufwand: string | null}} running was laut Protokoll läuft */
export const runningName = ({ kennung, aufwand }) => together(modelName(kennung), aufwand);
/** @param {{modell: string, aufwand: string}} choice was der Nutzer gewählt hat */
export const choiceName = ({ modell, aufwand }) => together(modelName(modell), aufwand);

export const sameChoice = (one, other) => one.modell === other.modell && one.aufwand === other.aufwand;

/** Was für eine Rolle gewählt ist. Ohne eigene Wahl und ohne Rolle gilt die für alle. */
export const chosenFor = ({ alle, rollen }, role) => rollen.find(({ rolle }) => rolle === role) ?? alle;

/** Ob im ganzen Büro schon genau das gilt. */
export const forEveryone = ({ alle, rollen }, choice) => !rollen.length && sameChoice(alle, choice);

/** Welche Version je Familie zuletzt wirklich lief: zuerst in diesem Büro, sonst in einem anderen. */
export function versions(offices, current) {
  const own = offices.filter(({ id }) => id === current);
  const seen = [...own, ...offices.filter(({ id }) => id !== current)].flatMap(({ modelle }) => modelle.zuletzt).map(parts);
  return Object.fromEntries(Object.keys(MODELS).map((name) => [name, seen.find(({ family }) => family === name)?.version ?? ""]));
}

/** Ob eine Sitzung mit einem anderen Modell läuft oder lief als gewählt. Dann liest sie ihren Verlauf einmal neu ein. */
export const otherModel = (id, { modell }) => (Object.hasOwn(MODELS, modell) ? parts(id).family !== modell : bare(id) !== bare(modell));

/** Opus 4.6 und Sonnet 4.6 kennen `xhigh` nicht. Claude Code nimmt dann die Stufe darunter. */
const reached = (id, effort) => (effort === "xhigh" && /-(opus|sonnet)-4-6$/.test(bare(id)) ? "high" : effort);
/** Steht kein Aufwand im Protokoll, kennt das Modell keine Stufen. */
const otherEffort = ({ kennung, aufwand }, choice) => Boolean(aufwand) && aufwand !== reached(kennung, choice.aufwand);

/** Für das Schild: was läuft, wenn es nicht die Voreinstellung ist, sonst leer. */
export function unusual({ modell, zustand }) {
  if (!modell || zustand === "weg" || !(otherModel(modell.kennung, PRESET) || otherEffort(modell, PRESET))) return "";
  const { family } = parts(modell.kennung);
  return together(family ? MODELS[family].name : modell.kennung, modell.aufwand);
}

/** Was die Karte sagt: was läuft, was gewählt ist und wie es sofort ginge. */
export function modelFacts({ modell: running, zustand, rolle }, { modelle }) {
  const chosen = chosenFor(modelle, rolle);
  const choice = choiceName(chosen);
  const away = zustand === "weg";
  const facts = { running: running ? runningName(running) : "", away, chosen: "", commands: [] };
  if (!running) return { ...facts, chosen: text("model.chosen", { choice }) };
  const [model, effort] = [otherModel(running.kennung, chosen), otherEffort(running, chosen)];
  if (!model && !effort) return facts;
  const commands = [model && `/model ${chosen.modell}`, effort && `/effort ${chosen.aufwand}`].filter(Boolean);
  if (!away) return { ...facts, chosen: text("model.chosen_next", { choice }), commands };
  return { ...facts, chosen: model ? text("model.chosen_reread", { choice }) : text("model.chosen_resume", { choice }) };
}
