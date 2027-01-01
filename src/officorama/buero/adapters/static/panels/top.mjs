// Die Leiste oben: wer wartet, was gerade nicht lesbar ist und ob der PC aus kann.

import { button, create, keyed, refill, write } from "../dom.mjs";
import { closing, outages, waiting } from "../facts.mjs";
import { offers } from "../founding.mjs";
import { text } from "../texts.mjs";

/** So viele Wartende stehen einzeln da, die anderen als Zahl. */
const SHOWN = 3;

/**
 * @param {(id: string) => HTMLElement} element
 * @param {(person: string) => void} pick
 * @param {() => void} diagnose öffnet die Ansicht „Diagnose“
 */
export function topBar(element, pick, diagnose) {
  const chip = ({ id }) => {
    const row = create("li");
    const press = button("", "chip", () => pick(id));
    press.append(create("strong"), create("span"));
    row.append(press);
    return row;
  };
  return (state, office) => {
    const all = waiting(state, office?.id);
    keyed(element("waiting"), all.slice(0, SHOWN), chip, (row, { name, wish, since }) => {
      const [press] = row.children;
      write(press.children[0], name);
      write(press.children[1], wish);
      press.title = `${name}, ${since}\n${wish}`;
    });
    element("waiting").hidden = all.length === 0;
    write(element("more-waiting"), all.length > SHOWN ? text("bar.more", { count: all.length - SHOWN }) : "");
    write(element("nobody"), all.length || state.fuer_dich.length ? "" : text("bar.nobody_waits"));

    const missing = outages(state);
    element("outages").hidden = missing.length === 0;
    write(element("outages"), missing.length > 1 ? text("bar.outages", { first: missing[0], count: missing.length - 1 }) : (missing[0] ?? ""));
    element("outages").title = missing.join("\n");
    refill(element("outage-list"), missing, (rows) => [create("h2", text("bar.unreadable")), list(rows.map((words) => ({ text: words, office: "" }))), button(text("bar.why_unreadable"), "choice", diagnose)]);

    element("found").hidden = !offers(state, office);
    const { ready, text: answer, reasons } = closing(state);
    write(element("closing"), answer);
    element("closing").classList.toggle("ready", ready);
    refill(element("closing-list"), reasons, (rows) => [
      create("h2", text("bar.pc_question")),
      rows.length ? list(rows) : create("p", text("bar.pc_done")),
    ]);
  };
}

function list(rows) {
  const items = create("ul");
  for (const { office, text: words } of rows) {
    const row = create("li", words);
    if (office) row.append(create("span", office));
    items.append(row);
  }
  return items;
}
