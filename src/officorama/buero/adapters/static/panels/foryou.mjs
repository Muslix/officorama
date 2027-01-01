// Die Liste „Für dich“ (Spec 11): je Eintrag, worum es geht und wo; an Rückfragen die Antworten, an Warnungen, was der Nutzer damit tun kann.

import { button, create, keyed, once, refill, say, sayingButton, write } from "../dom.mjs";
import { named } from "../exhibits.mjs";
import { forYou } from "../foryou.mjs";
import { audience } from "../ruling.mjs";
import { text as words } from "../texts.mjs";
import { answeringForm } from "./answering.mjs";
import { boardQuestion } from "./board-question.mjs";
import { drawn } from "./prose.mjs";
import { rulingForm } from "./ruling.mjs";

/**
 * @param {(id: string) => HTMLElement} element
 * @param {object} actions
 * @param {(target: {person?: string, office?: string, tasks?: boolean, ideas?: boolean, requests?: boolean, media?: boolean, numbers?: number, backups?: boolean, diagnosis?: boolean}) => void} actions.go
 * @param {(person: string, text: string) => void} actions.nudge legt den Vorschlag in das Nachrichtenfeld der Person
 * @param {(office: string, text: string) => void} actions.ask legt ihn in das Nachrichtenfeld der Leitung dieses Büros
 * @param {(person: string, text: string) => Promise<{trouble?: string, said?: string}>} actions.toFront holt das Fenster und kopiert vorher den Text
 * @param {(id: string) => Promise<{trouble: string | null}>} actions.acknowledge
 * @param {(id: string) => Promise<{trouble: string | null}>} actions.fix richtet einen Fund der Wachrunde
 * @param {object} actions.answering siehe `answeringForm`
 * @param {object} actions.boardQuestions siehe `boardQuestion`
 * @param {(office: string, number: number, wanted: object) => Promise<{trouble: string | null}>} actions.decide siehe `rulingForm`; das vierte sagt, ob es eine Arbeitsregel ist
 * @param {(office: string) => Promise<{trouble: string | null}>} actions.convene beruft ein Meeting ein
 */
export function forYouList(element, { go, nudge, ask, toFront, acknowledge, fix, answering, boardQuestions, decide, convene }) {
  /** Was gerade gilt, je Kennung: Ein Knopf bleibt derselbe, auch wenn sich sein Eintrag ändert. */
  let current = new Map();
  const forms = new WeakMap();
  const focus = () => element("for-you-list").focus({ preventScroll: true });
  /** In welchen Büros die Paare aufgeklappt sind: Kommt eines dazu, ist es ein neuer Eintrag und soll offen bleiben. */
  const unfolded = new Set();

  function make({ id, urgent, target, parts, guideline }) {
    const row = create("li", "", urgent ? "entry urgent" : "entry");
    const about = target ? button("", "go", () => go(current.get(id).target)) : create("div", "", "go");
    const names = create("span", "", "names");
    names.append(create("strong"), " ", create("span", "", "where"));
    about.append(names, create("span", "", "when"), create("span", "", "text"));
    const said = create("p", "", "said");
    said.setAttribute("aria-live", "polite");
    const tell = ({ trouble, said: text = "" }) => {
      write(said, trouble ?? text);
      said.classList.toggle("trouble", Boolean(trouble));
    };
    const offer = button("", "choice", () => {
      const { target: { person, office }, suggestion, toLead, steerable } = current.get(id);
      if (toLead) ask(office, suggestion);
      else if (steerable) nudge(person, suggestion);
      else once(offer, async () => tell(await toFront(person, suggestion)));
    });
    const mend = button("", "choice", () => once(mend, async () => tell(await fix(id))));
    const understood = button("", "choice", () => once(understood, async () => {
      const { trouble } = await acknowledge(id);
      tell({ trouble });
    }));
    const reveal = button("", "choice", () => once(reveal, async () => tell(await toFront(current.get(id).target.person, ""))));
    const call = sayingButton("everyone.meeting", "choice", () => once(call, async () => tell({ trouble: (await convene(current.get(id).convene)).trouble ?? undefined })));
    const tools = create("div", "", "row");
    tools.append(mend, offer, understood, reveal, call);
    const pairs = create("details", "", "pairs");
    pairs.append(create("summary"), create("ul"));
    pairs.hidden = !parts.length;
    pairs.open = parts.length > 0 && unfolded.has(target?.office);
    pairs.addEventListener("toggle", () => {
      if (pairs.isConnected) unfolded[pairs.open ? "add" : "delete"](target?.office);
    });
    const form = answeringForm({ ...answering, lost: () => about.focus() });
    const onBoard = boardQuestion({ ...boardQuestions, small: true });
    const measured = create("p", "", "measured");
    const byLead = say(create("p", "", "measured by-lead"), { text: "ruling.lead_decides" });
    const ruling = rulingForm((...wanted) => decide(...wanted, guideline), { own: guideline });
    row.append(about, form.root, pairs, measured, byLead, ruling.root, tools, said, onBoard.root);
    forms.set(row, { pairs, tools, mend, offer, understood, reveal, call, form, onBoard, measured, byLead, ruling });
    return row;
  }

  function update(row, { kind, name, office, since, text, inquiry, onBoard, target, look, suggestion, toLead, steerable, parts, unfold, fix: mends, dismiss, ruling: rule, convene: due }) {
    const [about] = row.children;
    const [names, when, what] = about.children;
    write(names.firstChild, name);
    write(names.lastChild, office);
    write(when, `${kind}, ${since}`);
    // Eine Regel sieht hier aus wie unter „Arbeitsregeln“.
    what.classList.toggle("prose", Boolean(rule));
    if (rule) refill(what, text, (each) => drawn(each));
    else write(what, named(text, onBoard?.question.medien));
    what.hidden = !text;
    const { pairs, tools, mend, offer, understood, reveal, call, form, onBoard: answers, measured, byLead, ruling } = forms.get(row);
    write(pairs.firstChild, unfold);
    keyed(pairs.lastChild, parts.map((part, index) => ({ id: String(index), part })), () => create("li"), (line, { part }) => write(line, part));
    form.show(target?.person, inquiry);
    answers.root.hidden = !onBoard;
    if (onBoard) answers.show(onBoard.office, onBoard.question);
    measured.hidden = !rule;
    byLead.hidden = !rule?.byLead;
    if (rule) write(measured, `${audience(rule.roles)}. ${rule.measured ?? ""}`.trim());
    ruling.show(rule && { ...rule, open: true, valid: false });
    call.hidden = !due;
    write(mend, mends);
    mend.hidden = !mends;
    write(understood, dismiss);
    understood.hidden = !dismiss;
    offer.hidden = !suggestion;
    write(reveal, look);
    reveal.hidden = !look;
    tools.hidden = understood.hidden && !look && !due;
    write(offer, toLead ? words("foryou.ask_lead") : steerable ? words("foryou.nudge") : words("foryou.copy"));
    offer.title = suggestion ?? "";
  }

  return (state) => {
    const entries = forYou(state);
    current = new Map(entries.map((entry) => [entry.id, entry]));
    write(element("for-you-count"), entries.length ? String(entries.length) : "");
    element("for-you-empty").hidden = entries.length > 0;
    const items = element("for-you-items");
    const within = items.contains(document.activeElement);
    keyed(items, entries, make, update);
    // Verschwindet ein Eintrag, soll der Fokus nicht mit ihm gehen.
    if (within && !items.contains(document.activeElement)) focus();
  };
}
