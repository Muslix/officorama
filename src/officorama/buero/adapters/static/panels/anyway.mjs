// Fragt nach, bevor jemand mit einer Rolle startet, die in diesem Büro schon besetzt ist (Spec 8).

import { create, say, sayingButton, write } from "../dom.mjs";
import { text } from "../texts.mjs";

export function anywayQuestion() {
  const root = create("div", "", "anyway");
  root.setAttribute("role", "group");
  say(root, { label: "start.anyway_title" });
  const why = create("p");
  const go = sayingButton("start.anyway", "choice", () => answer(true));
  const row = create("div", "", "row");
  row.append(go, sayingButton("start.rather_not", "quiet-button", () => answer(false)));
  root.append(why, row);
  root.hidden = true;
  let answer = () => {};
  /** Zählt mit jedem Start und jedem `drop`: Kommt eine Antwort danach, fragt sie niemanden mehr. */
  let turn = 0;

  function drop() {
    turn += 1;
    answer(false);
  }

  return {
    root,
    /**
     * @param {(anyway: boolean) => Promise<{trouble: string | null, asks?: true}>} start
     * @returns {Promise<{trouble: string | null} | null>} `null`, wenn der Nutzer es doch nicht will oder inzwischen woanders ist
     */
    async run(start) {
      drop();
      const mine = turn;
      const first = await start(false);
      if (!first.asks) return first;
      if (mine !== turn) return null;
      write(why, text("start.another", { reason: first.trouble }));
      root.hidden = false;
      go.focus();
      const wanted = await new Promise((resolve) => {
        answer = resolve;
      });
      root.hidden = true;
      return wanted ? start(true) : null;
    },
    /** Die Frage hat sich erledigt, etwa weil eine andere Karte offen ist. Auch eine, die erst noch käme. */
    drop,
  };
}
