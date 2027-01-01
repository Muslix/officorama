// Felder, die mehrere Formulare in den großen Ansichten gleich bauen.

import { create, refill, say } from "../dom.mjs";

/** Ein Häkchen mit Text daneben: `key` aus dem Katalog, sonst `words` wörtlich. */
export function tick(key, words = "") {
  const label = create("label", "", "tick");
  const box = create("input");
  box.type = "checkbox";
  label.append(box, key ? say(create("span"), { text: key }) : create("span", words));
  return [label, box];
}

export function labelled(key, field) {
  const label = create("label", "", "field-line");
  label.append(say(create("span"), { text: key }), field);
  return label;
}

/** Neue Wahlmöglichkeiten; was gewählt ist, bleibt es, solange es das noch gibt. */
export function choices(select, options) {
  const chosen = select.value;
  refill(select, options, () => options.map(([value, words]) => Object.assign(create("option", words), { value })));
  if (options.some(([value]) => value === chosen)) select.value = chosen;
}

/** Für wen etwas ist: je Rolle ein Häkchen. @param {string[]} chosen was schon angekreuzt ist */
export const roleTicks = (names, chosen = []) => names.map((name) => {
  const [label, box] = tick(null, name);
  box.value = name;
  box.checked = chosen.some((each) => each.toLowerCase() === name.toLowerCase());
  return label;
});

export const ticked = (fieldset) => [...fieldset.querySelectorAll("input:checked")].map(({ value }) => value);
