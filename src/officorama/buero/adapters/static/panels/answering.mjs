// Die Fragen einer Sitzung mit ihren Antworten als Knöpfe, in der Karte und unter „Für dich“ (Spec 8).

import { button, create, say, write } from "../dom.mjs";
import { oneClick, Replies } from "../inquiry.mjs";
import { text } from "../texts.mjs";

/** So lange darf es dauern, bis eine beantwortete Rückfrage aus dem Stand verschwindet, in Millisekunden. */
const PATIENCE = 6000;

/**
 * @param {object} how
 * @param {Replies} how.replies was schon gewählt ist
 * @param {(person: string, inquiry: string, answers: object[]) => Promise<{trouble: string | null}>} how.send
 * @param {() => void} how.changed zeigt jede Stelle neu, an der diese Rückfrage steht, auch diese hier
 * @param {() => void} [how.lost] die Fragen verschwanden, und mit ihnen der Fokus
 */
export function answeringForm({ replies, send, changed, lost = () => {} }) {
  const root = create("form", "", "answering");
  const said = create("p", "", "said");
  said.setAttribute("aria-live", "polite");
  const press = create("button", "", "main-button");
  const end = create("div", "", "end");
  let person = null;
  let inquiry = null;
  let key = null;
  /** Je Frage ihre Knöpfe und ihr Feld. */
  let parts = [];

  function update() {
    if (!key) return;
    const { answers, sent, overdue, trouble } = replies.of(key, inquiry);
    parts.forEach(({ options, field }, question) => {
      const { frage, mehrere } = inquiry.fragen[question];
      const about = mehrere ? text("inquiry.more") : text("inquiry.own");
      Object.assign(field, { placeholder: about, ariaLabel: text("inquiry.field", { about, question: frage }) });
      options.forEach((option, index) => {
        if (!oneClick(inquiry) || sent) option.setAttribute("aria-pressed", String(answers[question].chosen.has(index)));
        else option.removeAttribute("aria-pressed");
        option.ariaDisabled = sent ? "true" : null;
      });
      if (field.value !== answers[question].text) field.value = answers[question].text;
      field.readOnly = sent;
    });
    root.classList.toggle("sent", sent);
    press.disabled = !sent && !replies.ready(key, inquiry);
    press.ariaDisabled = sent ? "true" : null;
    write(press, text("inquiry.answer"));
    write(said, replies.note(key, inquiry));
    said.classList.toggle("trouble", overdue || Boolean(trouble));
  }

  async function submit() {
    const [to, about, mine] = [person, inquiry, key];
    const answers = replies.take(mine, about);
    if (!answers) return;
    changed();
    const { trouble } = await send(to, about.id, answers);
    replies.arrived(mine, about, trouble);
    // Auch wenn inzwischen eine andere Karte offen ist: Kommt der Nutzer zurück, soll es dastehen.
    if (!trouble) setTimeout(() => {
      replies.overdue(mine, about);
      changed();
    }, PATIENCE);
    changed();
  }

  function part({ frage, mehrere, antworten }, question) {
    const group = create("fieldset");
    const legend = create("legend", frage);
    const options = antworten.map(({ name, erklaerung }, index) => {
      const option = button("", mehrere ? "option several" : "option", () => {
        replies.choose(key, inquiry, question, index);
        if (oneClick(inquiry)) submit();
        else changed();
      });
      option.append(create("strong", name), ...(erklaerung ? [" ", create("span", erklaerung)] : []));
      return option;
    });
    const field = create("input");
    Object.assign(field, { type: "text", autocomplete: "off" });
    field.addEventListener("input", () => {
      replies.write(key, inquiry, question, field.value);
      changed();
    });
    const other = create("div", "", "other");
    other.append(field);
    group.append(legend, ...(mehrere ? [say(create("p", "", "hint"), { text: "inquiry.several_allowed" })] : []), ...options, other);
    return { group, options, field, other };
  }

  root.addEventListener("submit", (event) => {
    event.preventDefault();
    submit();
  });

  return {
    root,
    /** @param {string} next Kennung der Person @param {object | null} asked `rueckfrage` aus dem Stand */
    show(next, asked) {
      const now = asked && Replies.key(next, asked);
      const within = root.contains(document.activeElement);
      root.hidden = !asked;
      if (now !== key) {
        [person, inquiry, key] = [next, asked, now];
        parts = asked ? asked.fragen.map(part) : [];
        end.replaceChildren(press, said);
        root.replaceChildren(...parts.map(({ group }) => group), end);
        // Bei einem Klick braucht der Knopf nur, wer selbst etwas schreibt.
        if (asked && oneClick(asked)) parts[0].other.append(press);
        if (within) lost();
      }
      update();
    },
  };
}
