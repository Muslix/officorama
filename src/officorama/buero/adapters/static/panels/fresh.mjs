// Der Abschnitt „Nach der Karte“ in der Karte: frisch oder im selben Gespräch weitermachen, und das alte wieder öffnen (Spec 8).

import { button, create, once, refill, say, write } from "../dom.mjs";
import { freshFacts } from "../fresh.mjs";
import { text } from "../texts.mjs";
import { anywayQuestion } from "./anyway.mjs";

/** Nach einem Knopfdruck zeigt spätestens der dritte Stand, was daraus wurde. Bis dahin steht kein Knopf da. */
const SOON = 3;

/**
 * @param {object} actions jede liefert `{trouble}`, den Satz, was schiefging, oder `null`
 * @param {(person: string, fresh: boolean) => Promise<object>} actions.goOn
 * @param {(person: string, talk: string, anyway: boolean) => Promise<object>} actions.reopen öffnet ein früheres Gespräch
 * @param {() => void} actions.lost der Fokus verschwand mit einem Knopf
 */
export function freshPart({ goOn, reopen, lost }) {
  let shown = null;
  let facts = null;
  /** Wie viele Stände nach einem Knopfdruck noch abzuwarten sind. */
  let pending = 0;
  const root = create("section", "", "fresh");
  const about = create("div");
  const choices = [0, 1].map((place) => {
    const one = button("", place ? "quiet-button" : "main-button", () => once(one, () => told((person) => goOn(person, facts.buttons[place].fresh))));
    return one;
  });
  const back = say(button("", "choice", () => once(back, () => told((person) => question.run((anyway) => reopen(person, facts.talk, anyway))))), { text: "fresh.reopen" });
  const question = anywayQuestion();
  const said = create("p", "", "said");
  said.setAttribute("aria-live", "polite");
  root.append(about, ...choices, back, question.root, said);

  function tell(words) {
    write(said, words);
    said.classList.toggle("trouble", Boolean(words));
  }

  /** Eine Antwort gilt nur der Karte, die noch offen ist. */
  async function told(action) {
    const person = shown;
    tell("");
    const answer = await action(person);
    if (person !== shown || !answer) return;
    tell(answer.trouble ?? "");
    if (!answer.trouble) pending = SOON;
    update();
  }

  function describe({ lines, missing, hint }) {
    const list = create("ul", "", "lacking");
    list.append(...missing.map((each) => create("li", each)));
    return [
      create("h3", text("fresh.title")),
      ...lines.map((each) => create("p", each)),
      ...(missing.length ? [list] : []),
      ...(hint ? [create("p", hint, "quiet")] : []),
    ];
  }

  function update() {
    const inside = root.contains(document.activeElement);
    root.hidden = !facts;
    if (facts) refill(about, { lines: facts.lines, missing: facts.missing, hint: facts.hint }, describe);
    for (const [place, one] of choices.entries()) {
      const offer = facts?.buttons[place];
      one.hidden = !offer || pending > 0;
      write(one, offer?.label ?? "");
    }
    if (!facts?.talk) question.drop();
    back.hidden = !facts?.talk || pending > 0 || !question.root.hidden;
    if (inside && !(root.contains(document.activeElement) && document.activeElement.offsetParent)) lost();
  }

  return {
    root,
    show(person, now) {
      if (person.id !== shown) {
        this.leave();
        shown = person.id;
      }
      const before = facts?.step;
      facts = freshFacts(person, now);
      pending = facts?.step === before ? Math.max(0, pending - 1) : 0;
      if (before && facts?.step !== before) tell("");
      update();
    },
    /** Eine andere Karte ist offen oder gar keine. */
    leave() {
      question.drop();
      pending = 0;
      facts = null;
      shown = null;
      tell("");
    },
  };
}
