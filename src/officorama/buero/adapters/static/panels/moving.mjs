// „Aufs Board holen“ groß über dem Raum (Spec 3.13). Vorher: links, was aus den Dateien am Board wird, rechts, was in der Datei bleibt.
// Danach: links die Nachricht an die Leitung, rechts ihr Anhang.

import { moveIn, moveLetter, previewMove } from "../actions.mjs";
import { button, create, keyed, once, say, write } from "../dom.mjs";
import { STAGES, titleOf } from "../kanban.mjs";
import * as moving from "../moving.mjs";
import { isExaminer } from "../roles.mjs";
import { language, text } from "../texts.mjs";
import { frame } from "./boards.mjs";

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {object} actions
 * @param {{fetch: typeof fetch, token: string}} actions.server
 * @param {() => void} actions.close
 * @param {(words: string) => Promise<void>} actions.copy
 * @param {(office: string, words: string, files: File[]) => void} actions.ask legt der Leitung die Nachricht ins Feld
 */
export function movingView(panel, { server, close, copy, ask }) {
  const { body, show } = frame(panel, () => text("moving.title"), close);
  /** Das Büro, für das alles hier gilt. */
  let office = null;
  let stage = "none";
  /** Was der Server zuletzt vorschlug, und was der Nutzer daran ändern will. */
  let [preview, wishes] = [null, moving.NO_WISHES];
  /** Die Nachricht nach dem Übernehmen; `null`, bis sie da ist. */
  let letter = null;
  /** Was beim Übernehmen nicht mitkam. Es bleibt stehen, bis der Nutzer die Ansicht schließt, auch wenn sie danach noch etwas anbietet. */
  let missing = "";
  let [onlyUnclear, opened] = [false, null];
  /** Wofür das alles gelesen wurde. */
  let read = null;
  let turn = 0;
  /** Die Aufgaben sind unterwegs oder schon am Board, und der Stand weiß es noch nicht. Eine Vorschau davon gibt es nicht mehr. */
  let taken = false;
  /** Warum die Vorschau nicht dasteht, solange es noch keine gibt. */
  let unread = "";
  let state = null;

  // --- Vorher ---------------------------------------------------------------------------------------------------------------

  const total = create("p", "", "total");
  const unclear = button("", "quiet-button", () => {
    onlyUnclear = !onlyUnclear;
    render();
  });
  const line = create("div", "", "summary");
  line.append(total, unclear);
  const items = create("div", "", "items");
  items.tabIndex = -1;
  const groups = create("div", "", "groups");
  const insights = create("section", "", "group insights");
  const insightsHead = create("h3");
  insightsHead.append(say(create("span"), { text: "moving.to_knowledge" }), create("span", "", "how-many"));
  const insightList = say(create("ul"), { label: "moving.to_knowledge" });
  insights.append(insightsHead, insightList);
  items.append(groups, insights);
  const there = create("section", "", "sheet-side");
  there.append(line, items);

  const quiet = create("p", "", "unrest");
  const rest = create("ul", "", "passages");
  const restEmpty = say(create("p", "", "hint"), { text: "moving.nothing_stays" });
  const leaves = create("ul", "", "leaves");
  const leavesHead = say(create("h3"), { text: "moving.leaves" });
  const staying = create("div", "", "staying");
  staying.tabIndex = 0;
  staying.append(say(create("h3"), { text: "moving.stays" }), say(create("p", "", "hint"), { text: "moving.stays_hint" }), rest, restEmpty, leavesHead, leaves);
  const [said, left] = [status(), status()];
  const go = say(button("", "main-button", () => once(go, accept)), { text: "moving.go" });
  const decide = create("div", "", "decide");
  decide.append(quiet, said, left, go, say(create("p", "", "hint"), { text: "moving.promise" }));
  const side = create("section", "", "aside");
  side.append(staying, decide);

  // --- Danach ------------------------------------------------------------------------------------------------------------

  const words = say(create("pre", "", "sheet"), { label: "moving.letter" });
  const file = say(create("pre", "", "sheet file"), { label: "moving.enclosed" });
  words.tabIndex = file.tabIndex = 0;
  const told = status();
  const press = button("", "main-button", () => {
    if (moving.pressOf(office) === "lead") return ask(office.id, letter.nachricht, [moving.enclosed(letter)]);
    return once(press, async () => {
      try {
        await copy(moving.whole(letter));
        tell(told, text("moving.copied"));
      } catch {
        tell(told, text("crew.copy_failed"), true);
      }
    });
  });
  const written = create("div", "", "letter");
  written.append(say(create("h3"), { text: "moving.letter" }), say(create("p", "", "hint"), { text: "moving.letter_hint" }), words, press);
  const short = status();
  const settled = say(create("p", "", "hint"), { text: "moving.settled" });
  const done = create("section", "", "sheet-side");
  done.append(short, written, told, settled);
  const enclosed = create("section", "", "aside");
  const attached = create("div", "", "letter");
  attached.append(say(create("h3"), { text: "moving.enclosed" }), say(create("p", "", "hint"), { text: "moving.enclosed_hint" }), file);
  enclosed.append(attached);
  body.append(there, side, done, enclosed);

  // --- Zeichnen ---------------------------------------------------------------------------------------------------------------

  function group({ id }) {
    const section = create("section", "", `group ${id}`);
    const head = create("h3");
    head.append(create("span"), create("span", "", "how-many"));
    section.append(head, create("ul"));
    return section;
  }

  function item({ id, card }) {
    const root = create("li");
    const head = button("", "item", () => {
      opened = opened === id ? null : id;
      render();
    });
    head.append(create("span", "", "number"), create("strong"), create("span", "", "gist"));
    const more = create("div", "", "more");
    if (card) more.append(cardForm(id));
    more.append(create("p", "", "done-when"), create("p", "", "about"), create("ul", "", "passages"));
    root.append(head, create("ul", "", "doubts"), more);
    return root;
  }

  function cardForm(id) {
    const form = create("form", "", "own");
    const column = create("select");
    column.addEventListener("change", () => look(moving.withCard(wishes, id, { spalte: column.value })));
    const role = Object.assign(create("input"), { type: "text", maxLength: 80, autocomplete: "off", spellcheck: false });
    const needs = Object.assign(create("input"), { type: "text", maxLength: 200, autocomplete: "off", spellcheck: false });
    role.setAttribute("list", "moving-roles");
    role.addEventListener("change", () => look(moving.withCard(wishes, id, { fuer: role.value.trim() })));
    needs.addEventListener("change", () => look(moving.withCard(wishes, id, { braucht: needs.value.trim() })));
    for (const [key, field] of [["moving.column", column], ["moving.role", role], ["moving.waits_for", needs]]) {
      const label = create("label");
      label.append(say(create("span"), { text: key }), field);
      form.append(label);
    }
    form.addEventListener("submit", (event) => event.preventDefault());
    return form;
  }

  function fill(node, row) {
    const [head, doubts, more] = node.children;
    const open = opened === row.id;
    write(head.children[0], row.number);
    write(head.children[1], row.title);
    write(head.children[2], row.facts);
    head.setAttribute("aria-expanded", String(open));
    keyed(doubts, row.doubts.map((words, at) => ({ id: `${at}`, words })), () => create("li"), (each, { words }) => write(each, words));
    more.hidden = !open;
    if (!open) return;
    const [passages, about, doneWhen] = [...more.children].reverse();
    if (row.card) fillForm(more.firstChild, row.card);
    write(doneWhen, row.card?.doneWhen ? text("moving.done_when", { words: row.card.doneWhen }) : "");
    // Was aus Absätzen kommt, steht bei ihnen. Der Rest ist, was in keiner Spalte Platz hatte.
    write(about, row.passages.length ? "" : row.about);
    fillPassages(passages, row.passages, row.id);
  }

  function fillForm(form, { column, role, needs }) {
    const [columns, who, waits] = form.querySelectorAll("select, input");
    keyed(columns, STAGES.map((id) => ({ id })), ({ id }) => Object.assign(create("option"), { value: id }), (node, { id }) => write(node, titleOf(id)));
    if (document.activeElement !== columns) columns.value = column;
    // Solange der Nutzer schreibt, gehört ihm das Feld.
    if (document.activeElement !== who) who.value = role;
    if (document.activeElement !== waits) waits.value = needs;
  }

  function fillPassages(node, passages, place) {
    const goals = moving.targets(preview);
    keyed(node, passages, ({ id }) => {
      const root = create("li");
      const goal = create("select");
      goal.addEventListener("change", () => look(moving.withPassage(wishes, id, goal.value)));
      root.append(create("p", "", "hint"), create("p", "", "wording"), goal);
      return root;
    }, (root, passage) => {
      const [where, words, goal] = root.children;
      write(where, moving.under(passage));
      write(words, passage.text);
      root.classList.toggle("unsure", !passage.sicher);
      goal.setAttribute("aria-label", text("moving.where_to"));
      keyed(goal, goals, ({ id }) => Object.assign(create("option"), { value: id }), (option, { words: said }) => write(option, said));
      goal.value = place;
    });
  }

  function render() {
    there.hidden = side.hidden = stage !== "there" || !preview;
    done.hidden = stage !== "after";
    enclosed.hidden = done.hidden || !office.board.datei_noch_alt;
    tell(left, stage === "there" ? missing : "", true);
    tell(short, stage === "after" ? missing : "", true);
    if (stage === "there" && preview) renderPreview();
    if (stage === "after") renderAfter();
  }

  function renderPreview() {
    write(total, moving.counted(preview));
    const many = moving.doubtful(preview);
    if (!many) onlyUnclear = false;
    unclear.hidden = !many;
    write(unclear, onlyUnclear ? text("moving.show_all") : text("moving.show_unclear", { count: many }));
    keyed(groups, moving.groups(preview, onlyUnclear), group, (section, { title, rows }) => {
      const [head, rowsList] = section.children;
      write(head.firstChild, title);
      write(head.lastChild, String(rows.length));
      rowsList.setAttribute("aria-label", title);
      keyed(rowsList, rows, item, fill);
    });
    const learned = moving.learned(preview);
    insights.hidden = onlyUnclear || !learned.length;
    write(insightsHead.lastChild, String(learned.length));
    keyed(insightList, learned, () => {
      const row = create("li");
      row.append(create("strong"), create("span", "", "gist"));
      return row;
    }, ({ children: [title, kind] }, facts) => {
      write(kind, facts.kind);
      write(title, facts.title);
    });
    fillPassages(rest, preview.bleibt, moving.STAYS);
    restEmpty.hidden = preview.bleibt.length > 0;
    leavesHead.hidden = leaves.hidden = !preview.faellt_weg.length;
    keyed(leaves, preview.faellt_weg.map((each) => ({ ...each, id: `${each.nummer}` })), () => create("li"), (node, each) => write(node, `${each.nummer} · ${each.titel}`));
    const working = moving.busy(office);
    write(quiet, working);
    quiet.hidden = !working;
  }

  function renderAfter() {
    const { datei_noch_alt: pending } = office.board;
    written.hidden = !pending;
    settled.hidden = pending;
    // Bis die Antwort da ist, bleibt der Platz frei.
    for (const part of [written, attached]) part.classList.toggle("vague", !letter);
    if (!letter) return;
    write(words, letter.nachricht);
    write(file, letter.datei);
    write(press, text(moving.pressOf(office) === "lead" ? "crew.to_lead" : "crew.copy"));
  }

  // --- Fragen an den Server ------------------------------------------------------------------------------------------------

  /** Rechnet neu, was mit diesen Wünschen geschähe. Nur die letzte Antwort zählt. */
  async function look(next = wishes) {
    const mine = ++turn;
    wishes = next;
    const { answer, trouble } = await previewMove(server, office.id, wishes);
    if (mine !== turn) return;
    // Gehört ein Wunsch zu nichts mehr, rechnet der Server noch einmal ohne ihn: Übernommen wird nur, was hier steht.
    const kept = answer ? moving.known(wishes, answer) : wishes;
    if (!moving.isSame(kept, wishes)) return look(kept);
    const changed = answer && preview && answer.pruefsumme !== preview.pruefsumme;
    tell(said, trouble ?? (changed ? text("moving.sheet_changed") : ""), true);
    unread = answer || preview ? "" : trouble;
    preview = answer ?? preview;
    show(state, office, unread);
    render();
  }

  async function accept() {
    const [where, seen] = [office.id, preview];
    taken = Boolean(seen.pruefsumme);
    const { answer, trouble } = await moveIn(server, where, { ...wishes, pruefsumme: seen.pruefsumme, aenderung: seen.aenderung });
    if (where !== office?.id) return;
    if (!trouble) {
      // Mit dem nächsten Stand steht hier, was noch zu tun ist. Er kann schon da sein.
      missing = answer.hinweis ?? "";
      return render();
    }
    taken = false;
    await look();
    tell(said, trouble, true);
  }

  async function fetchLetter() {
    const mine = ++turn;
    const { answer, trouble } = await moveLetter(server, office.id);
    if (mine !== turn) return;
    letter = answer;
    tell(told, trouble ?? "", true);
    render();
  }

  const roles = Object.assign(create("datalist"), { id: "moving-roles" });
  body.append(roles);

  return {
    /** Beim Öffnen: Inzwischen kann in der Datei etwas anderes stehen. */
    open() {
      [read, missing] = [null, ""];
      tell(told, "");
    },
    show(now, { office: next }) {
      state = now;
      const another = next?.id !== office?.id;
      if (another) missing = "";
      const { stage: reached, why } = moving.stageOf(next);
      if (another || reached !== stage) {
        turn += 1;
        [unread, taken] = ["", false];
        [preview, wishes, letter, opened, onlyUnclear, read] = [null, moving.NO_WISHES, null, null, false, null];
        for (const each of [said, told]) tell(each, "");
      }
      [office, stage] = [next, reached];
      show(state, office, why || unread);
      const facet = JSON.stringify([office?.id, stage, language(), office?.board?.aenderung, office?.board?.datei_noch_alt]);
      if (stage !== "none") {
        keyed(roles, office.rollen.filter(({ name }) => !isExaminer(name)).map(({ name }) => ({ id: name })), ({ id }) => Object.assign(create("option"), { value: id }), () => {});
        if (facet !== read && !taken) {
          read = facet;
          if (stage === "there") look();
          else if (office.board.datei_noch_alt) fetchLetter();
        }
      }
      render();
    },
    focus: () => panel.focus({ preventScroll: true }),
  };
}

function status() {
  const line = create("p", "", "said");
  line.setAttribute("role", "status");
  return line;
}

function tell(line, words, trouble = false) {
  write(line, words);
  line.classList.toggle("trouble", trouble && Boolean(words));
}
