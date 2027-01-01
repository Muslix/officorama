// Eine Frage vom Board (Spec 3.9): Ein Klick auf eine Antwort genügt, eine eigene geht auch. Dieselbe Form am Board, in der Karte und unter „Für dich“.

import { button, create, once, refill, say, write } from "../dom.mjs";
import { named } from "../exhibits.mjs";
import { keyOf, wayOf } from "../kanban.mjs";
import { text } from "../texts.mjs";

/**
 * @param {object} how
 * @param {Map<string, string>} how.drafts eigene Antworten, die noch nicht abgeschickt sind, je `keyOf`. Alle Stellen teilen sie sich
 * @param {Map<string, string>} how.reasons je `keyOf` der Grund, wenn die Antwort eine Entscheidung im Wissen wird. Fehlt er, wird sie keine
 * @param {(office: string, question: object, words: string, reason: string | null) => Promise<{trouble: string | null}>} how.answer
 * @param {ReturnType<import("./exhibits.mjs").exhibitStage>} how.exhibits
 * @param {boolean} [how.small] nur kleine Vorschaubilder; ein Klick darauf öffnet die Frage am Board
 * @param {() => void} how.changed zeigt jede Stelle neu, an der diese Frage steht
 */
export function boardQuestion({ drafts, reasons, answer, exhibits, small = false, changed }) {
  const root = create("div", "", "asking");
  root.setAttribute("role", "group");
  const options = create("div", "", "options");
  const own = create("form", "", "own-answer");
  const field = create("input");
  Object.assign(field, { type: "text", autocomplete: "off" });
  const press = say(create("button", "", "choice"), { text: "kanban.answer" });
  own.append(field, press);
  const said = create("p", "", "said");
  said.setAttribute("aria-live", "polite");
  const keep = create("label", "", "keep");
  const box = create("input");
  box.type = "checkbox";
  keep.append(box, say(create("span"), { text: "knowledge.keep" }));
  const reason = create("input", "", "reason");
  Object.assign(reason, { type: "text", autocomplete: "off", maxLength: 300 });
  const media = small ? exhibits.peek() : exhibits.part();
  // Zuerst, worum es geht, dann das Häkchen: Ein Klick auf eine Antwort schickt sie sofort ab.
  const way = create("p", "", "way");
  root.append(media.root, keep, reason, options, own, way, said);
  let office = "";
  let question = null;

  async function send(node, words) {
    const key = keyOf(office, question.nummer);
    const written = drafts.get(key);
    await once(node, async () => {
      const { trouble } = await answer(office, question, words, reasons.get(key) ?? null);
      write(said, trouble ?? "");
      said.classList.toggle("trouble", trouble !== null);
      // Was der Nutzer schrieb, geht erst weg, wenn es angekommen ist, und nur, wenn er nicht schon weiterschreibt.
      if (!trouble && drafts.get(key) === written) drafts.delete(key);
      if (!trouble) reasons.delete(key);
    });
    changed();
  }

  field.addEventListener("input", () => {
    const key = keyOf(office, question.nummer);
    if (field.value.trim()) drafts.set(key, field.value);
    else drafts.delete(key);
    press.hidden = !field.value.trim();
    changed();
  });
  box.addEventListener("change", () => {
    const key = keyOf(office, question.nummer);
    if (box.checked) reasons.set(key, "");
    else reasons.delete(key);
    changed();
    if (box.checked) reason.focus();
  });
  reason.addEventListener("input", () => {
    reasons.set(keyOf(office, question.nummer), reason.value);
    changed();
  });
  own.addEventListener("submit", (event) => {
    event.preventDefault();
    if (field.value.trim()) send(press, field.value.trim());
  });

  return {
    root,
    /** Zeigt diese Datei offen. @returns {boolean} ob sie hier steht */
    reveal: (file) => media.reveal(file),
    focus: () => (options.querySelector("button") ?? field).focus(),
    /** @param {string} place Kennung des Büros @param {object} asked eine Frage vom Board */
    show(place, asked) {
      const another = office !== place || question?.nummer !== asked.nummer;
      [office, question] = [place, asked];
      if (another) write(said, "");
      root.setAttribute("aria-label", asked.frage);
      media.show(place, small ? asked : asked.medien);
      // Schreibt er noch, obwohl es schon eine Antwort gibt, geht auch die neue dorthin.
      write(way, wayOf({ ...asked, antwort: null }));
      refill(options, [asked.nummer, asked.antworten, asked.empfehlung, asked.medien], () => asked.antworten.map((words) => {
        const option = button(named(words, asked.medien), "option", () => send(option, words));
        if (words === asked.empfehlung) option.append(" ", create("span", text("kanban.recommended")));
        return option;
      }));
      const why = reasons.get(keyOf(place, asked.nummer));
      box.checked = why !== undefined;
      reason.hidden = why === undefined;
      if (reason.value !== (why ?? "")) reason.value = why ?? "";
      Object.assign(reason, { placeholder: text("knowledge.why"), ariaLabel: text("knowledge.why_of", { question: asked.frage }) });
      const draft = drafts.get(keyOf(place, asked.nummer)) ?? "";
      if (field.value !== draft) field.value = draft;
      press.hidden = !draft;
      Object.assign(field, { placeholder: text("answers.own"), ariaLabel: text("answers.own_to", { question: asked.frage }) });
    },
  };
}
