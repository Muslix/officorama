// Eine Karte vom Board, offen neben den Spalten (Spec 2): lesen, bearbeiten, kommentieren, weiterschieben. Was der Nutzer gerade schreibt, bleibt stehen,
// egal was sich währenddessen an der Karte ändert.

import { moment } from "../amounts.mjs";
import { canEnlist, checkLine, needLine, orphanOf, shelvedLine, standLine, unsureLine } from "../dispatch.mjs";
import { button, create, keyed, once, refill, say, write } from "../dom.mjs";
import { evidenceOf } from "../evidence.mjs";
import { named, shareOut } from "../exhibits.mjs";
import { EFFORT_CHOICES, effortOf } from "../ideas.mjs";
import { arrivalOf, calledOf, Draft, gateChoices, gated, handoverOf, keyOf, nameOf, ownerOf, PRIORITIES, receiversOf, returnedOf, stepsFrom, titleOf, urgencyOf, wayOf } from "../kanban.mjs";
import { shortId } from "../merging.mjs";
import { paragraphOf } from "../searching.mjs";
import { text } from "../texts.mjs";
import { anywayQuestion } from "./anyway.mjs";
import { boardQuestion } from "./board-question.mjs";
import { heirButtons } from "./heirs.mjs";
import { mergePart } from "./merging.mjs";
import { drawn } from "./prose.mjs";

/** Was in der Karte steht und sich ändern lässt, in dieser Reihenfolge. */
const FIELDS = [
  { name: "titel", label: "kanban.field_title", rows: 0, most: 140 },
  { name: "beschreibung", label: "kanban.field_description", rows: 9, most: 20_000 },
  { name: "fertig_wenn", label: "kanban.field_done_when", rows: 3, most: 8_000 },
  { name: "nutzen", label: "ideas.benefit", rows: 2, most: 8_000 },
  { name: "aufwand", label: "ideas.effort", select: true },
  { name: "erster_schritt", label: "ideas.first_step", rows: 2, most: 8_000 },
  { name: "dateien", label: "kanban.field_files", rows: 3 },
  { name: "braucht", label: "kanban.field_needs", rows: 0 },
];
const labelOf = (name) => (name === "nur_bei" ? text("kanban.field_only") : text(FIELDS.find((each) => each.name === name).label));
const DID = {
  angelegt: "kanban.did_create", geaendert: "kanban.did_edit", eingeplant: "kanban.did_plan", zurueckgestellt: "kanban.did_shelve", geordnet: "kanban.did_order",
  priorisiert: "kanban.did_prioritise", verteilt: "kanban.did_assign", genommen: "kanban.did_take", zurueckgegeben: "kanban.did_give_back", zum_pruefen: "kanban.did_submit",
  gut: "kanban.did_approve", wieder_offen: "kanban.did_reopen", ausgeblendet: "kanban.did_hide", eingeblendet: "kanban.did_show", wiederhergestellt: "kanban.did_restore",
  spaeter: "kanban.did_postpone", abgelehnt: "kanban.did_decline", zurueckgenommen: "kanban.did_undecide",
  uebergabe: "kanban.did_hand_over", weitergegeben: "kanban.did_pass_on",
  zugestellt: "kanban.did_get", liegen_geblieben: "kanban.did_leave", zustellung_zurueckgenommen: "kanban.did_miss", pruefung_erledigt: "kanban.did_spare", an_leitung: "kanban.did_escalate",
  frei_geworden: "kanban.did_free", freigabe_weg: "kanban.did_revoke", freigabe_da: "kanban.did_grant", zusammengefuehrt: "kanban.did_merge", nicht_zusammengefuehrt: "kanban.did_bounce", erneut_pruefen: "kanban.did_check_again",
  auftrag: "kanban.did_commission",
};
/** Womit sie hierher kam, über dem Text dazu. */
const ARRIVED = { zum_pruefen: "exhibits.submitted", zurueckgegeben: "exhibits.given_back", wieder_offen: "exhibits.reopened" };
/** Ein früherer Wert, wie der Nutzer ihn liest. */
const readable = (name, value) => (name === "aufwand" && value ? effortOf(value) : value);
/** Trennt in der Auswahl „für wen“ Rollen von Personen. */
const ROLE = "role:";
const PERSON = "person:";

/** Was Git über den abgegebenen Stand sagte. */
const REACHED = {
  offen: "kanban.did_reach_wait", konflikt: "kanban.did_reach_clash", im_hauptbranch: "kanban.did_reach_main",
  kommt_nicht: "kanban.did_reach_never", unbekannt: "kanban.did_reach_silent",
};

/** Eine Zeile aus dem Verlauf. @returns {string} */
function deed({ wer, was, text: words }) {
  if (was === "hauptbranch") return text(REACHED[words]);
  if (was === "verteilt" && !words) return text("kanban.did_unassign", { who: nameOf(wer) });
  const about = was === "priorisiert" ? urgencyOf(words) : was === "zusammengefuehrt" ? shortId(words) : words;
  const said = text(DID[was], { who: nameOf(wer) });
  return about ? text("kanban.did_with", { did: said, about }) : said;
}

/** Was in der Auswahl „für wen“ gewählt ist. */
const meantFor = ({ fuer }) => (fuer ? (fuer.person ? PERSON + fuer.person : ROLE + fuer.name) : "");

function option(value, words) {
  const node = create("option", words);
  node.value = value;
  return node;
}

/** Überschrift und Inhalt. Leer steht er nicht da. */
function section(key, ...nodes) {
  const root = create("section");
  root.append(say(create("h4"), { text: key }), ...nodes);
  return root;
}

/**
 * @param {object} actions
 * @param {ReturnType<import("../actions.mjs").boardOf>} actions.board
 * @param {(person: string) => void} actions.pick öffnet die Karte einer Person
 * @param {(office: string, number: number) => void} actions.open öffnet eine andere Karte
 * @param {(entry: {office: object, card: object}, column: string) => void} actions.move
 * @param {(office: object, card: object, heir: {id: string, name: string}) => Promise<void>} actions.passOn gibt eine verwaiste Karte weiter
 * @param {(words: string, trouble?: boolean) => void} actions.tell
 * @param {(office: string) => void} actions.refresh holt das Board dieses Büros neu
 * @param {() => void} actions.close
 * @param {object} actions.asking siehe `boardQuestion`
 * @param {ReturnType<import("./exhibits.mjs").exhibitStage>} actions.exhibits
 * @param {ReturnType<import("../actions.mjs").mergeOf>} actions.merge
 */
export function kanbanCard({ board, merge, pick, open, move, passOn, tell, refresh, close, asking, exhibits }) {
  const root = create("aside", "", "detail");
  root.tabIndex = -1;
  root.hidden = true;
  /** Was der Nutzer angefangen hat, je Karte: Es ist noch da, wenn er zwischendurch eine andere öffnet. */
  const edits = new Map();
  const remarks = new Map();
  let office = null;
  let number = 0;
  let now = "";
  /** Die ganze Karte vom Server. */
  let card = null;
  let commits = null;
  /** Welche Änderung des Boards sie zuletzt geholt hat; ging es schief, keine: Dann versucht es der nächste Stand wieder. */
  let seen;
  /** Dasselbe für ihre Commits. Ein neuer ändert am Board nichts, nur am Git des Büros. */
  let logSeen;
  let failed = false;
  /** Wohin es geht, sobald die Karte da ist, und was dort gerade hervorgehoben ist. */
  let aim = null;
  let marked = null;
  const key = () => keyOf(office.id, number);
  const isOpen = (id) => office !== null && key() === id;
  /** Das Board nennt nicht, was in den Texten einer Karte steht. Darum liest der Server dafür die Karte. */
  const reread = (place) => board.card(place, number);

  const head = create("div", "", "detail-head");
  const where = create("p", "", "where");
  const shut = say(button("", "shut", close), { title: "kanban.close_card", label: "kanban.close_card" });
  head.append(where, shut);
  const title = create("h3");
  title.id = "kanban-card-title";
  root.setAttribute("aria-labelledby", title.id);
  const people = create("p", "", "people");
  const standing = create("p", "", "standing");
  const heirs = create("div", "", "heirs");
  const stand = create("p", "", "stand");
  const waits = create("p", "", "waits");
  const steps = create("div", "", "steps");
  const priority = create("select");
  const meant = create("select");
  const choices = create("div", "", "fields");
  for (const [label, select] of [["kanban.priority", priority], ["kanban.meant_for", meant]]) {
    const frame = create("label");
    frame.append(say(create("span"), { text: label }), select);
    choices.append(frame);
  }
  const description = create("div", "", "prose");
  const doneWhen = create("div", "", "prose");
  const benefit = create("div", "", "prose");
  const effort = create("p");
  const firstStep = create("div", "", "prose");
  const files = create("ul", "", "file-list");
  const texts = {
    description: section("kanban.field_description", description),
    doneWhen: section("kanban.field_done_when", doneWhen),
    benefit: section("ideas.benefit", benefit),
    effort: section("ideas.effort", effort),
    firstStep: section("ideas.first_step", firstStep),
    files: section("kanban.files", files),
  };
  /** Je Text der Karte die Kacheln darunter, in der Reihenfolge, in der sie dastehen. */
  const shown = Object.entries({ description: "beschreibung", doneWhen: "fertig_wenn", benefit: "nutzen", firstStep: "erster_schritt", files: "dateien" }).map(([name, field]) => {
    const part = exhibits.part(reread);
    texts[name].append(part.root);
    return { field, part };
  });
  const edit = say(button("", "choice", () => {
    if (!card) return;
    if (!edits.has(key())) edits.set(key(), { draft: new Draft(card), clashes: [] });
    drawForm();
    form.querySelector("input").focus();
  }), { text: "kanban.edit" });
  const does = create("div", "", "row");
  const question = anywayQuestion();
  const enlist = say(button("", "choice", () => once(enlist, async () => {
    const [place, nr, mine, role] = [office.id, number, key(), card.fuer.name];
    const done = await question.run(async (anyway) => {
      tell(text("start.starting"));
      const result = await board.enlist(place, nr, anyway);
      tell("");
      return result;
    });
    if (!done) return;
    tell(done.trouble ?? text("kanban.enlisted", { role, number: String(nr) }), done.trouble !== null);
    refresh(place);
    if (!done.trouble && isOpen(mine)) root.focus({ preventScroll: true });
  })), { text: "kanban.enlist", title: "kanban.enlist_hint" });
  does.append(steps, enlist, edit);
  const joined = mergePart(merge, (place) => refresh(place));
  const form = create("form", "", "card-form");
  const inputs = new Map();
  for (const { name, label, rows, most, select } of FIELDS) {
    const frame = create("label");
    const input = create(select ? "select" : rows ? "textarea" : "input");
    if (rows) input.rows = rows;
    if (most) input.maxLength = most;
    input.addEventListener("input", () => {
      edits.get(key()).draft.values[name] = input.value;
    });
    frame.append(say(create("span"), { text: label }), input);
    const clash = create("div", "", "clash");
    clash.append(say(create("p"), { text: "kanban.changed_meanwhile" }), create("pre"));
    inputs.set(name, { input, clash });
    form.append(frame, clash);
  }
  const gates = create("div", "", "gates");
  inputs.get("braucht").input.addEventListener("input", () => drawGates());
  const gatesClash = create("div", "", "clash");
  gatesClash.append(say(create("p"), { text: "kanban.changed_meanwhile" }), create("pre"));
  form.append(gates, gatesClash);
  const save = say(create("button", "", "main-button"), { text: "kanban.save" });
  const drop = say(button("", "quiet-button", () => {
    edits.delete(key());
    drawForm();
    edit.focus();
  }), { text: "kanban.discard" });
  const formSaid = create("p", "", "said");
  formSaid.setAttribute("aria-live", "polite");
  const buttons = create("div", "", "row");
  buttons.append(save, drop);
  form.append(buttons, formSaid);

  const questionList = create("ul", "", "asked");
  const questions = section("kanban.questions", questionList);
  const remarkList = create("ul", "", "remarks");
  const remark = create("textarea");
  Object.assign(remark, { rows: 2, maxLength: 8_000 });
  const send = say(create("button", "", "choice"), { text: "kanban.comment" });
  const remarkForm = create("form", "", "remark");
  remarkForm.append(remark, send);
  const returned = create("p", "", "prose");
  const returnedMedia = exhibits.part(reread);
  const returnedPart = section("kanban.returned", returned, returnedMedia.root);
  returnedPart.classList.add("returned");
  const handover = create("div", "", "prose");
  const handedBy = create("p", "", "by");
  handedBy.append(create("strong"), " ", create("span"));
  const handedMedia = exhibits.part(reread);
  const handoverPart = section("kanban.handover", handedBy, handover, handedMedia.root);
  const arrival = create("div", "", "prose");
  const arrivalBy = create("p", "", "by");
  arrivalBy.append(create("strong"), " ", create("span"));
  const arrivalMedia = exhibits.part(reread);
  const arrivalPart = section(ARRIVED.zum_pruefen, arrivalBy, arrival, arrivalMedia.root);
  const proof = create("div", "", "prose");
  const proofMedia = exhibits.part(reread);
  const without = create("div", "", "without");
  const size = create("p", "", "size");
  const made = create("ul", "", "made");
  const unsure = create("div", "", "unsure");
  const evidencePart = section("evidence.heading", without, proof, proofMedia.root, size, made, unsure);
  evidencePart.classList.add("evidence");
  const comments = section("kanban.comments", remarkList, remarkForm);
  const commitList = create("ul", "", "log");
  const commitPart = section("kanban.commits", commitList);
  const history = create("details", "", "history");
  const historyList = create("ul", "", "log");
  history.append(say(create("summary"), { text: "kanban.history" }), historyList);
  history.addEventListener("toggle", () => card && drawHistory());
  const body = create("div", "", "detail-body");
  body.append(title, people, stand, standing, heirs, waits, does, question.root, joined.root, returnedPart, choices, form, evidencePart, arrivalPart, handoverPart, ...Object.values(texts), questions, comments, commitPart, history);
  root.append(head, body);
  const forms = new WeakMap();
  /** Je Kommentar, beantworteter Frage und Zeile im Verlauf ihre Kacheln. */
  const tiles = new WeakMap();

  /**
   * Führt etwas an einer Karte aus und zeigt danach, wie sie jetzt ist, wenn sie noch offen ist. Bis der Server antwortet, kann der Nutzer eine andere
   * geöffnet haben: Wer es mehrmals versucht, muss Büro und Nummer vorher festhalten.
   * @returns {Promise<{trouble: string | null, answer?: object, current?: object}>}
   */
  async function act(step, place = office.id, nr = number) {
    const result = await step(place, nr);
    if (result.answer && isOpen(keyOf(place, nr))) take(result.answer);
    if (!result.trouble) refresh(place);
    return result;
  }

  /** Eine Auswahlliste mit Fokus fasst `draw` nicht an. Eine Absage muss aber auch dort zu sehen sein: Es gilt, was in der Karte steht. */
  async function choose(select, step) {
    const mine = key();
    const { trouble } = await act(step);
    tell(trouble ?? "", trouble !== null);
    if (!isOpen(mine) || !card) return;
    if (trouble) select.value = select === priority ? card.prioritaet : meantFor(card);
    draw();
  }
  priority.addEventListener("change", () => choose(priority, (place, nr) => board.prioritise(place, nr, priority.value)));
  meant.addEventListener("change", () => {
    const { value, selectedOptions: [chosen] } = meant;
    const wanted = value.startsWith(ROLE) ? { name: value.slice(ROLE.length), person: null } : value ? { name: chosen.textContent, person: value.slice(PERSON.length) } : null;
    return choose(meant, (place, nr) => board.assign(place, nr, wanted));
  });

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const [place, nr, mine] = [office.id, number, key()];
    once(save, async () => {
      const edited = edits.get(mine);
      let trouble = null;
      let more = false;
      // Änderte inzwischen jemand etwas anderes an der Karte, gilt beides: Dann geht es gleich noch einmal.
      for (let tries = 0; tries < 3; tries += 1) {
        const changes = edited.draft.changes();
        const sent = { ...edited.draft.values };
        const result = changes ? await act(() => board.edit(place, nr, changes), place, nr) : { trouble: null };
        // Inzwischen verworfen: Dann geht auch nichts mehr hinaus.
        if (edits.get(mine) !== edited) return;
        trouble = result.trouble;
        if (result.answer) more = edited.draft.saved(result.answer, sent);
        if (!result.current) break;
        edited.clashes = edited.draft.rebase(result.current);
        if (edited.clashes.length) break;
      }
      if (!trouble) edited.clashes = [];
      if (!trouble && !more) edits.delete(mine);
      if (!isOpen(mine)) return;
      drawForm();
      write(formSaid, trouble ? (edited.clashes.length ? text("kanban.clash") : trouble) : "");
      formSaid.classList.toggle("trouble", trouble !== null);
      if (!trouble && !more) edit.focus();
    });
  });

  remark.addEventListener("input", () => {
    if (remark.value) remarks.set(key(), remark.value);
    else remarks.delete(key());
  });
  remark.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || !(event.ctrlKey || event.metaKey)) return;
    event.preventDefault();
    remarkForm.requestSubmit();
  });
  remarkForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const words = remark.value.trim();
    const mine = key();
    if (!words) return;
    once(send, async () => {
      const { trouble } = await act((place, nr) => board.comment(place, nr, words));
      tell(trouble ?? "", trouble !== null);
      // Schreibt der Nutzer schon weiter, bleibt es stehen.
      if (trouble || remarks.get(mine)?.trim() !== words) return;
      remarks.delete(mine);
      if (isOpen(mine)) remark.value = "";
    });
  });

  function take(next) {
    card = next;
    draw();
    goToAim();
  }

  function mark(node) {
    marked?.classList.remove("found-here");
    marked = node;
    marked?.classList.add("found-here");
  }

  /** Bringt die Fundstelle ins Bild. Welcher Absatz es ist, sagt der Ausschnitt, auf den der Nutzer geklickt hat. */
  function goToAim() {
    if (!aim || !card) return;
    const { spot, words } = aim;
    const { feld, kommentar } = spot;
    aim = null;
    const part = { fertig_wenn: texts.doneWhen, beschreibung: texts.description, dateien: texts.files, nutzen: texts.benefit, erster_schritt: texts.firstStep, uebergabe: handoverPart }[feld]
      ?? remarkList.children[kommentar] ?? comments;
    const all = "p:not(.by), li, pre, td, th, h4 ~ div :is(h4, h5, h6)";
    // Ein Punkt einer Liste enthält seinen Absatz: Zählen soll nur der innerste.
    const lines = [...part.querySelectorAll(all)].filter((node) => !node.querySelector(all));
    mark(lines[paragraphOf(lines.map(({ textContent }) => textContent), spot, words)] ?? part);
    marked.scrollIntoView({ block: "center" });
  }

  async function load() {
    const [place, nr, mine, wanted] = [office.id, number, key(), seen];
    const { answer, trouble } = await board.card(place, nr);
    // Ist inzwischen schon etwas Neueres unterwegs, kommt diese Antwort zu spät.
    if (!isOpen(mine) || seen !== wanted) return;
    if (!answer) seen = undefined;
    if (failed || !answer) tell(trouble ?? "", !answer);
    failed = !answer;
    if (answer) take(answer);
  }

  /** Die Commits stehen im Verlauf und dürfen länger brauchen als die Karte. */
  async function loadCommits() {
    const [mine, wanted] = [key(), logSeen];
    const { answer } = await board.commits(office.id, number);
    if (!isOpen(mine) || logSeen !== wanted) return;
    if (!answer) {
      logSeen = undefined;
      return;
    }
    commits = answer.commits.map((each) => ({ ...each, who: answer.namen[each.person] ?? "" }));
    draw();
  }

  function drawForm() {
    const edited = edits.get(key());
    form.hidden = !edited;
    edit.hidden = Boolean(edited) || !card;
    for (const part of Object.values(texts)) part.classList.toggle("editing", Boolean(edited));
    if (!edited) {
      write(formSaid, "");
      return;
    }
    for (const [name, { input, clash }] of inputs) {
      const words = edited.draft.values[name];
      if (input.tagName === "SELECT") refill(input, EFFORT_CHOICES, () => ["", ...EFFORT_CHOICES].map((each) => option(each, effortOf(each))));
      if (input.value !== words) input.value = words;
      const now = edited.clashes.find((each) => each.name === name);
      clash.hidden = !now;
      write(clash.lastChild, readable(name, now?.text) || (now ? text("kanban.now_empty") : ""));
    }
    const now = edited.clashes.find(({ name }) => name === "nur_bei");
    gatesClash.hidden = !now;
    write(gatesClash.lastChild, now ? now.text || text("kanban.now_empty") : "");
    drawGates();
  }

  /** Unter „Braucht“ je Frage, welche Antwort freigibt. Ohne Haken gilt jede. */
  function drawGates() {
    const { draft } = edits.get(key());
    const asked = gateChoices(draft.values, office);
    gates.hidden = !asked.length;
    refill(gates, [key(), asked], () => asked.map(({ nummer, frage, antworten }) => {
      const group = create("fieldset");
      group.append(create("legend", text("kanban.only_for", { number: String(nummer), question: frage })), ...antworten.map((each) => {
        const [label, box] = [create("label"), create("input")];
        Object.assign(box, { type: "checkbox", value: `${nummer}: ${each}` });
        box.addEventListener("change", () => {
          const { values } = edits.get(key()).draft;
          values.nur_bei = gated(values.nur_bei, nummer, each, box.checked);
        });
        label.append(box, create("span", each));
        return label;
      }));
      group.append(say(create("p", "", "quiet"), { text: "kanban.only_hint" }));
      return group;
    }));
    const chosen = draft.values.nur_bei.split("\n");
    for (const box of gates.querySelectorAll("input")) box.checked = chosen.includes(box.value);
  }

  function draw() {
    root.classList.toggle("loading", !card);
    body.hidden = !card;
    if (!card) return;
    const place = text("kanban.card_where", { number: calledOf(card), column: titleOf(card.spalte), office: office.name });
    write(where, card.auftrag ? `${place} · ${text("kanban.from_commission", { number: String(card.auftrag) })}` : place);
    write(title, card.titel);
    drawPeople();
    drawWaits();
    refill(steps, [card.spalte], () => stepsFrom(card.spalte).map((column) => button(text("kanban.move_to", { column: titleOf(column) }), "choice", () => move({ office, card }, column))));
    enlist.hidden = !canEnlist(card, office);
    if (enlist.hidden) question.drop();
    joined.show(card.spalte === "fertig" ? office.id : null, number, [office.kanban?.aenderung, office.git?.aenderung]);
    drawChoices();
    const { medien } = card;
    const prose = (words) => drawn(named(words, medien));
    refill(description, [card.beschreibung, medien], () => prose(card.beschreibung));
    refill(doneWhen, [card.fertig_wenn, medien], () => prose(card.fertig_wenn));
    refill(benefit, [card.nutzen, medien], () => prose(card.nutzen));
    write(effort, effortOf(card.aufwand));
    refill(firstStep, [card.erster_schritt, medien], () => prose(card.erster_schritt));
    keyed(files, card.dateien.map((id) => ({ id })), ({ id }) => create("li", id), (line, { id }) => write(line, named(id, medien)));
    const shares = shareOut(medien, shown.map(({ field }) => [card[field]].flat().join("\n")));
    shown.forEach(({ part }, index) => part.show(office.id, shares[index]));
    texts.description.hidden = !card.beschreibung;
    texts.doneWhen.hidden = !card.fertig_wenn;
    texts.benefit.hidden = !card.nutzen;
    texts.effort.hidden = !card.aufwand;
    texts.firstStep.hidden = !card.erster_schritt;
    texts.files.hidden = !card.dateien.length;
    const back = returnedOf(card);
    returnedPart.hidden = !back;
    write(returned, back ? named(back.text, back.medien) : "");
    returnedMedia.show(office.id, back?.medien);
    // Die neueste gilt, darum steht sie oben und ganz da.
    const handed = handoverOf(card);
    handoverPart.hidden = !handed;
    if (handed) {
      write(handedBy.firstChild, nameOf(handed.wer));
      write(handedBy.lastChild, moment(handed.zeit, now));
      refill(handover, [handed.text, handed.medien], () => drawn(named(handed.text, handed.medien)));
      handedMedia.show(office.id, handed.medien);
    }
    // Was es zu prüfen gibt oder warum sie zurückkam, steht nur da, wenn etwas zu sehen oder zu hören dabei ist. Den Text kennt sonst der Verlauf.
    const came = arrivalOf(card);
    arrivalPart.hidden = !came?.medien.length;
    arrivalMedia.show(office.id, came?.medien);
    if (!arrivalPart.hidden) {
      say(arrivalPart.firstChild, { text: ARRIVED[came.was] });
      write(arrivalBy.firstChild, nameOf(came.wer));
      write(arrivalBy.lastChild, moment(came.zeit, now));
      refill(arrival, [came.text, came.medien], () => drawn(named(came.text, came.medien)));
    }
    drawEvidence(came?.medien);
    drawForm();
    drawQuestions();
    keyed(remarkList, card.kommentare.map((each, index) => ({ ...each, id: String(index) })), makeRemark, (node, { wer, zeit, text: words, medien: media }) => {
      refill(node.children[1], [words, media], () => drawn(named(words, media)));
      tiles.get(node).show(office.id, media);
      write(node.firstChild.firstChild, nameOf(wer));
      write(node.firstChild.lastChild, moment(zeit, now));
    });
    remarkList.hidden = !card.kommentare.length;
    remark.placeholder = text("kanban.comment_hint");
    remark.ariaLabel = text("kanban.comment_label", { number: String(number) });
    refill(commitList, [commits, now.slice(0, 10)], () => (commits ?? []).map(({ zeit, who, text: words }) => {
      const row = create("li");
      row.append(create("div", "", "deed"));
      row.firstChild.append(...logged(moment(zeit, now), [who, words].filter(Boolean).join(": ")));
      return row;
    }));
    commitPart.hidden = !commits?.length;
    drawHistory();
  }

  /** Was fehlte und warum, steht vorn: Danach fragt zuerst, wer prüft. */
  function drawEvidence(arrived) {
    const found = evidenceOf(card, arrived);
    evidencePart.hidden = !found;
    proofMedia.show(office.id, found?.media);
    if (!found) return;
    const lines = (words) => words.map((each) => create("p", each));
    refill(without, [found.without, found.reason], () => lines([...found.without, found.reason].filter(Boolean)));
    without.hidden = !found.without.length;
    refill(proof, [found.proof, found.media], () => drawn(named(found.proof, found.media)));
    write(size, found.size);
    size.hidden = !found.size;
    refill(made, [found.commits, found.more], () => [
      ...found.commits.map(({ id, title: words }) => {
        const row = create("li");
        row.append(create("code", id), " ", create("span", words));
        return row;
      }),
      ...(found.more ? [create("li", found.more)] : []),
    ]);
    made.hidden = !found.commits.length;
    refill(unsure, found.unsure, () => lines(found.unsure));
    unsure.hidden = !found.unsure.length;
  }

  /** Das Neueste zuerst: Wer nachsieht, will wissen, was zuletzt geschah. Was schon oben in der Karte steht, steht hier ohne seinen Text. */
  function drawHistory() {
    const above = [handoverOf(card), returnedOf(card), arrivalPart.hidden ? null : arrivalOf(card)];
    keyed(historyList, card.verlauf.map((entry, index) => ({ entry, id: String(index) })).toReversed(), () => {
      const [row, media] = [create("li"), exhibits.part(reread)];
      tiles.set(row, media);
      row.append(create("div", "", "deed"), media.root);
      return row;
    }, (row, { entry }) => {
      const told = above.includes(entry);
      refill(row.firstChild, [entry, told, now.slice(0, 10)], () => logged(moment(entry.zeit, now), deed({ ...entry, text: told ? "" : named(entry.text, entry.medien) }), Object.entries(entry.vorher)));
      // Zugeklappt fragt niemand nach den Dateien.
      tiles.get(row).show(office.id, told || !history.open ? [] : entry.medien);
    });
  }

  function drawPeople() {
    const owner = ownerOf(card);
    const here = owner?.id && office.personen.some(({ id }) => id === owner.id);
    refill(people, [owner, card.hat !== null, here], () => {
      if (!owner) return [text("kanban.for_nobody")];
      const [before, after = ""] = text(card.hat ? "kanban.held_by" : card.gebaut_von.length && ["pruefen", "fertig"].includes(card.spalte) ? "kanban.built_by" : "kanban.is_for", { who: "\n" }).split("\n");
      return [before, here ? button(owner.name, "link", () => pick(owner.id)) : create("strong", owner.name), after];
    });
  }

  function drawWaits() {
    const orphan = orphanOf(card, office);
    const words = shelvedLine(card) || orphan?.line || checkLine(card, office);
    const [place, mine] = [office, card];
    heirButtons(heirs, orphan?.heirs ?? [], [key()], (heir) => passOn(place, mine, heir));
    standing.hidden = !words;
    write(standing, words);
    const handed = standLine(card);
    stand.hidden = !handed;
    write(stand, handed);
    const unsure = ["ideen", "als_naechstes"].includes(card.spalte) ? unsureLine(card.braucht, office, card.nur_bei) : "";
    const pending = card.wartet_auf.map((each) => [each, needLine(each, office, card.nur_bei)]);
    waits.hidden = !pending.length && !unsure;
    refill(waits, [pending, unsure], () => {
      if (!pending.length) return [unsure];
      return [text("kanban.waits_for"), " ", ...pending.flatMap(([each, words]) => {
        const cards = office.kanban?.karten ?? [];
        const known = cards.some(({ nummer }) => nummer === each);
        // Der Grund beginnt mit der Nummer, und die ist der Weg zu ihr.
        const reason = words.slice(String(each).length);
        return [known ? button(String(each), "link", () => open(office.id, each)) : create("strong", text("kanban.question_number", { number: String(each) })), ...(reason ? [reason] : [])];
      })];
    });
  }

  function drawChoices() {
    const { roles: all, people: others } = receiversOf(office, card);
    refill(priority, PRIORITIES, () => PRIORITIES.map((each) => option(each, urgencyOf(each))));
    if (document.activeElement !== priority) priority.value = card.prioritaet;
    const current = meantFor(card);
    refill(meant, [all, others, current], () => {
      const [first, second] = [create("optgroup"), create("optgroup")];
      [first.label, second.label] = [text("kanban.roles"), text("kanban.people")];
      const named = all.map((name) => option(ROLE + name, name));
      if (current.startsWith(ROLE) && !all.includes(card.fuer.name)) named.push(option(current, card.fuer.name));
      first.append(...named);
      second.append(...others.map(({ id, name }) => option(PERSON + id, name)));
      return [option("", text("kanban.lead_decides")), first, ...(others.length ? [second] : [])];
    });
    if (document.activeElement !== meant || meant.value === "") meant.value = current;
    // Solange sie jemand hat, ist sie vergeben.
    meant.disabled = card.hat !== null;
    meant.title = card.hat ? text("kanban.held_already", { who: nameOf(card.hat) }) : "";
  }

  function drawQuestions() {
    questions.hidden = !card.fragen.length;
    keyed(questionList, card.fragen.map((each) => ({ ...each, id: String(each.nummer) })), () => {
      const row = create("li");
      const part = boardQuestion(asking);
      const answered = exhibits.part(reread);
      tiles.set(row, answered);
      row.append(create("p", "", "text"), create("p", "", "quiet"), part.root, answered.root, create("p", "", "way"));
      forms.set(row, part);
      return row;
    }, (row, question) => {
      const part = forms.get(row);
      write(row.children[0], named(question.frage, question.medien));
      write(row.children[1], question.antwort === null ? named(question.hintergrund, question.medien) : text("kanban.answered_with", { answer: question.antwort }));
      row.children[1].hidden = !row.children[1].textContent;
      part.root.hidden = question.antwort !== null;
      if (question.antwort === null) part.show(office.id, question);
      tiles.get(row).show(office.id, question.antwort === null ? [] : question.medien);
      // Solange sie offen ist, steht es schon bei den Antworten.
      const way = row.lastChild;
      write(way, question.antwort === null ? "" : wayOf(question, now));
      way.classList.toggle("trouble", question.zustellung?.stand === "nicht_zustellbar");
    });
  }

  /** Was in einer Zeile des Verlaufs steht. */
  const logged = (at, words, before = []) => [
    create("time", at),
    create("span", words),
    ...before.map(([name, was]) => create("p", text("kanban.was_before", { field: labelOf(name), text: readable(name, was) || text("kanban.now_empty") }), "before")),
  ];

  function makeRemark() {
    const row = create("li");
    const by = create("p", "", "by");
    by.append(create("strong"), " ", create("span"));
    const media = exhibits.part(reread);
    tiles.set(row, media);
    row.append(by, create("div", "", "prose"), media.root);
    return row;
  }

  return {
    root,
    /**
     * @param {object | null} place Büro aus dem Stand, `null` schließt sie
     * @param {number} nr
     * @param {string} time Zeit des Stands
     */
    show(place, nr, time) {
      const before = office && key();
      [office, number, now] = [place, nr, time];
      root.hidden = !office;
      if (!office) {
        card = null;
        return;
      }
      if (before !== key()) {
        [card, commits, seen, logSeen, failed, aim] = [null, null, undefined, undefined, false, null];
        mark(null);
        question.drop();
        remark.value = remarks.get(key()) ?? "";
        body.scrollTop = 0;
        write(formSaid, "");
        write(where, text("kanban.card_number", { number: String(number) }));
      }
      const change = office.kanban?.aenderung ?? null;
      if (seen !== change) {
        seen = change;
        load();
      }
      const log = JSON.stringify([change, office.git?.aenderung]);
      if (logSeen !== log) {
        logSeen = log;
        loadCommits();
      }
      draw();
    },
    focus: () => root.focus({ preventScroll: true }),
    /** Geht in der offenen Karte zu einer Fundstelle, auch wenn sie noch lädt. @param {import("../searching.mjs").Place} spot @param {string} words was der Nutzer sucht */
    reveal(spot, words) {
      aim = { spot, words };
      goToAim();
    },
  };
}
