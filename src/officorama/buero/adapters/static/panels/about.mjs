// Was das Büro über einen Eintrag der Mediathek weiß, mit „Im Ordner zeigen“ und „Pfad kopieren“. Steht rechts neben einem Bild und neben den Klängen.

import { mediaDetails, mediaMentions, revealFile } from "../actions.mjs";
import { moment } from "../amounts.mjs";
import { button, create, keyed, once, refill, say, sayingButton, write } from "../dom.mjs";
import { committed, dimensions, wholePath } from "../media.mjs";
import { fileSize } from "../steering.mjs";
import { text } from "../texts.mjs";
import { verdictPart } from "./verdict.mjs";

/**
 * @param {object} actions
 * @param {{fetch: typeof fetch, token: string}} actions.server
 * @param {(words: string) => Promise<void>} actions.copy
 * @param {() => Promise<void>} actions.judged der Nutzer hat ein Urteil gemerkt
 * @param {(office: string, place: {card?: number, question?: object}) => void} actions.toBoard öffnet eine Karte oder Frage, in der er vorkommt
 * @param {object | null} [actions.marker] siehe `verdictPart`
 */
export function aboutPart({ server, copy, judged, toBoard, marker = null }) {
  let [office, entry, file] = [null, null, null];
  let around = { now: "", groups: [] };
  /** Maße und Dauer, wenn nur der Browser sie kennt. */
  let measures = null;
  /** Was erst nachgesehen werden musste, und wofür. */
  let [details, asked] = [null, ""];
  let turn = 0;
  /** Bis die Antwort auf die letzte Frage da ist. */
  let looking = null;

  const facts = create("dl");
  facts.tabIndex = 0;
  const reveal = sayingButton("media.reveal", "choice", () => once(reveal, async () => {
    const { trouble } = await revealFile(server, office.id, entry.id, file.id);
    tell(trouble ?? "", Boolean(trouble));
  }));
  const path = sayingButton("media.copy_path", "choice", () => once(path, async () => {
    const known = details?.dateien.find(({ id }) => id === file.id);
    if (!known) return;
    try {
      await copy(wholePath(office.ordner, known.pfad));
      tell(text("media.copied"));
    } catch {
      tell(text("media.not_copied"), true);
    }
  }));
  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const press = create("div", "", "press");
  press.append(reveal, path);
  const root = create("section", "", "side");
  const verdict = verdictPart({ server, changed: judged, marker });
  /** Karten und Fragen vom Board, in denen er vorkommt. */
  const named = create("section", "", "mentions");
  const places = create("ul");
  named.append(say(create("h4"), { text: "exhibits.mentioned" }), places);
  named.hidden = true;
  root.append(verdict.root, facts, named, press, said);

  function showMentions({ karten: cards, fragen: questions }) {
    named.hidden = !cards.length && !questions.length;
    refill(places, [office.id, cards, questions], () => [
      ...cards.map(({ nummer, titel }) => [text("exhibits.in_card", { number: String(nummer), title: titel }), { card: nummer }]),
      ...questions.map((question) => [text("exhibits.in_question", { number: String(question.nummer), question: question.frage }), { question }]),
    ].map(([words, place]) => {
      const line = create("li");
      line.append(button(words, "link", () => toBoard(office.id, place)));
      return line;
    }));
  }

  function tell(words, trouble = false) {
    write(said, words);
    said.classList.toggle("trouble", trouble);
  }

  function describe() {
    const known = details?.dateien.find(({ id }) => id === file.id);
    const made = details?.commit;
    const measured = dimensions(known?.breite ?? measures?.[0], known?.hoehe ?? measures?.[1]);
    const lasts = known?.dauer ?? measures?.[2];
    const { now, groups } = around;
    const rows = [
      ["media.group", groups.find(({ eintraege }) => eintraege.some(({ id }) => id === entry.id))?.name],
      ["media.measures", measured],
      ["media.lasts", lasts ? text("media.seconds", { count: Math.max(0.1, Math.round(lasts * 10) / 10) }) : ""],
      ["media.size", fileSize(file.groesse)],
      ["media.changed", text("time.clock", { time: moment(file.geaendert, now) })],
      ["media.commit", details && committed(office, details, now)],
      ["media.state", made && details.uncommittet ? text("media.uncommitted") : ""],
      ["media.source", details?.quelle],
      ["media.licence", details?.lizenz],
      ["media.path", known?.pfad],
    ].filter(([, value]) => value).map(([id, value]) => ({ id, value }));
    keyed(facts, rows, () => {
      const row = create("div");
      row.append(create("dt"), create("dd"));
      return row;
    }, (row, { id, value }) => {
      write(row.children[0], text(id));
      write(row.children[1], value);
    });
    path.ariaDisabled = known ? null : "true";
    verdict.show(office, entry, now, details?.frueher ?? []);
  }

  async function look() {
    const mine = ++turn;
    // Kam nur ein Urteil dazu, bleibt stehen, was da steht.
    if (details?.id !== entry.id) {
      details = null;
      named.hidden = true;
    }
    mediaMentions(server, office.id, entry.id).then(({ answer }) => mine === turn && entry && showMentions(answer ?? { karten: [], fragen: [] }));
    const { answer, trouble } = await mediaDetails(server, office.id, entry.id);
    if (mine !== turn || !entry) return;
    details = answer;
    if (trouble) tell(trouble, true);
    describe();
  }

  return {
    root,
    /** @param {{now: string, groups: object[]}} place @param {number[] | null} [known] Breite, Höhe und bei einem Film die Dauer in Sekunden, aus dem Browser */
    show(here, next, chosen, place, known = null) {
      if (entry?.id !== next.id) tell("");
      [office, entry, file, around, measures] = [here, next, chosen, place, known];
      const key = JSON.stringify([office.id, entry.id, entry.geaendert, entry.stempel, entry.urteil]);
      if (asked !== key) {
        asked = key;
        looking = look();
      }
      describe();
    },
    /** Wie lange der gezeigte Klang dauert, in Sekunden; `null`, wenn es niemand weiß. @param {string} id seine Datei */
    async lasts(id) {
      await looking;
      return details?.dateien.find((each) => each.id === id)?.dauer ?? null;
    },
    /** Der Nutzer will doch keine Stelle wählen. */
    stop: verdict.stop,
    leave() {
      verdict.leave();
      turn += 1;
      [entry, file, details, measures, asked] = [null, null, null, null, ""];
    },
  };
}
