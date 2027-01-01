import { create, say } from "../dom.mjs";

/** Eine Auswahl nebeneinander, wie „Hell“ und „Dunkel“ oben in der Leiste. @param {[string, string][]} choices Wert und Schlüssel des Textes */
export function switchOf(name, legend, choices, chosen) {
  const root = create("form", "", "switch");
  const set = create("fieldset");
  set.append(say(create("legend"), { text: legend }));
  for (const [value, words] of choices) {
    const label = create("label");
    label.append(Object.assign(create("input"), { type: "radio", name, value }), say(create("span"), { text: words }));
    set.append(label);
  }
  root.append(set);
  root.addEventListener("change", ({ target }) => chosen(target.value));
  return { root, set: (value) => (root.elements[name].value = value) };
}
