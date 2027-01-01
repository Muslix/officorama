// Ein Zettel in den großen Ansichten: von wem, was, und darunter die Einzelheiten.

import { button, create, write } from "../dom.mjs";
import { look, roleColour } from "../room/colours.mjs";
import { text } from "../texts.mjs";

export function noteCard(pick) {
  const card = create("li");
  const who = button("", "author", () => pick(card.dataset.who));
  const top = create("p", "", "top");
  top.append(create("span", "", "number"), who, create("span", "", "author"), create("span", "", "date"));
  card.append(top, create("p", "", "text"), create("p", "", "more"), create("dl"), create("p", "", "note"));
  return card;
}

/** `who` ist ein Knopf, wenn es die Person im Büro gibt, sonst nur Text. `role` gibt dann die Farbe, wenn sie anders heißt. */
export function fillNote(card, { number, title, who, role = who, person, date = "", more = "", lines, note }, office) {
  const [top, words, whole, list, extra] = card.children;
  const [nr, press, plain, day] = top.children;
  const found = office.personen.find(({ id }) => id === person);
  card.dataset.who = found?.id ?? "";
  card.style.setProperty("--role", found ? look(found).desk : roleColour(role, office));
  write(nr, number);
  write(press, found ? who : "");
  press.title = found ? text("card.open_of", { name: found.name }) : "";
  write(plain, found ? "" : who);
  write(day, date);
  top.hidden = !number && !who && !date;
  write(words, title);
  write(whole, more);
  write(extra, note);
  const key = JSON.stringify(lines);
  if (list.dataset.facts === key) return;
  list.dataset.facts = key;
  list.replaceChildren(...lines.flatMap(({ label, text: value }) => [create("dt", label), create("dd", value)]));
}
