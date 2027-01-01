// Die Szenen eines Gebäudes (Spec 3.11): welche Bilder nacheinander dran sind, bei der Arbeit nach Fortschritt, im Leerlauf ausgelost. Reine Logik.

import { hasPicture } from "./media.mjs";
import { REST } from "./sprites.mjs";
import { text } from "./texts.mjs";

/** @typedef {{von: number, bilder: number, zustand: number | null, gewicht: number, wiederholen: boolean, pause: [number, number], klaenge: {bild: number, name: string}[]}} Part */
/** @typedef {{ab: number, einstieg: Part | null, schleifen: Part[], szenen: Part[], einlagen: Part[]}} Stage */
/** @typedef {{leerlauf: Part[], stufen: Stage[], zustaende: object | null}} Scenes */
/**
 * Was gerade läuft. `frames` und `states` sind gleich lang; ein Bild `null` heißt: nichts zu zeichnen. `rest` ist die Pause danach in Sekunden.
 * `along` hat nur der ganze Vorgang: je Bild, bei welchem Fortschritt und in welcher Stufe es liegt.
 * @typedef {{kind: string, stage: number, frames: (number | null)[], states: (number | null)[], sounds: {bild: number, name: string}[], rest: number, along?: {progress: number, stage: number, kind: string}[]}} Stretch
 */

/** So oft kommt statt der Schleife eine Einlage. */
const SELDOM = 1 / 6;
/** So lange bleibt der ganze Vorgang mindestens bei einer Schleife, in Sekunden. */
const DWELLS = 2;

/** Welche Stufe bei diesem Fortschritt dran ist. Die erste ist der Leerlauf: Bei 0 wird nicht gearbeitet. @param {Stage[]} stages @param {number} progress 0 bis 1 */
export const stageAt = (stages, progress) => (progress > 0 ? Math.max(0, stages.findLastIndex(({ ab }, index) => index > 0 && ab <= progress)) : 0);

/** Was sich einzeln ansehen lässt. @param {Scenes} scenes @returns {{id: string, kind: string, stage: number, number: number, part: Part}[]} */
export function choices({ leerlauf, stufen }) {
  const listed = (parts, kind, stage) => parts.map((part, index) => ({ id: `${kind}-${stage}-${index}`, kind, stage, number: index + 1, part }));
  return [
    ...listed(leerlauf, "clip", 0),
    ...stufen.flatMap(({ schleifen, szenen, einlagen }, stage) => [...listed(szenen, "scene", stage), ...listed(schleifen.slice(1), "other", stage), ...listed(einlagen, "gag", stage)]),
  ];
}

/** Die nächste nach Gewicht. Wer nicht zweimal hintereinander darf, setzt aus, wenn es andere gibt. */
export function drawn(parts, last, random) {
  const allowed = parts.filter((part) => part !== last || part.wiederholen);
  const pool = allowed.length ? allowed : parts;
  let left = random() * pool.reduce((sum, { gewicht }) => sum + gewicht, 0);
  return pool.find(({ gewicht }) => (left -= gewicht) < 0) ?? pool[0];
}

const stretch = (part, kind, stage, rest) => ({
  kind, stage, frames: Array.from({ length: part.bilder }, (_, index) => part.von + index), states: Array(part.bilder).fill(part.zustand), sounds: part.klaenge, rest,
});
const BLANK = { frames: [null], states: [null], sounds: [] };

/** Der ganze Vorgang am Stück: je Stufe der Einstieg und ihre Schleife oder jede ihrer Szenen einmal. Ohne Stufen sind es alle Szenen im Leerlauf. @param {Scenes} scenes @returns {Stretch} */
export function reel({ leerlauf, stufen }, fps) {
  const stages = stufen.length ? stufen : [{ ab: 0, einstieg: null, schleifen: [], szenen: leerlauf, einlagen: [] }];
  const all = { kind: "whole", stage: 0, frames: [], states: [], sounds: [], rest: 0, along: [] };
  stages.forEach(({ ab, einstieg, schleifen: [loop], szenen }, stage) => {
    const parts = [...(einstieg ? [[einstieg, "intro"]] : []), ...szenen.map((part) => [part, "scene"])];
    if (loop && !szenen.length) for (let count = 0; count < DWELLS * fps; count += loop.bilder) parts.push([loop, "loop"]);
    const begin = all.frames.length;
    for (const [part, kind] of parts) {
      const { frames, states, sounds } = stretch(part, kind, stage, 0);
      all.sounds.push(...sounds.map(({ bild, name }) => ({ bild: all.frames.length + bild, name })));
      all.along.push(...frames.map(() => ({ kind, stage })));
      all.frames.push(...frames);
      all.states.push(...states);
    }
    const [until, count] = [stages[stage + 1]?.ab ?? 1, all.frames.length - begin];
    all.along.slice(begin).forEach((each, index) => (each.progress = ab + (until - ab) * (index / count)));
  });
  return all.frames.length ? all : { ...all, ...BLANK, along: [{ kind: "loop", stage: 0, progress: 0 }] };
}

/**
 * Was wann läuft: wie im Spiel (nach Fortschritt, im Leerlauf ausgelost), eine Szene für sich immer wieder oder der ganze Vorgang einmal.
 * @param {Scenes} scenes
 * @param {() => number} [random]
 */
export function course(scenes, fps, random = Math.random) {
  const { leerlauf, stufen } = scenes;
  let [mode, only, progress, stage] = ["game", null, 0, 0];
  /** @type {Part | null} */
  let last = null;
  /** @type {Stretch} */
  let now = following();

  function taken(part, kind) {
    last = part;
    const [least, most] = part.pause;
    return stretch(part, kind, stage, least + random() * (most - least));
  }

  function following() {
    const { einstieg = null, schleifen = [], szenen = [], einlagen = [] } = stufen[stage] ?? {};
    if (szenen.length) return taken(drawn(szenen, last, random), "scene");
    if (stage === 0 && leerlauf.length) return taken(drawn(leerlauf, last, random), "clip");
    if (einlagen.length && schleifen.includes(last) && random() < SELDOM) return taken(drawn(einlagen, last, random), "gag");
    if (schleifen.length) return taken(drawn(schleifen, last, random), "loop");
    // Ohne Schleife bleibt stehen, womit der Einstieg endet.
    return { kind: "loop", stage, rest: 0, ...BLANK, ...(einstieg && { frames: [einstieg.von + einstieg.bilder - 1], states: [einstieg.zustand] }) };
  }

  return {
    get now() {
      return now;
    },
    /** Welche Szene für sich läuft, sonst `null`. */
    get only() {
      return only;
    },
    get mode() {
      return mode;
    },
    /** @param {number} frame das wievielte Bild gerade dran ist */
    at: (frame) => now.along?.[frame] ?? { progress, stage: now.stage, kind: now.kind },
    /** Wie im Spiel. Weiter geht es mit dem Einstieg der Stufe, zurück gleich mit ihrer Schleife. @returns {boolean} ob jetzt etwas anderes läuft */
    goTo(value) {
      const next = stageAt(stufen, value);
      const [same, forward] = [mode === "game" && next === stage, next > stage];
      [mode, only, progress, stage] = ["game", null, value, next];
      if (same) return false;
      last = null;
      now = forward && stufen[stage].einstieg ? stretch(stufen[stage].einstieg, "intro", stage, 0) : following();
      return true;
    },
    /** Diese Szene immer wieder, ohne auf das Los zu warten. */
    play(id) {
      const found = choices(scenes).find((each) => each.id === id);
      if (!found) return;
      [mode, only] = ["one", id];
      now = stretch(found.part, found.kind, found.stage, found.kind === "other" ? 0 : REST);
    },
    whole() {
      [mode, only, progress, stage] = ["whole", null, 0, 0];
      now = reel(scenes, fps);
    },
    /** Was lief, ist zu Ende. Nach dem ganzen Vorgang ruht das Gebäude wieder. */
    next() {
      if (mode === "one") return;
      mode = "game";
      now = following();
    },
  };
}

/** Welche Klänge fällig sind, wenn der Ablauf von einem Bild zu einem anderen geht. @param {number} from ausgenommen @param {number} to eingeschlossen @returns {string[]} */
export const due = ({ sounds }, from, to) => sounds.filter(({ bild }) => bild > from && bild <= to).map(({ name }) => name);

/** Die Datei zu einem Klang aus der JSON: So heißt sie, mit oder ohne Endung, oder so heißen ihre Varianten. */
export function soundFile(groups, name) {
  const wanted = name.toLowerCase().split("/").at(-1);
  const entries = groups.flatMap(({ eintraege }) => eintraege).filter(({ art }) => art === "klang");
  const named = (file) => [file.name.toLowerCase(), file.name.toLowerCase().replace(/\.\w+$/, "")].includes(wanted);
  return entries.flatMap(({ dateien }) => dateien).find(named) ?? entries.find((entry) => entry.name.toLowerCase() === wanted)?.dateien[0] ?? null;
}

const stageName = (stage) => (stage ? text("scene.stage", { number: stage }) : text("scene.idle"));
/** „Stufe 2, Einlage 1“ */
export const choiceName = ({ kind, stage, number }) => (kind === "clip" ? text("scene.clip", { number }) : text(KINDS[kind], { stage: stageName(stage), number }));
const KINDS = { scene: "scene.scene", other: "scene.other", gag: "scene.gag" };
/** „Stufe 2, Einstieg“ */
export const runningName = ({ kind, stage }) => (Object.hasOwn(RUNNING, kind) ? text(RUNNING[kind], { stage: stageName(stage) }) : stageName(stage));
const RUNNING = { intro: "scene.runs_intro", scene: "scene.runs_scene", gag: "scene.runs_gag", clip: "scene.runs_scene" };

const TABS = [["", "scene.tab_rest"], ["_build", "scene.tab_build"], ["_work", "scene.tab_work"]];
/** Ruhe, Bau und Arbeit eines Gebäudes, wenn es mindestens zwei davon gibt. @returns {{id: string, entry: string, words: string}[]} */
export function family(groups, entry) {
  const group = groups.find(({ eintraege }) => eintraege.some(({ id }) => id === entry.id));
  const beside = (group?.eintraege ?? []).filter((each) => each.ordner === entry.ordner && hasPicture(each));
  const base = entry.name.toLowerCase().replace(/_(build|work)$/, "");
  const found = TABS.flatMap(([suffix, words]) => {
    const there = beside.find(({ name }) => name.toLowerCase() === base + suffix);
    return there ? [{ id: words, entry: there.id, words: text(words) }] : [];
  });
  return found.length > 1 ? found : [];
}
