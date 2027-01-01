// Der Abschnitt „Ablösung“ in der Karte: bitten, warten, frisch starten. Jeder Schritt braucht einen Knopfdruck (Spec 8).

import { button, create, once, refill, say, translate, write } from "../dom.mjs";
import { reliefFacts } from "../relief.mjs";
import { text, textFor } from "../texts.mjs";
import { anywayQuestion } from "./anyway.mjs";

const LONGEST = 8000;
/** Nach einem Knopfdruck zeigt spätestens der dritte Stand, was daraus wurde. Bis dahin steht kein Knopf da. */
const SOON = 3;

/**
 * @param {object} actions jede liefert `{trouble}`, den Satz, was schiefging, oder `null`
 * @param {(person: string, text: string) => Promise<object>} actions.ask
 * @param {(person: string) => Promise<object>} actions.cancel
 * @param {(person: string, how: {anyway: boolean, model: object | null}) => Promise<object>} actions.start `model`: nicht wie die alte
 * @param {() => void} actions.lost der Fokus verschwand mit einem Knopf
 */
export function reliefPart({ ask, cancel, start, lost }) {
  let shown = null;
  let facts = null;
  /** Ob der Nutzer gerade an der Nachricht schreibt. */
  let writing = false;
  /** Wie viele Stände nach einem Knopfdruck noch abzuwarten sind. */
  let pending = 0;
  const root = create("section", "", "relief");
  const offer = say(button("", "quiet-button", () => compose(true)), { text: "relief.offer" });
  offer.setAttribute("aria-expanded", "false");

  const form = create("form");
  const label = create("label");
  const name = create("span");
  const field = create("textarea");
  Object.assign(field, { maxLength: LONGEST, required: true, autocomplete: "off" });
  label.append(name, field);
  const send = say(create("button", "", "choice"), { text: "relief.send" });
  const row = create("div", "", "row");
  row.append(send, say(button("", "quiet-button", () => compose(false)), { text: "relief.cancel" }));
  form.append(label, say(create("p", "", "quiet"), { text: "relief.explain" }), row);

  const about = create("div");
  const other = create("label", "", "only");
  const wanted = Object.assign(create("input"), { type: "checkbox" });
  const otherName = create("span");
  other.append(wanted, otherName);
  const go = say(button("", "main-button", () => once(go, begin)), { text: "relief.start" });
  const question = anywayQuestion();
  const stop = say(button("", "quiet-button", () => once(stop, end)), { text: "relief.cancel" });
  const said = create("p", "", "said");
  said.setAttribute("aria-live", "polite");
  root.append(about, offer, other, go, question.root, stop, said);

  function tell(words, trouble = false) {
    write(said, words);
    said.classList.toggle("trouble", trouble);
  }

  function compose(open) {
    writing = open;
    if (open) {
      translate(form); // Beim Umschalten der Sprache stand es nicht auf der Seite.
      field.value = textFor(facts ?? {}, "relief.prepared");
      tell("");
    }
    update();
    if (open) {
      field.focus({ preventScroll: true });
      form.scrollIntoView({ block: "nearest" });
    } else if (!offer.hidden) offer.focus();
  }

  /** Eine Antwort gilt nur der Karte, die noch offen ist. */
  async function told(action, good = "") {
    const person = shown;
    const answer = await action(person);
    if (person !== shown) return;
    if (!answer) {
      update();
      if (!go.hidden) go.focus();
      return;
    }
    tell(answer.trouble ?? good, Boolean(answer.trouble));
    if (answer.trouble) return;
    writing = false;
    pending = SOON;
    update();
  }

  const begin = () =>
    told((person) => question.run((anyway) => start(person, { anyway, model: wanted.checked ? (facts.choice?.model ?? null) : null })), text("relief.starts"));
  const end = () => told(cancel);

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const words = field.value.trim();
    if (words) once(send, () => told((person) => ask(person, words), text("relief.sent")));
  });
  form.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      compose(false);
    }
  });

  function describe({ lines, missing, hint }) {
    const list = create("ul", "", "lacking");
    list.append(...missing.map((each) => create("li", each)));
    return [
      create("h3", text("relief.title")),
      ...lines.map((each) => create("p", each)),
      ...(missing.length ? [list] : []),
      ...(hint ? [create("p", hint, "quiet")] : []),
    ];
  }

  function update() {
    const inside = root.contains(document.activeElement);
    const step = facts?.step;
    const free = pending === 0;
    if (step !== "offen") writing = false;
    root.hidden = !facts;
    offer.hidden = step !== "offen" || writing || !free;
    offer.className = facts?.urgent ? "choice" : "quiet-button";
    offer.setAttribute("aria-expanded", String(writing));
    // Geschlossen steht das Formular nicht auf der Seite: Dort gibt es sonst nur das eine Feld im Fuß der Karte.
    if (!writing) form.remove();
    else if (!form.isConnected) offer.after(form);
    about.hidden = !facts || step === "offen";
    if (!about.hidden) refill(about, { lines: facts.lines, missing: facts.missing, hint: facts.hint }, describe);
    const ready = step === "bereit" && free;
    other.hidden = !ready || !facts.choice;
    write(otherName, facts?.choice?.label ?? "");
    if (!ready) question.drop();
    go.hidden = !ready || !question.root.hidden;
    stop.hidden = !(step === "wartet" && free) && !ready;
    if (inside && !(root.contains(document.activeElement) && document.activeElement.offsetParent)) lost();
  }

  return {
    root,
    show(person, office, now) {
      if (person.id !== shown) {
        this.leave();
        shown = person.id;
      }
      write(name, text("relief.message", { name: person.name }));
      const before = facts?.step;
      facts = reliefFacts(person, office, now);
      pending = facts?.step === before ? Math.max(0, pending - 1) : 0;
      if (before && facts?.step !== before) tell("");
      update();
    },
    /** Eine andere Karte ist offen oder gar keine. */
    leave() {
      question.drop();
      wanted.checked = false;
      writing = false;
      pending = 0;
      facts = null;
      shown = null;
      tell("");
    },
  };
}
