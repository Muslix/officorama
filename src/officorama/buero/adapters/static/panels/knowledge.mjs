// Das Wissen eines Büros mit Board, am schwarzen Brett (Spec 3.9): suchen, filtern, eintragen, ersetzen und für überholt erklären.

import { shortDate } from "../amounts.mjs";
import { button, create, keyed, once, refill, say, write } from "../dom.mjs";
import { authorOf, found, isFiltered, isUnread, KIND_IDS, kindName, NO_FILTER, rolesOf, stepsFor } from "../knowledge.mjs";
import { alsoAt } from "../observations.mjs";
import { list as listed, text } from "../texts.mjs";
import { choices, labelled, roleTicks, tick, ticked } from "./fields.mjs";
import { fillNote, noteCard } from "./note-card.mjs";
import { observationsPart } from "./observations.mjs";

const STEP_NAMES = { gilt: "knowledge.still_valid", ersetzen: "knowledge.replace", ueberholt: "knowledge.outdate" };

/**
 * @param {object} actions
 * @param {ReturnType<import("../actions.mjs").boardOf>} actions.board
 * @param {(person: string) => void} actions.pick
 * @param {(office: string) => Promise<void>} actions.refresh holt das Board dieses Büros neu
 */
export function knowledgePart({ board, pick, refresh }) {
  const root = create("div", "", "knowledge");
  let filter = NO_FILTER;
  let state = null;
  let office = null;
  let pinned = [];
  /** Den Eintrag ersetzt der neue, der gerade im Formular steht. */
  let replacing = null;
  const facts = new WeakMap();

  const tools = create("div", "", "tools");
  tools.setAttribute("role", "search");
  const [byWords, byKind, byRole] = [create("input"), create("select"), create("select")];
  Object.assign(byWords, { type: "search", autocomplete: "off" });
  const [old, oldBox] = tick("knowledge.show_outdated");
  const reset = say(button("", "quiet-button", () => {
    clearFilter();
    draw();
    byWords.focus();
  }), { text: "kanban.reset" });
  const add = say(button("", "main-button", () => openForm()), { text: "knowledge.add" });
  tools.append(byWords, byKind, byRole, old, reset, add);

  const hints = create("div", "", "hints");
  const onFile = create("p");
  const take = say(button("", "choice", () => once(take, takeOver)), { text: "knowledge.take_over" });
  onFile.append(create("span"), take);
  const unread = create("p");
  const showUnread = button("", "choice", () => {
    filter = { ...(filter.check ? filter : NO_FILTER), check: !filter.check };
    showFilter();
    draw();
  });
  unread.append(create("span"), showUnread);
  hints.append(onFile, unread);
  const said = create("p", "", "news-line");
  said.setAttribute("role", "status");

  const form = create("form", "", "new-insight");
  form.hidden = true;
  const formTitle = create("h3");
  const [kind, title, words, proof] = [create("select"), create("input"), create("textarea"), create("input")];
  Object.assign(title, { type: "text", autocomplete: "off", maxLength: 140, required: true });
  Object.assign(words, { rows: 4, maxLength: 600 });
  Object.assign(proof, { type: "text", autocomplete: "off", maxLength: 300 });
  const roles = create("fieldset");
  const keep = say(create("button", "", "main-button"), { text: "kanban.save" });
  const actions = create("div", "", "actions");
  actions.append(keep, say(button("", "quiet-button", () => closeForm()), { text: "kanban.cancel" }));
  form.append(formTitle, labelled("knowledge.kind", kind), labelled("kanban.field_title", title), labelled("knowledge.text", words), labelled("board.proof", proof), roles, actions);

  const notes = create("ul", "", "cards");
  say(notes, { label: "knowledge.list" });
  notes.tabIndex = 0;
  const nothing = create("p", "", "nothing");
  const observed = observationsPart({ board, pick, refresh, tell });
  root.append(tools, hints, said, form, observed.root, notes, nothing);

  for (const [node, name] of [[byKind, "kind"], [byRole, "role"], [byWords, "words"]]) {
    node.addEventListener("input", () => {
      filter = { ...filter, [name]: node.value };
      draw();
    });
  }
  oldBox.addEventListener("change", () => {
    filter = { ...filter, outdated: oldBox.checked };
    draw();
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    once(keep, save);
  });
  form.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    closeForm();
  });

  function tell(sentence, trouble = false) {
    write(said, sentence);
    said.classList.toggle("trouble", trouble);
  }

  function showFilter() {
    [byWords.value, byKind.value, byRole.value, oldBox.checked] = [filter.words, filter.kind, filter.role, filter.outdated];
  }

  function clearFilter() {
    filter = NO_FILTER;
    showFilter();
  }

  /** @param {object | null} insight den der neue ersetzt */
  function openForm(insight = null) {
    replacing = insight;
    write(formTitle, insight ? text("knowledge.replaces", { number: String(insight.nummer), title: insight.titel }) : text("knowledge.new"));
    kind.value = insight?.art ?? "entscheidung";
    [title.value, words.value, proof.value] = [insight?.titel ?? "", insight?.text ?? "", insight?.beleg ?? ""];
    roles.replaceChildren(say(create("legend"), { text: "knowledge.for_roles" }), ...roleTicks(rolesOf(office), insight?.fuer));
    form.hidden = false;
    tell("");
    title.focus();
  }

  function closeForm() {
    form.hidden = true;
    replacing = null;
    add.focus();
  }

  async function save() {
    const place = office.id;
    const old = replacing;
    const { answer, trouble } = await board.note(place, {
      art: kind.value, titel: title.value, text: words.value, beleg: proof.value,
      fuer: ticked(roles), ersetzt: old?.nummer ?? null,
    });
    if (!trouble) {
      closeForm();
      // Sonst verdeckte ein Filter, was gerade dazukam.
      clearFilter();
    }
    tell(trouble ?? (old ? text("knowledge.replaced", { number: String(answer.nummer), old: String(old.nummer) }) : text("knowledge.added", { number: String(answer.nummer) })), Boolean(trouble));
    await refresh(place);
  }

  async function takeOver() {
    const place = office.id;
    const { answer, trouble } = await board.takeOver(place);
    const left = answer?.bleibt ?? [];
    tell(trouble ?? [text("knowledge.taken_over", { count: answer.uebernommen }), left.length ? text("knowledge.stays", { titles: listed(left) }) : ""].filter(Boolean).join(" "), Boolean(trouble));
    await refresh(place);
  }

  async function judge(insight, validity) {
    const place = office.id;
    const { trouble } = await board.judge(place, insight.nummer, validity);
    const number = String(insight.nummer);
    tell(trouble ?? (validity === "gilt" ? text("knowledge.confirmed", { number }) : text("knowledge.outdated", { number })), Boolean(trouble));
    await refresh(place);
  }

  function makeNote() {
    const card = noteCard(pick);
    card.append(create("div", "", "steps"));
    return card;
  }

  function fill(card, insight) {
    if (insight.decision) {
      card.className = "decision";
      fillNote(card, { ...insight, number: "", note: "" }, office);
      return;
    }
    facts.set(card, insight);
    const { nummer, art, titel, text: whole, grund, beleg, fuer, frage, ueberholt, ersetzt_durch: next } = insight;
    const author = authorOf(insight);
    const checking = isUnread(insight, state.zeit);
    card.className = [art, ueberholt && "outdated", (checking || insight.vorschlag) && "unread"].filter(Boolean).join(" ");
    const lines = [
      ["knowledge.reason", grund], ["board.proof", beleg], ["board.for", fuer.length ? listed(fuer) : ""],
      ["observed.also_noticed", alsoAt(insight, office.kanban.beitraege)],
      ["knowledge.from", frage === null ? "" : text("kanban.question_number", { number: String(frage) })],
    ];
    const note = next !== null ? text("knowledge.replaced_by", { number: String(next) }) : ueberholt ? text("knowledge.is_outdated") : checking ? text("knowledge.unread") : insight.vorschlag ? text("knowledge.proposed") : "";
    fillNote(card, {
      number: text("knowledge.head", { number: String(nummer), kind: kindName(art) }), title: titel, who: author.name, role: author.role || author.name, person: author.id,
      date: shortDate(insight.zeit), more: whole, lines: lines.filter(([, words]) => words).map(([label, words]) => ({ label: text(label), text: words })), note,
    }, office);
    const steps = stepsFor(insight, state.zeit);
    refill(card.lastChild, steps, () => steps.map((step) => {
      const press = button(text(STEP_NAMES[step]), "choice", () => {
        const now = facts.get(card);
        if (step === "ersetzen") openForm(now);
        else once(press, () => judge(now, step));
      });
      return press;
    }));
  }

  function draw() {
    const all = office.kanban?.wissen ?? [];
    const shown = found(all, filter, state.zeit);
    const first = isFiltered(filter) ? [] : pinned;
    keyed(notes, [...first, ...shown.map((each) => ({ ...each, id: String(each.nummer) }))], makeNote, fill);
    notes.hidden = !shown.length && !first.length;
    write(nothing, shown.length ? "" : !office.kanban ? "" : isFiltered(filter) ? text("knowledge.nothing_found") : text("knowledge.nothing"));
    reset.hidden = !isFiltered(filter);
    const waiting = office.board?.noch_in_dateien ?? 0;
    onFile.hidden = !waiting;
    write(onFile.firstChild, waiting ? text("knowledge.on_file", { count: waiting }) : "");
    const count = all.filter((each) => isUnread(each, state.zeit)).length;
    unread.hidden = !count && !filter.check;
    write(unread.firstChild, count ? text("knowledge.to_check", { count }) : text("knowledge.all_checked"));
    write(showUnread, filter.check ? text("knowledge.show_all") : text("knowledge.show_these"));
    hints.hidden = onFile.hidden && unread.hidden;
  }

  return {
    root,
    /** @param {object[]} notes was immer vorn hängt: die Änderung aus dem Rückblick, wie `boardNotes` sie nennt */
    show(next, place, notes) {
      const another = office?.id !== place.id;
      [state, office, pinned] = [next, place, notes];
      if (another) {
        form.hidden = true;
        replacing = null;
        tell("");
      }
      Object.assign(byWords, { placeholder: text("knowledge.search"), ariaLabel: text("knowledge.search") });
      byKind.ariaLabel = text("knowledge.by_kind");
      byRole.ariaLabel = text("kanban.by_role");
      choices(byKind, [["", text("knowledge.all_kinds")], ...KIND_IDS.map((id) => [id, kindName(id)])]);
      choices(kind, KIND_IDS.map((id) => [id, kindName(id)]));
      choices(byRole, [["", text("kanban.all_roles")], ...rolesOf(office).map((name) => [name, name])]);
      if (another) clearFilter();
      observed.show(office);
      draw();
    },
  };
}
