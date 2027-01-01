// „Aufgefallen“ am schwarzen Brett (Spec 3.9): alles Offene, was daraus wurde, und das Formular, mit dem der Nutzer selbst
// etwas dazulegt.

import { shortDate } from "../amounts.mjs";
import { button, create, keyed, once, refill, say, write } from "../dom.mjs";
import { authorOf, rolesOf } from "../knowledge.mjs";
import { isOpen, LONGEST, outcomeOf, shownOf, voicesOf, WAY_IDS, wayName } from "../observations.mjs";
import { list as listed, text } from "../texts.mjs";
import { choices, labelled, roleTicks, tick, ticked } from "./fields.mjs";
import { fillNote, noteCard } from "./note-card.mjs";

/**
 * @param {object} actions siehe `knowledgePart`
 * @param {(sentence: string, trouble?: boolean) => void} actions.tell sagt dem Nutzer, was daraus wurde
 */
export function observationsPart({ board, pick, refresh, tell }) {
  const root = create("section", "", "observed");
  say(root, { label: "observed.title" });
  let office = null;
  let all = false;
  /** Den Beitrag, zu dem gerade ein Grund gefragt ist. */
  let closing = null;

  const head = create("div", "", "observed-head");
  const count = create("span", "", "how-many");
  const title = create("h3");
  title.append(say(create("span"), { text: "observed.title" }), count);
  const [settled, settledBox] = tick("observed.show_settled");
  const add = say(button("", "choice", () => open(form, words)), { text: "observed.add" });
  head.append(title, settled, add);

  const form = create("form", "", "new-insight");
  form.hidden = true;
  const [way, words, proof] = [create("select"), create("textarea"), create("input")];
  Object.assign(words, { rows: 3, maxLength: LONGEST, required: true });
  Object.assign(proof, { type: "text", autocomplete: "off", maxLength: LONGEST });
  const roles = create("fieldset");
  const keep = say(create("button", "", "main-button"), { text: "observed.put_in" });
  form.append(say(create("h3"), { text: "observed.new" }), labelled("knowledge.kind", way), labelled("board.proof", proof), labelled("observed.what", words), roles, actions(keep, form));

  const close = create("form", "", "new-insight");
  close.hidden = true;
  const about = create("h3");
  const reason = create("input");
  Object.assign(reason, { type: "text", autocomplete: "off", maxLength: LONGEST, required: true });
  const shut = say(create("button", "", "main-button"), { text: "observed.close" });
  close.append(about, labelled("observed.reason", reason), actions(shut, close));

  const cards = create("ul", "", "cards");
  say(cards, { label: "observed.list" });
  cards.tabIndex = 0;
  const nothing = create("p", "", "nothing");
  root.append(head, form, close, cards, nothing);

  settledBox.addEventListener("change", () => {
    all = settledBox.checked;
    draw();
  });
  for (const [each, button, work] of [[form, keep, save], [close, shut, settle]]) {
    each.addEventListener("submit", (event) => {
      event.preventDefault();
      once(button, work);
    });
    each.addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      leave(each);
    });
  }

  function actions(main, from) {
    const row = create("div", "", "actions");
    row.append(main, say(button("", "quiet-button", () => leave(from)), { text: "kanban.cancel" }));
    return row;
  }

  function open(which, field) {
    for (const each of [form, close]) each.hidden = each !== which;
    tell("");
    field.focus();
  }

  function leave(from) {
    from.hidden = true;
    closing = null;
    add.focus();
  }

  async function save() {
    const place = office.id;
    const { answer, trouble } = await board.notice(place, { art: way.value, text: words.value, beleg: proof.value, fuer: ticked(roles) });
    if (!trouble) {
      leave(form);
      for (const field of [words, proof]) field.value = "";
      for (const box of roles.querySelectorAll("input")) box.checked = false;
    }
    tell(trouble ?? (answer.neu ? text("observed.added") : text("observed.known")), Boolean(trouble));
    await refresh(place);
  }

  async function settle() {
    const place = office.id;
    const { trouble } = await board.settle(place, closing, reason.value);
    if (!trouble) leave(close);
    tell(trouble ?? text("observed.is_closed"), Boolean(trouble));
    await refresh(place);
  }

  function ask(observation) {
    closing = observation.nummer;
    write(about, text("observed.close_this", { text: observation.text }));
    reason.value = "";
    open(close, reason);
  }

  function makeCard() {
    const card = noteCard(pick);
    card.append(create("div", "", "steps"));
    return card;
  }

  function fill(card, observation) {
    const { art, beleg, fuer, zeit } = observation;
    const author = authorOf(observation);
    card.className = [art, !isOpen(observation) && "settled"].filter(Boolean).join(" ");
    const lines = [
      [text("board.proof"), beleg], [text("board.for"), fuer.length ? listed(fuer) : ""],
      ...voicesOf(observation),
    ];
    fillNote(card, {
      number: wayName(art), title: observation.text, who: author.name, role: author.role || author.name, person: author.id,
      date: shortDate(zeit), lines: lines.filter(([, value]) => value).map(([label, value]) => ({ label, text: value })), note: outcomeOf(observation),
    }, office);
    const steps = isOpen(observation) ? [observation.nummer] : [];
    refill(card.lastChild, steps, () => steps.map(() => button(text("observed.close"), "choice", () => ask(observation))));
  }

  function draw() {
    const known = office.kanban?.beitraege ?? [];
    const shown = shownOf(known, all);
    const waiting = known.filter(isOpen).length;
    write(count, waiting ? String(waiting) : "");
    keyed(cards, shown.map((each) => ({ ...each, id: String(each.nummer) })), makeCard, fill);
    cards.hidden = !shown.length;
    settled.hidden = !all && known.length === waiting;
    write(nothing, shown.length || !office.kanban ? "" : text("observed.nothing"));
  }

  return {
    root,
    show(place) {
      const another = office?.id !== place.id;
      office = place;
      choices(way, WAY_IDS.map((id) => [id, wayName(id)]));
      const names = rolesOf(office);
      refill(roles, names, () => [say(create("legend"), { text: "knowledge.for_roles" }), ...roleTicks(names, ticked(roles))]);
      if (another) {
        for (const each of [form, close]) each.hidden = true;
        all = settledBox.checked = false;
      }
      draw();
    },
  };
}
