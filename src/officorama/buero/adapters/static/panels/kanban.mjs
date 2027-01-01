// Das Board groß, über dem Raum (Spec 2): Spalten mit Karten zum Ziehen, Fragen zum Beantworten, eine Zeile für eine neue Karte, Filter und rechts die
// offene Karte. Was wohin darf und wer neben wem liegt, sagt `kanban.mjs`.

import { button, create, keyed, once, refill, say, write } from "../dom.mjs";
import {
  answeredOf, arrow, beside, calledOf, choicesOf, columnsOf, emptyOf, isFiltered, isYou, keyOf, needsReason, NO_FILTER, ownerOf, refusal, shifted, spotAt, titleOf, towards, unsortable, urgencyOf, nameOf, wayOf,
} from "../kanban.mjs";
import { cardLine, filesUnknown, orphanOf } from "../dispatch.mjs";
import { named } from "../exhibits.mjs";
import { isExaminer } from "../roles.mjs";
import { look, roleColour } from "../room/colours.mjs";
import { BoardSearch, LONGEST, placeLine } from "../searching.mjs";
import { again } from "../team.mjs";
import { language, text } from "../texts.mjs";
import { commissionsPart } from "./commissions.mjs";
import { boardQuestion } from "./board-question.mjs";
import { kanbanCard } from "./kanban-card.mjs";
import { heirButtons } from "./heirs.mjs";
import { queuePart } from "./queue.mjs";

const YOUR_COLOUR = "var(--petrol)";
const UNASSIGNED = "var(--line-strong)";

/**
 * @param {object} actions
 * @param {ReturnType<import("../actions.mjs").boardOf>} actions.board
 * @param {ReturnType<import("../actions.mjs").mergeOf>} actions.merge
 * @param {ReturnType<import("../actions.mjs").queueOf>} actions.queue
 * @param {(person: string) => void} actions.pick öffnet die Karte einer Person
 * @param {(office: string) => Promise<void>} actions.refresh holt das Board dieses Büros neu
 * @param {object} actions.questions siehe `boardQuestion`
 * @param {() => void} actions.goThrough zeigt die Ideen eine nach der anderen
 */
export function kanbanPart({ board, merge, queue, pick, refresh, questions, goThrough }) {
  const root = create("div", "", "kanban");
  let filter = NO_FILTER;
  let everywhere = false;
  let state = null;
  let office = null;
  let columns = [];
  /** Die offene Karte. */
  let opened = null;
  /** Die Karte, die der Nutzer gerade zieht. Solange bleibt alles liegen, wo es ist. */
  let dragged = null;
  /** Wohin eine Karte soll, wenn der Nutzer sagt, warum sie wieder offen ist. */
  let pending = null;
  let drawn = "";
  /** Findet auch, was nur an der offenen Karte steht. */
  const search = new BoardSearch(board.search, () => draw(), { after: (step, milliseconds) => setTimeout(step, milliseconds), stop: (timer) => clearTimeout(timer) });
  /** Warum nur die Seite gesucht hat, solange es oben steht. */
  let unsearched = null;
  const forms = new WeakMap();

  const fresh = create("form", "", "fresh");
  const title = create("input");
  Object.assign(title, { type: "text", autocomplete: "off", maxLength: 140 });
  const role = create("select");
  const add = say(create("button", "", "main-button"), { text: "kanban.add" });
  const idea = say(button("", "choice", () => put("ideen", idea)), { text: "kanban.add_idea", title: "kanban.add_idea_hint" });
  fresh.append(title, role, add, idea);
  const filters = create("div", "", "filters");
  filters.setAttribute("role", "search");
  const [byPerson, byRole] = [create("select"), create("select")];
  const byWords = create("input");
  Object.assign(byWords, { type: "search", autocomplete: "off", maxLength: LONGEST });
  const reset = say(button("", "quiet-button", () => {
    filter = NO_FILTER;
    for (const node of [byPerson, byRole, byWords]) node.value = "";
    draw();
    byWords.focus();
  }), { text: "kanban.reset" });
  const all = create("label", "", "everywhere");
  const allBox = create("input");
  allBox.type = "checkbox";
  all.append(allBox, say(create("span"), { text: "kanban.all_offices" }));
  filters.append(byPerson, byRole, byWords, reset, all);
  const tools = create("div", "", "tools");
  tools.append(fresh, filters);

  const said = create("p", "", "news-line");
  said.setAttribute("role", "status");
  const hint = say(create("p", "", "hint"), { text: "kanban.keys" });
  hint.id = "kanban-keys";
  const line = create("div", "", "line");
  line.append(said, hint);

  const why = create("form", "", "why-open");
  const whyLabel = create("label");
  const whyField = create("input");
  Object.assign(whyField, { type: "text", autocomplete: "off", maxLength: 8_000 });
  whyLabel.append(create("span"), whyField);
  const whySend = say(create("button", "", "main-button"), { text: "kanban.reopen" });
  why.append(whyLabel, whySend, say(button("", "quiet-button", () => letGo()), { text: "kanban.cancel" }));
  why.hidden = true;

  const lanes = create("div", "", "lanes");
  const detail = kanbanCard({ board, merge, pick, open, move, passOn, tell, refresh, close: () => closeCard(), asking: questions, exhibits: questions.exhibits });
  const stage = create("div", "", "stage");
  stage.append(lanes, detail.root);
  const landing = queuePart(queue, (number) => open(office.id, number));
  const commissions = commissionsPart(board, { open: (number) => open(office.id, number), ask: (question) => showQuestion(question), refresh });
  fresh.append(commissions.start);
  root.append(tools, line, why, landing.root, commissions.root, stage);

  function tell(words, trouble = false) {
    write(said, words);
    said.classList.toggle("trouble", trouble);
  }

  const places = () => (everywhere ? state.bueros.filter(({ kanban }) => kanban) : [office]);
  const entryOf = (id) => columns.flatMap(({ entries }) => entries).find((entry) => entry.id === id);
  const columnOf = (id) => columns.find((column) => column.id === id);
  const itemOf = (id) => [...lanes.querySelectorAll("li")].find((node) => node.dataset.key === id);
  const focusOn = (id) => itemOf(id)?.querySelector("button, input")?.focus();

  // --- Neue Karte -------------------------------------------------------------------------------------------------------

  /** Die Zeile bleibt offen für die nächste. Ohne Rolle verteilt die Leitung die Karte. */
  function put(column, press) {
    const titel = title.value.trim();
    if (!titel) return title.focus();
    const place = office.id;
    return once(press, async () => {
      const { answer, trouble } = await board.create(place, { titel, spalte: column, fuer: role.value ? { name: role.value, person: null } : null });
      if (trouble) return tell(trouble, true);
      // Tippt der Nutzer schon die nächste, bleibt sie stehen.
      if (title.value.trim() === titel) title.value = "";
      await refresh(place);
      tell(text("kanban.added", { number: String(answer.nummer), column: titleOf(answer.spalte) }));
    });
  }
  fresh.addEventListener("submit", (event) => {
    event.preventDefault();
    put("als_naechstes", add);
  });

  // --- Filter -----------------------------------------------------------------------------------------------------------

  for (const [node, name] of [[byPerson, "person"], [byRole, "role"], [byWords, "words"]]) {
    node.addEventListener("input", () => {
      filter = { ...filter, [name]: node.value };
      draw();
    });
  }
  allBox.addEventListener("change", () => {
    everywhere = allBox.checked;
    draw();
  });

  function drawTools() {
    Object.assign(title, { placeholder: text("kanban.new_hint"), ariaLabel: text("kanban.new_label") });
    role.ariaLabel = text("kanban.meant_for");
    fill(role, text("kanban.lead_decides"), office.rollen.filter(({ name }) => !isExaminer(name)).map(({ name }) => ({ id: name, name })));
    const { people, roles } = choicesOf(places());
    byPerson.ariaLabel = text("kanban.by_person");
    byRole.ariaLabel = text("kanban.by_role");
    fill(byPerson, text("kanban.everybody"), people);
    fill(byRole, text("kanban.all_roles"), roles.map((name) => ({ id: name, name })));
    // Wen es nicht mehr zur Wahl gibt, nach dem filtert auch nichts.
    filter = { ...filter, person: byPerson.value, role: byRole.value };
    Object.assign(byWords, { placeholder: text("kanban.by_words"), ariaLabel: text("kanban.by_words") });
    reset.hidden = !isFiltered(filter);
    all.hidden = state.bueros.filter(({ board: any }) => any).length < 2 && !everywhere;
  }

  function fill(select, first, choices) {
    const chosen = select.value;
    refill(select, [first, choices], () => [{ id: "", name: first }, ...choices].map(({ id, name }) => {
      const node = create("option", name);
      node.value = id;
      return node;
    }));
    select.value = choices.some(({ id }) => id === chosen) ? chosen : "";
  }

  // --- Verschieben ------------------------------------------------------------------------------------------------------

  /** Zieht eine Karte weiter. Was von hier aus nicht geht, sagt es sofort, alles andere entscheidet der Server. */
  async function move({ office: place, card }, column, spot = {}) {
    const obstacle = refusal(card, column, place);
    if (obstacle) return tell(obstacle, true);
    if (needsReason(card.spalte, column)) return askWhy({ place, card, column, spot });
    return carryOut({ place, card, column, spot });
  }

  async function carryOut({ place, card, column, spot, grund = "" }) {
    const { trouble } = await board.move(place.id, card.nummer, { spalte: column, ...spot, grund });
    if (trouble) tell(trouble, true);
    await refresh(place.id);
    // Erst wenn sie wirklich dort liegt.
    if (!trouble) tell(text(column === card.spalte ? "kanban.ordered" : "kanban.moved", { number: String(card.nummer), column: titleOf(column) }));
    return !trouble;
  }

  /** Eine verwaiste Karte geht an jemanden, der da ist. Mit der Zeile verschwindet auch der Knopf, darum geht der Fokus zur Karte. */
  async function passOn(place, { nummer }, { id, name }) {
    const { trouble } = await board.passOn(place.id, nummer, id);
    await refresh(place.id);
    tell(trouble ?? text("kanban.passed_on", { number: String(nummer), who: name }), Boolean(trouble));
    if (!trouble) focusOn(keyOf(place.id, nummer));
  }

  function askWhy(goal) {
    pending = goal;
    write(whyLabel.firstChild, text("kanban.why", { number: String(goal.card.nummer) }));
    whyField.value = "";
    why.hidden = false;
    whyField.focus();
  }

  function letGo() {
    if (!pending) return;
    const { place, card } = pending;
    pending = null;
    why.hidden = true;
    focusOn(keyOf(place.id, card.nummer));
  }
  why.addEventListener("submit", (event) => {
    event.preventDefault();
    const grund = whyField.value.trim();
    if (!grund) return whyField.focus();
    return once(whySend, async () => {
      const goal = pending;
      // Mit `Esc` ist die Zeile vielleicht schon zu, oder sie fragt nach einer anderen Karte.
      if ((await carryOut({ ...goal, grund })) && pending === goal) letGo();
    });
  });

  const laneAt = (target) => target.closest?.(".lane") ?? null;
  const unmark = () => {
    for (const node of lanes.querySelectorAll(".above, .below, .denied, .open-for")) node.classList.remove("above", "below", "denied", "open-for");
  };

  /** Vor der wievielten Karte dieser Spalte sie läge, ohne sich selbst mitzuzählen. */
  function indexAt(lane, y) {
    const items = [...lane.querySelectorAll("li")].filter((node) => node.dataset.key !== dragged.id);
    const found = items.findIndex((node) => {
      const { top, height } = node.getBoundingClientRect();
      return y < top + height / 2;
    });
    return { items, index: found < 0 ? items.length : found };
  }

  lanes.addEventListener("dragstart", (event) => {
    const item = event.target.closest?.("li");
    const entry = item && entryOf(item.dataset.key);
    if (!entry?.card) return event.preventDefault();
    dragged = entry;
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", `${entry.card.nummer} ${entry.card.titel}`);
    // Erst nachdem der Browser sein Bild davon gemacht hat.
    requestAnimationFrame(() => item.classList.add("dragged"));
    return tell("");
  });
  lanes.addEventListener("dragover", (event) => {
    const lane = laneAt(event.target);
    if (!dragged || !lane) return;
    unmark();
    const column = columnOf(lane.dataset.key);
    const obstacle = refusal(dragged.card, column.id, dragged.office) ?? unsortable(dragged.card, column);
    tell(obstacle ?? "", obstacle !== null);
    if (obstacle) return lane.classList.add("denied");
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    lane.classList.add("open-for");
    if (column.reordered) return;
    const { items, index } = indexAt(lane, event.clientY);
    if (items[index]) items[index].classList.add("above");
    else items.at(-1)?.classList.add("below");
  });
  lanes.addEventListener("drop", (event) => {
    const lane = laneAt(event.target);
    if (!dragged || !lane) return;
    event.preventDefault();
    const { items, index } = indexAt(lane, event.clientY);
    const others = items.map((node) => entryOf(node.dataset.key));
    // Steht dort eine gesuchte Nummer oben, kommt sie an den Platz, der ihr zusteht: Zwischen welchen Karten er liegt, sieht der Nutzer gerade nicht.
    move(dragged, lane.dataset.key, columnOf(lane.dataset.key).reordered ? {} : spotAt(others, dragged.office.id, index));
  });
  lanes.addEventListener("dragend", () => {
    lanes.querySelector(".dragged")?.classList.remove("dragged");
    unmark();
    dragged = null;
    draw();
  });

  lanes.addEventListener("keydown", (event) => {
    const item = event.target.closest("li");
    const way = arrow(event.key);
    if (!item || !way || event.ctrlKey || event.altKey || event.metaKey || event.target.matches("input")) return;
    event.preventDefault();
    const entry = entryOf(item.dataset.key);
    if (!event.shiftKey) return focusOn(beside(columns, entry.id, way));
    if (!entry.card) return undefined;
    const [across, down] = way;
    if (across) {
      const { spalte, nummer } = entry.card;
      const goal = towards(spalte, across);
      return goal ? move(entry, goal) : tell(text("kanban.no_further", { number: String(nummer), column: titleOf(spalte) }), true);
    }
    const column = columnOf(entry.card.spalte);
    const obstacle = refusal(entry.card, column.id) ?? unsortable(entry.card, column);
    if (obstacle) return tell(obstacle, true);
    const spot = shifted(column.entries, entry.id, down);
    return spot && move(entry, entry.card.spalte, spot);
  });

  // --- Offene Karte -----------------------------------------------------------------------------------------------------

  lanes.addEventListener("click", (event) => {
    const item = event.target.closest("li");
    const entry = item && entryOf(item.dataset.key);
    if (event.target.closest(".heirs")) return;
    // Neben einer Fundstelle führt der Klick zur ersten.
    if (entry?.card) open(entry.office.id, entry.card.nummer, entry.places[event.target.closest(".found")?.dataset.at ?? 0]);
    else if (event.target.closest(".about")) open(entry.office.id, entry.question.karte);
  });

  /** @param {import("../searching.mjs").Place} [spot] die Stelle, zu der es darin geht */
  function open(place, number, spot) {
    // Eine Karte braucht den Platz, den ein Film in einer Frage sich nahm.
    questions.exhibits.leave();
    opened = { office: place, number };
    draw();
    detail.focus();
    if (spot) detail.reveal(spot, filter.words);
  }

  /** Bringt eine offene Frage ins Bild, mit dieser Datei offen. Ist sie beantwortet, zeigt es ihre Karte, und hängt sie an keiner, die Antwort. */
  function showQuestion({ nummer, karte }, file) {
    filter = NO_FILTER;
    for (const node of [byPerson, byRole, byWords]) node.value = "";
    opened = null;
    draw();
    const item = itemOf(keyOf(office.id, nummer));
    if (!item && karte !== null) return open(office.id, karte);
    if (!item) return tell(text("kanban.already_answered", { number: String(nummer), answer: office.kanban?.fragen.find((each) => each.nummer === nummer)?.antwort ?? "–" }));
    item.scrollIntoView({ block: "nearest" });
    const form = forms.get(item);
    return file && form.reveal(file) ? undefined : form.focus();
  }

  function closeCard() {
    const id = keyOf(opened.office, opened.number);
    opened = null;
    draw();
    if (itemOf(id)) focusOn(id);
    else lanes.querySelector("li button")?.focus();
  }

  root.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.defaultPrevented || !(pending || opened)) return;
    event.preventDefault();
    if (pending) letGo();
    else closeCard();
  });

  async function answerHere(place, question, words, reason) {
    const result = await questions.answer(place, question, words, reason);
    if (!result.trouble) tell(text("kanban.answered", { number: String(question.nummer), answer: words }));
    return result;
  }

  // --- Zeichnen ---------------------------------------------------------------------------------------------------------

  function makeLane({ id }) {
    const lane = create("section", "", `lane ${id}`);
    const head = create("h3");
    head.append(create("span"), create("span", "", "how-many"));
    const cards = create("ul", "", "cards");
    lane.append(head, cards, create("p", "", "nothing"));
    if (id === "fragen") {
      const lately = create("section", "", "lately");
      lately.tabIndex = 0;
      lane.append(lately);
    }
    if (id === "ideen") head.after(say(button("", "quiet-button through", goThrough), { text: "ideas.go_through", title: "ideas.go_through_hint" }));
    return lane;
  }

  function makeCard() {
    const item = create("li");
    item.draggable = true;
    const top = create("p", "", "top");
    top.append(create("span", "", "number"), create("span", "", "urgency"), create("span", "", "author"));
    const press = create("button", "", "card-title");
    press.type = "button";
    press.setAttribute("aria-describedby", hint.id);
    item.append(top, press, create("div", "", "places"), create("p", "", "waits"), say(create("p", "", "unknown-files"), { text: "kanban.files_unknown" }), create("p", "", "note"), create("p", "", "project"), create("div", "", "heirs"));
    return item;
  }

  function makeQuestion() {
    const item = create("li", "", "question");
    const top = create("p", "", "top");
    top.append(create("span", "", "number"), create("span", "", "author"));
    const part = boardQuestion({ ...questions, answer: answerHere });
    forms.set(item, part);
    item.append(top, create("p", "", "text"), create("p", "", "background"), part.root, button("", "about quiet-button", () => {}), create("p", "", "project"));
    return item;
  }

  function colourOf(place, owner) {
    if (!owner) return UNASSIGNED;
    if (isYou(owner.id)) return YOUR_COLOUR;
    const here = place.personen.find(({ id }) => id === owner.id);
    return here ? look(here).desk : roleColour(owner.role, place);
  }

  function drawCard(item, { id, office: place, card, places: found }) {
    const [top, press, spots, waits, unknown, note, project, heirs] = item.children;
    const [number, urgency, who] = top.children;
    const owner = ownerOf(card);
    item.style.setProperty("--role", colourOf(place, owner));
    item.classList.toggle("chosen", opened !== null && keyOf(opened.office, opened.number) === id);
    write(number, calledOf(card));
    write(urgency, card.prioritaet === "normal" ? "" : urgencyOf(card.prioritaet));
    urgency.dataset.priority = card.prioritaet;
    write(who, owner?.name ?? (card.spalte === "als_naechstes" ? text("kanban.lead_decides") : ""));
    who.classList.toggle("nobody", !owner);
    write(press, card.titel);
    refill(spots, found, () => found.map((each, index) => {
      const row = create("p", placeLine(each), "found");
      row.dataset.at = index;
      return row;
    }));
    write(waits, cardLine(card, place));
    unknown.hidden = !filesUnknown(card);
    write(note, again(card));
    write(project, everywhere ? place.name : "");
    heirButtons(heirs, orphanOf(card, place)?.heirs ?? [], [id], (heir) => passOn(place, card, heir));
  }

  /** Was der Nutzer eben beantwortet hat und bei wem es ist. */
  function drawAnswered(part, answered) {
    part.hidden = !answered.length;
    part.setAttribute("aria-label", text("kanban.answered_lately"));
    refill(part, [language(), everywhere, answered.map(({ id, office: place, question }) => [id, place.name, question.antwort, wayOf(question, state.zeit)])], () => {
      const rows = create("ul");
      rows.append(...answered.map(({ office: place, question }) => {
        const row = create("li", "", "answered");
        const way = create("p", wayOf(question, state.zeit), "way");
        way.classList.toggle("trouble", question.zustellung.stand === "nicht_zustellbar");
        row.append(create("p", `${calledOf(question)} · ${named(question.frage, question.medien)}`, "text"), create("p", text("kanban.answered_with", { answer: question.antwort }), "background"), way);
        if (everywhere) row.append(create("p", place.name, "project"));
        return row;
      }));
      return [create("h4", text("kanban.answered_lately")), rows];
    });
  }

  function drawQuestion(item, { office: place, question }) {
    const [top, words, background, form, about, project] = item.children;
    write(top.children[0], calledOf(question));
    write(top.children[1], nameOf(question.von));
    write(words, named(question.frage, question.medien));
    const meanwhile = question.antwort === null ? "" : text("kanban.answered_meanwhile", { answer: question.antwort });
    write(background, meanwhile || named(question.hintergrund, question.medien));
    forms.get(item).show(place.id, question);
    form.hidden = false;
    about.hidden = question.karte === null;
    if (question.karte !== null) write(about, text("kanban.about_card", { number: String(question.karte) }));
    write(project, everywhere ? place.name : "");
  }

  function draw() {
    if (!office || dragged) return;
    drawTools();
    landing.show(office, state.zeit);
    commissions.show(office);
    search.look(places(), filter.words);
    if (search.trouble !== unsearched) {
      unsearched = search.trouble;
      tell(unsearched ? text("kanban.searched_here_only", { reason: unsearched }) : "", unsearched !== null);
    }
    columns = columnsOf(places(), filter, (id) => questions.drafts.has(id), search.hits);
    drawLanes();
    const place = opened && state.bueros.find(({ id }) => id === opened.office);
    if (!place) opened = null;
    detail.show(place, opened?.number ?? 0, state.zeit);
    root.classList.toggle("with-card", place !== null);
  }

  /** Der Stand kommt zweimal je Sekunde, das Board ändert sich selten: Bei 200 Karten lohnt es sich, vorher nachzusehen. */
  function drawLanes() {
    const answered = answeredOf(places(), filter, state.zeit);
    const facts = JSON.stringify([
      language(), filter, search.version, search.waiting, everywhere, opened, [...questions.drafts], [...questions.reasons], answered.map(({ id }) => id),
      places().map(({ id, name, kanban, personen, zustellen }) => [id, name, kanban?.aenderung, zustellen?.pruefungen, zustellen?.verwaist, zustellen?.dateien, zustellen?.unterwegs, personen.map((one) => [one.id, one.tisch, one.rolle])]),
    ]);
    if (facts === drawn) return;
    drawn = facts;
    const within = lanes.contains(document.activeElement);
    const before = within && document.activeElement.closest("li")?.dataset.key;
    keyed(lanes, columns, makeLane, (lane, { id, entries }) => {
      const [head, cards, nothing, lately] = [...lane.children].filter((node) => !node.classList.contains("through"));
      write(head.firstChild, titleOf(id));
      write(head.lastChild, String(entries.length));
      cards.setAttribute("aria-label", titleOf(id));
      cards.hidden = !entries.length;
      // Durchgehen kann der Nutzer nur die Ideen des Büros, das er sieht.
      if (id === "ideen") lane.querySelector(".through").hidden = !entries.some((entry) => entry.office.id === office.id);
      keyed(cards, entries, id === "fragen" ? makeQuestion : makeCard, id === "fragen" ? drawQuestion : drawCard);
      if (lately) drawAnswered(lately, answered);
      write(nothing, entries.length ? "" : isFiltered(filter) ? text(search.waiting ? "kanban.searching" : "kanban.nothing_found") : emptyOf(id));
    });
    // In einer anderen Spalte hat dieselbe Karte ein neues Element. Der Fokus geht mit ihr; ist sie weg, etwa eine beantwortete Frage, zur nächsten.
    if (within && !lanes.contains(document.activeElement)) (itemOf(before)?.querySelector("button") ?? lanes.querySelector("li button"))?.focus();
  }

  return {
    root,
    open: (number) => open(office.id, number),
    showQuestion,
    /** @param {object} next der Stand, je Büro mit `kanban` @param {object} place das Büro, das zu sehen ist */
    show(next, place) {
      const another = office?.id !== place.id;
      [state, office] = [next, place];
      if (another) {
        tell("");
        unsearched = null;
        if (pending) [pending, why.hidden] = [null, true];
        if (!everywhere) opened = null;
      }
      draw();
    },
  };
}
