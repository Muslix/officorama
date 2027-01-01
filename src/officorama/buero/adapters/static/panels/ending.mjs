// „Büro schließen“, wenn noch jemand angehalten ist oder im Hintergrund läuft: Beides bleibt bestehen, also fragt das Büro vorher (Spec 8).

import { button, create, once, say, sayingButton, write } from "../dom.mjs";
import { missed, stillHeld } from "../steering.mjs";
import { text } from "../texts.mjs";

/**
 * @param {HTMLElement} root
 * @param {object} actions
 * @param {() => Promise<object>} actions.release lässt alle weiterlaufen
 * @param {() => void} actions.end beendet das Programm
 */
export function endingQuestion(root, { release, end }) {
  let state = null;
  const who = create("p");
  const said = create("p", "", "said trouble");
  said.setAttribute("aria-live", "polite");
  const leave = (press) => {
    root.hidePopover();
    press();
  };
  const go = sayingButton("ending.release", "main-button", async () => {
    go.disabled = stay.disabled = true;
    const { answer, trouble } = await release();
    go.disabled = stay.disabled = false;
    // Wer nicht weiterläuft, stünde sonst unbemerkt still.
    const left = trouble ?? missed(state, answer.nicht_erreicht);
    if (left) write(said, text("ending.still_open", { trouble: left }));
    else leave(end);
  });
  const stay = sayingButton("ending.stay", "choice", () => leave(end));
  const row = create("div", "", "answers");
  row.append(go, stay, sayingButton("terminal.close_not", "quiet-button", () => root.hidePopover()));
  root.replaceChildren(say(create("h2"), { text: "ending.ask" }), who, row, said);

  return {
    /** @param {string[]} held Namen aller, die angehalten sind */
    ask(next, held) {
      state = next;
      write(who, stillHeld(held));
      write(said, "");
      root.showPopover();
      go.focus();
    },
  };
}

/**
 * @param {HTMLElement} root
 * @param {object} actions
 * @param {() => Promise<object>} actions.reveal zeigt alle Terminals
 * @param {() => void} actions.end beendet das Programm
 */
export function hiddenQuestion(root, { reveal, end }) {
  const title = create("h2");
  const why = create("p");
  const said = create("p", "", "said trouble");
  said.setAttribute("aria-live", "polite");
  const leave = () => {
    root.hidePopover();
    end();
  };
  const keep = button("", "main-button", leave);
  const show = button("", "choice", () => once(show, async () => {
    const { trouble } = await reveal();
    if (trouble) write(said, trouble);
    else leave();
  }));
  const not = button("", "quiet-button", () => root.hidePopover());
  const row = create("div", "", "answers");
  row.append(keep, show, not);
  root.replaceChildren(title, why, row, said);

  return {
    /** @param {number} count wie viele Terminals niemand sieht */
    ask(count) {
      write(title, text("terminal.close_ask", { count }));
      write(why, text("terminal.close_why"));
      write(keep, text("terminal.close_keep"));
      write(show, text("terminal.close_show"));
      write(not, text("terminal.close_not"));
      write(said, "");
      root.showPopover();
      keep.focus();
    },
  };
}
