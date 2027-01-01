// Die Merge-Schlange eines Büros als schmaler Streifen über dem Board und in der Git-Ansicht (Spec 3.4).

import { button, create, keyed, once, say, sayingButton, write } from "../dom.mjs";
import { queueFacts } from "../queue.mjs";
import { text } from "../texts.mjs";

/**
 * @param {ReturnType<import("../actions.mjs").queueOf>} queue
 * @param {(number: number) => void} open zeigt eine Karte
 */
export function queuePart(queue, open) {
  const root = say(create("section", "", "queue"), { label: "queue.title" });
  root.hidden = true;
  const line = create("p", "", "state");
  line.setAttribute("role", "status");
  const more = create("p", "", "quiet");
  const waits = say(create("ol", "", "waiting"), { label: "queue.waiting" });
  const trouble = create("p", "", "trouble");
  trouble.setAttribute("role", "alert");
  const halt = sayingButton({ text: "queue.halt", title: "queue.halt_hint" }, "choice", () => press(halt, queue.halt));
  const goOn = sayingButton({ text: "queue.go_on", title: "queue.go_on_hint" }, "choice", () => press(goOn, queue.goOn));
  const telling = create("div", "", "telling");
  telling.append(line, more);
  root.append(telling, halt, goOn, waits, trouble);
  let office = null;

  function press(node, order) {
    const mine = office;
    return once(node, async () => {
      const { trouble: why } = await order(mine);
      if (mine === office) write(trouble, why ?? "");
    });
  }

  function makeCard() {
    const item = create("li");
    const card = button("", "link", () => open(Number(item.dataset.key)));
    item.append(card, create("span", "", "quiet"));
    return item;
  }

  /** Ein Knopf für den anderen: Der Fokus bleibt an der Stelle. */
  function swap(facts) {
    const focused = document.activeElement === halt || document.activeElement === goOn;
    halt.hidden = !facts.canHalt;
    goOn.hidden = !facts.canGoOn;
    if (focused) (halt.hidden ? goOn : halt).focus();
  }

  return {
    root,
    /** @param {object} place Büro aus dem Stand @param {string} now Zeit des Stands */
    show(place, now) {
      if (place.id !== office) write(trouble, "");
      office = place.id;
      const facts = queueFacts(place, now);
      root.hidden = !facts;
      if (!facts) return;
      root.dataset.kind = facts.kind;
      write(line, facts.words);
      write(more, facts.more);
      swap(facts);
      waits.hidden = !facts.waiting.length;
      keyed(waits, facts.waiting, makeCard, (item, { number, title, missing }) => {
        write(item.children[0], text("queue.card", { number: String(number), title }));
        write(item.children[1], missing);
      });
    },
  };
}
