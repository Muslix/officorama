// Die Reiter: das Gebäude, je Büro einer, und „Büro eröffnen“.

import { button, create, keyed, write } from "../dom.mjs";
import { mark, summary } from "../offices.mjs";
import { wall } from "../room/colours.mjs";
import { text } from "../texts.mjs";

/**
 * @param {HTMLElement} list
 * @param {HTMLElement} building der Reiter „Gebäude“
 * @param {HTMLElement} edit der Knopf „Büro bearbeiten“; er steht immer am Reiter des Büros, das zu sehen ist
 * @param {object} pick
 * @param {(office: string) => void} pick.office
 * @param {() => void} pick.building
 */
export function officeTabs(list, building, edit, pick) {
  building.addEventListener("click", pick.building);

  function make({ id }) {
    const row = create("li");
    const tab = button("", "tab", () => pick.office(id));
    tab.append(create("i"), create("strong"), create("span", "", "count"), create("span", "", "unsaid"), create("span", "", "mark"));
    row.append(tab);
    return row;
  }

  function update(row, office, current) {
    const facts = summary(office);
    const [tab] = row.children;
    const [colour, name, count, unsaid, waits] = tab.children;
    colour.style.background = wall(facts.wall);
    write(name, facts.name);
    write(count, facts.working ? `${facts.working}` : "");
    count.hidden = !facts.working;
    // Was die Zahl allein nicht sagt, hört ein Vorleseprogramm.
    write(unsaid, facts.working ? text("office.count_working") : facts.text);
    write(waits, mark(facts));
    waits.hidden = !facts.waits.length;
    tab.title = [facts.name, facts.text, ...facts.waits.map((name) => text("person.waits_for_you", { name })), facts.folder].join("\n");
    tab.classList.toggle("gone", !facts.found);
    present(tab, office.id === current);
  }

  let seen = null;
  return {
    /** @param {object} state @param {string | null} current das Büro, das zu sehen ist; `null` vor dem Gebäude */
    show(state, current) {
      // Ohne Büro führt die leere Seite zum ersten Ordner.
      building.closest("nav").hidden = state.bueros.length === 0;
      present(building, current === null);
      keyed(list, state.bueros, make, (row, office) => update(row, office, current));
      const here = [...list.children].find((row) => row.dataset.key === current);
      edit.hidden = !here;
      if (here && edit.parentElement !== here) here.append(edit);
      if (current !== seen) list.querySelector('[aria-current="page"]')?.scrollIntoView({ block: "nearest", inline: "nearest" });
      seen = current;
    },
    focus() {
      list.querySelector('[aria-current="page"]')?.focus({ preventScroll: true });
    },
  };
}

function present(tab, here) {
  if (here) tab.setAttribute("aria-current", "page");
  else tab.removeAttribute("aria-current");
}
