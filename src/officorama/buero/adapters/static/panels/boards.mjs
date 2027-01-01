// Die beiden Tafeln groß, über dem Raum: Aufgabenwand und schwarzes Brett. Beide zeigen, was am Board hängt (Spec 3.9).

import { button, create, sayingButton, write } from "../dom.mjs";
import { staleness } from "../facts.mjs";
import { offers } from "../founding.mjs";
import { blankness, invitation } from "../moving.mjs";
import { decisionNote } from "../team.mjs";
import { text } from "../texts.mjs";
import { kanbanPart } from "./kanban.mjs";
import { knowledgePart } from "./knowledge.mjs";

/** Warum hier noch gar nichts steht, auch kein leeres Board. */
const missing = (office) => (!office ? text("view.no_office") : office.board ? "" : text("kanban.unread"));

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {object} actions
 * @param {(person: string) => void} actions.pick
 * @param {() => void} actions.close
 * @param {() => void} actions.move öffnet die Ansicht zum Übernehmen
 * @param {() => void} actions.repeat öffnet die wiederkehrenden Karten
 * @param {object} actions.kanban siehe `kanbanPart`
 */
export function tasksView(panel, { pick, close, move, repeat, kanban }) {
  const { head, body, show } = frame(panel, () => text("tasks.title"), close);
  const cards = kanbanPart({ ...kanban, pick });
  body.append(cards.root);
  const way = button("", "quiet-button", move);
  const repeating = sayingButton({ text: "recurring.open", title: "recurring.open_hint" }, "quiet-button", repeat);
  head.append(way, repeating);

  return {
    /** Das Büro steht schon da. */
    openCard: cards.open,
    showQuestion: cards.showQuestion,
    /** Was hier spielt, hört auf, sobald es niemand mehr sieht. */
    leave: kanban.questions.exhibits.leave,
    show(state, { office }) {
      const onBoard = Boolean(office?.board);
      const blank = onBoard ? blankness(office) : "";
      const why = blank ? [blank, offers(state, office) && text("view.set_up_team")].filter(Boolean).join(" ") : missing(office);
      show(state, office, why, { still: onBoard, source: "Board" });
      const offered = invitation(office);
      write(way, offered);
      way.hidden = !offered;
      repeating.hidden = !onBoard;
      if (onBoard) cards.show(state, office);
    },
    focus: () => panel.focus({ preventScroll: true }),
  };
}

/**
 * Das schwarze Brett groß: das Wissen vom Board. Die Änderung aus dem Rückblick hängt immer vorn.
 * @param {object} actions.knowledge siehe `knowledgePart`
 * @see tasksView
 */
export function boardView(panel, { pick, close, knowledge }) {
  const { body, show } = frame(panel, () => text("knowledge.title"), close);
  body.classList.add("felt", "with-knowledge");
  const part = knowledgePart({ ...knowledge, pick });
  body.append(part.root);
  return {
    show(state, { office }) {
      show(state, office, missing(office), { source: "Board" });
      if (office?.board) part.show(state, office, [decisionNote(office)].filter(Boolean));
    },
    focus: () => panel.focus({ preventScroll: true }),
  };
}

/**
 * Überschrift, Büro und „Schließen“ um alles, was groß über dem Raum liegt.
 * @param {() => string} title in der Sprache, die gerade gilt
 */
export function frame(panel, title, close) {
  const heading = create("h2");
  heading.id = `${panel.id}-title`;
  const where = create("p", "", "where");
  const stale = create("p", "", "stale");
  const head = create("div", "", "title");
  head.append(heading, where, stale);
  const body = create("div", "", "body");
  const nothing = create("p", "", "nothing");
  const shut = button("", "shut", close);
  panel.replaceChildren(head, nothing, body, shut);
  return {
    head,
    body,
    /**
     * @param {string} why was fehlt
     * @param {boolean} more.still ob der Inhalt trotzdem dasteht
     * @param {string} more.source Quelle des Inhalts: Fällt sie aus, steht dabei, von wann er ist
     */
    show(state, office, why, { still = false, source = "Team" } = {}) {
      write(heading, title());
      shut.setAttribute("aria-label", text("view.close", { title: title() }));
      shut.title = text("view.close_hint");
      write(where, office?.name ?? "");
      write(stale, staleness(state, source));
      write(nothing, why);
      nothing.hidden = !why;
      body.hidden = Boolean(why) && !still;
    },
  };
}
