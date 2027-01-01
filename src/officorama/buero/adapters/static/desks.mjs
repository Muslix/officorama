// Pull Requests und Prüfungen (Spec 3.16): was der Server zuletzt dazu sagte, und wie es dasteht. Reine Logik.

import { ago, since } from "./amounts.mjs";
import { clock } from "./sentences.mjs";
import { text } from "./texts.mjs";

/** So oft fragt die Seite nach. Wie oft das Büro GitHub oder Forgejo fragt, entscheidet der Server. */
const FRESH = 60_000;

/** Was zu den Büros bekannt ist. Gefragt wird nur nach verbundenen und nur, solange das Fenster zu sehen ist. */
export class Desks {
  #known = new Map();
  #world;

  /**
   * @param {object} world
   * @param {(office: string) => Promise<{answer: object | null, trouble: string | null}>} world.ask
   * @param {() => number} world.now
   * @param {() => boolean} world.visible ob das Fenster zu sehen ist
   * @param {() => void} world.changed
   */
  constructor(world) {
    this.#world = world;
  }

  /** @returns {{answer: object | null, trouble: string | null}} was zuletzt kam; `answer` ist `null`, solange nichts da ist */
  of(office) {
    return this.#known.get(office) ?? { answer: null, trouble: null };
  }

  /** Bei jedem Stand. @param {object[]} offices */
  look(offices) {
    for (const { id, git } of offices) if (git?.verbunden && this.#due(id, true)) this.refresh(id, true);
  }

  /** Für die offene Ansicht: auch, wenn das Büro nicht verbunden ist. */
  peek({ id, git }) {
    if (this.#due(id, git.verbunden)) this.refresh(id, git.verbunden);
  }

  /** Fragt sofort, auch wenn noch eine Antwort aussteht. @param {boolean} [connected] was der Stand dabei über das Büro sagt */
  async refresh(office, connected = this.#known.get(office)?.connected) {
    const turn = (this.#known.get(office)?.turn ?? 0) + 1;
    this.#known.set(office, { ...this.of(office), turn, connected, waiting: true, at: this.#world.now() });
    const { answer, trouble } = await this.#world.ask(office);
    const known = this.#known.get(office);
    // Nur die letzte Antwort zählt. Klappt es nicht, bleibt das Alte stehen.
    if (known.turn !== turn) return;
    this.#known.set(office, { ...known, waiting: false, answer: answer ?? known.answer, trouble });
    this.#world.changed();
  }

  /**
   * Auch gleich, wenn der Stand inzwischen etwas anderes sagt, etwa aus einem zweiten Fenster. Nie, solange eine Antwort aussteht: Ein
   * langsamer Dienst belegte sonst alle Verbindungen, die der Browser zum Büro öffnet. Und nie bei verdecktem Fenster, auch nicht für die
   * offene Ansicht: Das ist dem Nutzer zugesagt, bevor er verbindet.
   */
  #due(office, connected) {
    if (!this.#world.visible()) return false;
    const known = this.#known.get(office);
    if (!known) return true;
    return !known.waiting && (known.connected !== connected || this.#world.now() - known.at >= FRESH);
  }
}

const CHECKS = { laeuft: "desk.running", gruen: "desk.green", rot: "desk.red_unnamed", abgebrochen: "desk.cancelled" };
const SHORT = { laeuft: "desk.running_short", gruen: "desk.green_short", rot: "desk.red_short", abgebrochen: "desk.cancelled_short" };
const APPROVALS = { erteilt: "desk.approval_given", steht_aus: "desk.approval_pending", abgelehnt: "desk.approval_refused" };
const TONES = { gruen: "good", rot: "bad" };

/** Der Server ohne Schema, wie man ihn kennt. */
export const hostOf = (server) => server.replace(/^https?:\/\//, "");

/** Was an einem Pull Request steht, das Wichtigste zuerst. @returns {{id: string, words: string, tone: "" | "good" | "bad" | "yours"}[]} */
export function marks({ pruefungen: { stand, rot }, konflikt, freigabe, entwurf, wartet_auf_dich: yours }) {
  return [
    yours && { id: "yours", words: text("desk.waits"), tone: "yours" },
    entwurf && { id: "draft", words: text("desk.draft"), tone: "" },
    konflikt && { id: "conflict", words: text("desk.conflict"), tone: "bad" },
    { id: "checks", words: rot.length ? text("desk.red", { names: rot.join(", ") }) : text(CHECKS[stand] ?? "desk.no_checks"), tone: TONES[stand] ?? "" },
    freigabe && { id: "approval", words: text(APPROVALS[freigabe]), tone: { erteilt: "good", abgelehnt: "bad" }[freigabe] ?? "" },
  ].filter(Boolean);
}

/** Je Pull Request eine Zeile. Die Person ist, wer hier im Büro an seinem Branch sitzt, sonst der Name beim Dienst. */
export function requests({ stand }, office, now) {
  return stand.pull_requests.map((each) => {
    const person = office.personen.find(({ id }) => id === each.person) ?? null;
    const who = person?.name ?? each.von;
    return {
      id: String(each.nummer),
      title: each.titel,
      number: `#${each.nummer}`,
      page: each.seite,
      branch: each.branch,
      person,
      by: who ? text("desk.by", { who, since: since(each.seit, now) }) : since(each.seit, now),
      marks: marks(each),
    };
  });
}

/** Die letzten Commits auf dem Hauptbranch mit ihren Prüfungen. */
export const runs = ({ stand }, now) => stand.laeufe.map(({ commit, satz, zeit, pruefungen, seite }) => ({
  id: commit,
  title: satz,
  page: seite,
  when: ago(zeit, now),
  state: text(SHORT[pruefungen.stand] ?? "desk.none_short"),
  tone: TONES[pruefungen.stand] ?? "",
  failed: pruefungen.rot.join(", "),
}));

/** Was statt einer Liste dasteht; leer, wenn etwas offen ist. */
export const nothingOpen = ({ stand }) => (stand.offen ? "" : text(stand.je ? "desk.none_open" : "desk.direct"));

/** Der Reiter nennt, wie viele offen sind. */
export const tabName = (answer) => (answer?.verbunden && answer.stand?.offen ? text("desk.tab_count", { number: answer.stand.offen }) : text("desk.tab"));

/** Was der Nutzer liest, bevor er zustimmt: wohin etwas geht und was. */
export const terms = ({ art, server, projekt }) => text(art === "github" ? "desk.sent_github" : "desk.sent_forgejo", { server: hostOf(server), project: projekt });

/** Von wann das ist, was dasteht. */
export const freshness = ({ gelesen }) => (gelesen ? text("desk.as_of", { time: clock(gelesen) }) : "");
