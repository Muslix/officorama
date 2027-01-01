// Nächste Aufgabe von selbst: der Schalter mit seinen Grenzen in „An alle im Büro“ und der Abschnitt in der Karte einer Person (Spec 8).

import { button, create, once, say, sayingButton, write } from "../dom.mjs";
import { dispatchFacts, nextCardFacts } from "../dispatch.mjs";
import { text } from "../texts.mjs";

/** So viele Millisekunden bleibt stehen, was der Nutzer wählte, auch wenn der Stand es noch nicht zeigt. */
const SOON = 5000;

function quantity(key, most, changed) {
  const label = create("label", "", "quantity");
  const field = Object.assign(create("input"), { type: "number", min: 1, max: most, required: true });
  field.addEventListener("change", () => field.reportValidity() && changed(field.valueAsNumber));
  label.append(say(create("span"), { text: key }), field);
  return { label, field };
}

/**
 * @param {object} actions jede liefert `{trouble}`, den Satz, was schiefging, oder `null`
 * @param {(office: string, choice: {an?: boolean, zugleich?: number, woche?: number}) => Promise<object>} actions.adjust
 * @param {(office: string) => Promise<object>} actions.resume nach dem Feierabend
 */
export function dispatchSwitch({ adjust, resume }) {
  let office = null;
  let shown = null;
  let limit = null;
  /** Was der Nutzer eben wählte, bis der Stand es zeigt. */
  let wanted = null;
  let until = 0;
  const root = create("section", "", "dispatch");
  const toggle = create("label", "", "only");
  const box = Object.assign(create("input"), { type: "checkbox" });
  toggle.append(box, say(create("span"), { text: "dispatch.switch" }));
  const atOnce = quantity("dispatch.at_once", 20, (zugleich) => change({ zugleich }));
  const week = quantity("dispatch.week", 100, (woche) => change({ woche }));
  const limits = create("div", "", "limits");
  limits.append(atOnce.label, week.label);
  const line = create("p", "", "note");
  const go = sayingButton("dispatch.resume", "choice", () => once(go, () => act(() => resume(office))));
  const said = create("p", "", "said trouble");
  said.setAttribute("aria-live", "polite");
  root.append(say(create("h3"), { text: "dispatch.title" }), toggle, limits, line, go, said);
  box.addEventListener("change", () => change({ an: box.checked }));

  function change(choice) {
    wanted = { ...wanted, ...choice };
    until = Date.now() + SOON;
    return act(() => adjust(office, choice));
  }

  async function act(action) {
    const to = office;
    const { trouble } = await action();
    if (to !== office) return;
    write(said, trouble ?? "");
    // Ging es nicht, steht wieder da, was gilt.
    if (trouble) wanted = null;
    draw();
  }

  function draw() {
    const now = shown.zustellen;
    if (wanted && (Date.now() > until || Object.entries(wanted).every(([key, value]) => now[key] === value))) wanted = null;
    const { an, zugleich, woche } = { ...now, ...wanted };
    box.checked = an;
    for (const [{ field }, value] of [[atOnce, zugleich], [week, woche]]) if (document.activeElement !== field) field.value = value;
    const { line: words, resting } = dispatchFacts(shown, limit);
    write(line, words);
    go.hidden = !resting;
  }

  return {
    root,
    show(place, known) {
      limit = known;
      root.hidden = !place.zustellen;
      if (office !== place.id) {
        office = place.id;
        wanted = null;
        write(said, "");
      }
      shown = place;
      if (!root.hidden) draw();
    },
  };
}

/**
 * @param {object} actions
 * @param {(person: string) => Promise<{trouble: string | null}>} actions.give
 * @param {() => void} actions.lost der Fokus verschwand mit dem Knopf
 */
export function nextCardPart({ give, lost }) {
  let shown = null;
  const root = create("section", "", "next-card");
  const [title, line] = [create("p"), create("p", "", "quiet")];
  const press = sayingButton("dispatch.give", "choice", () => once(press, send));
  const said = create("p", "", "said trouble");
  said.setAttribute("aria-live", "polite");
  root.append(say(create("h3"), { text: "dispatch.next" }), title, line, press, said);

  async function send() {
    const person = shown;
    const { trouble } = await give(person);
    if (person !== shown) return;
    write(said, trouble ?? "");
    if (trouble) return;
    // Der nächste Stand zeigt, dass sie zugestellt ist. Bis dahin steht kein Knopf für eine zweite da.
    const focused = document.activeElement === press;
    press.hidden = true;
    if (focused) lost();
  }

  return {
    root,
    show(person, office, now) {
      const facts = nextCardFacts(person, office, now);
      if (shown !== person.id) write(said, "");
      shown = person.id;
      const focused = document.activeElement === press;
      root.hidden = !facts && !said.textContent;
      write(title, facts?.title ?? "");
      title.hidden = !facts?.title;
      write(line, facts?.line ?? "");
      line.hidden = !facts?.line;
      press.hidden = !facts?.offered;
      if (focused && press.hidden) lost();
    },
  };
}
