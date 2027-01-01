// Die Ansicht „Team“ groß über dem Raum: links die Rollen, rechts, wo sie stehen und was mit einer Tabelle in `ABLAUF.md`
// zu tun ist. Unter den Rollen die Arbeitsregeln. Worte und Regeln kommen aus `casting.mjs`.

import { changeRole, chooseChecking, chooseOutfit, hideRole, showRole, takeTable } from "../actions.mjs";
import { errand, hiddenRows, rewritten, rows } from "../casting.mjs";
import { button, create, keyed, once, say, sayingButton, write } from "../dom.mjs";
import { LONGEST_ROLE, LONGEST_TASK } from "../founding.mjs";
import { versions } from "../models.mjs";
import { roleColour } from "../room/colours.mjs";
import { text } from "../texts.mjs";
import { frame } from "./boards.mjs";
import { guidelinesPart } from "./guidelines.mjs";
import { modelFields } from "./model.mjs";
import { field, newRoleForm, offerOutfits } from "./new-role.mjs";

const PRESS = { lead: "crew.to_lead", copy: "crew.copy", take: "crew.table_take" };

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {object} actions
 * @param {{fetch: typeof fetch, token: string}} actions.server
 * @param {() => void} actions.bringRules öffnet, was in den Dateien des Teams als Arbeitsregel steht
 * @param {(office: string, role: string, choice: object) => Promise<{trouble: string | null}>} actions.chooseModel gilt sofort auch im Stand, den `show` bekommt
 * @param {() => void} actions.close
 * @param {(words: string) => Promise<void>} actions.copy
 * @param {(office: string) => void} actions.ask legt der Leitung die Nachricht ins Feld
 * @param {(role: string) => void} actions.start öffnet das Fenster zum Starten mit dieser Rolle
 */
export function castingView(panel, { server, bringRules, chooseModel, close, copy, ask, start }) {
  const { head, body, show } = frame(panel, () => text("crew.title"), close);
  /** Das Büro, für das alles hier gilt. */
  let office = null;
  let now = "";
  /** Alle Büros aus dem Stand. */
  let offices = [];
  /** Wer eben dazukam und jetzt starten kann. */
  let fresh = null;
  /** Welche Rolle gerade ihre Felder zeigt. */
  let editing = null;
  /** Wie die eben geänderte Rolle heißt, bis ihre Zeile dasteht. Dort geht es mit der Tastatur weiter. */
  let landing = null;
  /** Je Rolle, was der Nutzer eben für ihren Tisch gewählt hat, bis der Stand es auch sagt. */
  let furnishing = new Map();
  /** Je Zeile die Felder für Modell und Aufwand und was zuletzt von selbst darin stand. */
  const models = new WeakMap();
  /** Je Rolle, ob sie mitprüfen soll, bis der Stand es auch sagt. */
  let checking = new Map();

  const list = say(create("ul", "", "team-roles"), { label: "crew.roles" });
  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const hidden = say(create("ul", "", "team-roles"), { label: "crew.hidden" });
  const aside = create("section", "", "hidden-roles");
  aside.append(say(create("h3"), { text: "crew.hidden" }), say(create("p", "", "hint"), { text: "crew.hidden_hint" }), hidden);
  const joining = newRoleForm({ server, tell, added: joined, cancelled: () => open.focus() });
  const open = say(button("", "choice new", join), { text: "crew.new_role" });
  open.setAttribute("aria-expanded", "false");
  const down = sayingButton("rulebook.title", "quiet-button", () => guidelines.reach());
  head.append(open, down);
  const begin = say(button("", "main-button", () => start(fresh)), { text: "crew.start_now" });
  const news = create("div", "", "news");
  news.append(said, begin);
  const roles = create("div", "", "choosing");
  roles.tabIndex = -1;
  const guidelines = guidelinesPart(server, bringRules);
  roles.append(list, aside, guidelines.root);
  const left = create("div", "", "left");
  left.append(joining.root, news, roles);

  const words = create("pre", "", "sheet");
  words.tabIndex = 0;
  words.setAttribute("aria-labelledby", "crew-letter");
  const heading = create("h3");
  heading.id = "crew-letter";
  const notes = create("div", "", "notes");
  const send = button("", "main-button", () => {
    const { press } = errand(office, now);
    if (press === "lead") ask(office.id);
    else once(send, press === "take" ? taken : copied);
  });
  const right = create("div", "", "right");
  right.append(heading, notes, words, send);
  body.append(left, right);

  function tell(words, good = false) {
    fresh = null;
    begin.hidden = true;
    write(said, words);
    said.classList.toggle("trouble", Boolean(words) && !good);
  }

  /** Öffnet das Formular für eine neue Rolle. Was schon darin steht, bleibt. */
  function join() {
    if (!joining.root.hidden) return joining.root.querySelector("input").focus();
    tell("");
    joining.start(office, offices);
    open.setAttribute("aria-expanded", "true");
  }

  function joined(role) {
    tell(text("crew.added", { name: role }), true);
    fresh = role;
    render();
    begin.focus({ preventScroll: true });
    [...list.children].find(({ dataset }) => dataset.key === role)?.scrollIntoView({ block: "nearest" });
  }

  /** Alles wieder wie beim Öffnen. */
  function clear() {
    editing = landing = null;
    furnishing = new Map();
    checking = new Map();
    joining.stop();
    tell("");
  }

  async function copied() {
    try {
      await copy(errand(office, now).words);
      tell(text("crew.copied"), true);
    } catch {
      tell(text("crew.copy_failed"));
    }
  }

  const taken = () => submit((where) => takeTable(server, where), text("crew.table_taken"));

  /** Schickt etwas ab. Was der Server ablehnt, sagt er in einem ganzen Satz. @returns ob es gilt */
  async function submit(request, done = "") {
    const where = office.id;
    const { trouble } = await request(where);
    if (where !== office?.id) return false;
    // Klappt es ohne ein Wort dazu, bleibt stehen, was gut war, etwa „Jetzt starten“.
    if (trouble || done || said.classList.contains("trouble")) tell(trouble ?? done, !trouble);
    return !trouble;
  }

  /**
   * Gilt sofort. Wählt der Nutzer weiter, bevor die Antwort da ist, geht danach nur das Letzte hinaus.
   * @param {Map<string, {value: any, busy: boolean}>} chosen je Rolle
   * @param {(office: string, value: any) => Promise<object>} send
   */
  async function choose(chosen, role, value, send) {
    const running = chosen.get(role)?.busy;
    chosen.set(role, { value, busy: true });
    if (running) return;
    for (;;) {
      const sent = chosen.get(role).value;
      const good = await submit((where) => send(where, sent));
      if (!good) chosen.delete(role);
      else if (chosen.get(role).value !== sent) continue;
      else chosen.set(role, { value: sent, busy: false });
      break;
    }
    if (office) render();
  }

  const furnish = (role, outfit) => choose(furnishing, role, outfit, (where, value) => chooseOutfit(server, where, role, value || null));
  /** @param {object | null} choice `null`: wie für alle */
  const equip = (role, choice) => submit((where) => chooseModel(where, role, choice ?? office.modelle.alle));

  /** Gilt sofort. Solange die Antwort aussteht, lässt sich das Häkchen nicht noch einmal setzen. */
  async function along(role, box) {
    const [mine, wanted] = [checking, box.checked];
    mine.set(role, { wanted, busy: true });
    render();
    if (await submit((where) => chooseChecking(server, where, role, wanted))) mine.set(role, { wanted, busy: false });
    else mine.delete(role);
    if (mine === checking) render();
  }

  function edit(role) {
    editing = role;
    render();
    const row = [...list.children].find(({ dataset }) => dataset.key === (role ?? ""));
    row?.querySelector(role ? "input:not([readonly]), textarea" : "button")?.focus({ preventScroll: true });
    row?.scrollIntoView({ block: "nearest" });
  }

  function finish(role) {
    editing = null;
    landing = role;
    render();
  }

  function land() {
    const row = [...list.children].find(({ dataset }) => dataset.key === landing);
    if (!row) return;
    landing = null;
    // Ist der Nutzer inzwischen woanders, bleibt er dort.
    if (panel.contains(document.activeElement) && document.activeElement !== panel && document.activeElement.checkVisibility()) return;
    row.querySelector(".handles button").focus({ preventScroll: true });
  }

  function roleRow(role) {
    const row = create("li");
    const whose = create("div", "", "whose");
    whose.append(create("strong"), create("p", "", "held"));
    const duty = create("div", "", "duty");
    const outfit = create("select", "", "outfit");
    outfit.addEventListener("change", () => furnish(role.id, outfit.value));
    const checks = create("label", "", "checks");
    const box = create("input");
    box.type = "checkbox";
    box.addEventListener("change", () => along(role.id, box));
    checks.append(box, say(create("span"), { text: "crew.checks_along" }));
    const model = modelFields(() => {}, { inherits: true, brief: true });
    model.root.addEventListener("change", () => {
      const choice = model.value();
      // Bei „Genaue Kennung …“ fehlt sie zuerst noch.
      if (choice?.modell === "") return;
      models.get(row).shown = null;
      equip(role.id, choice);
    });
    model.root.addEventListener("focusout", ({ relatedTarget }) => {
      if (model.root.contains(relatedTarget) || model.value()?.modell !== "") return;
      // Ohne Kennung ist nichts gewählt: Dann steht wieder da, was gilt.
      models.get(row).shown = null;
      render();
    });
    const equipment = create("div", "", "equipment");
    equipment.append(model.root, outfit, say(create("span", "", "hint"), { text: "crew.model_next" }));
    duty.append(create("p"), equipment, checks);
    const handles = create("div", "", "handles");
    handles.append(
      say(button("", "quiet-button", () => edit(role.id)), { text: "crew.change" }),
      say(button("", "quiet-button", (event) => {
        if (event.currentTarget.ariaDisabled !== "true") hide(role.id, event.currentTarget);
      }), { text: "crew.hide" }),
    );
    row.append(whose, duty, handles, form(role));
    models.set(row, { fields: model, shown: null });
    return row;
  }

  async function hide(role, press) {
    press.disabled = true;
    const good = await submit((where) => hideRole(server, where, role));
    press.disabled = false;
    if (good) roles.focus({ preventScroll: true }); // Die Zeile verschwindet mit ihrem Knopf.
  }

  async function bring(role) {
    if (await submit((where) => showRole(server, where, role))) roles.focus({ preventScroll: true });
  }

  function form(role) {
    const form = create("form", "", "own");
    const called = field("input", "crew.name", LONGEST_ROLE);
    const does = field("textarea", "crew.task", LONGEST_TASK);
    called.input.required = true;
    does.input.rows = 2;
    does.input.addEventListener("keydown", (event) => {
      if (event.key !== "Enter") return;
      event.preventDefault(); // Es bleibt eine Zeile in der Tabelle.
      form.requestSubmit();
    });
    const press = create("div", "", "press");
    press.append(say(create("button", "", "choice"), { text: "crew.save" }), say(button("", "quiet-button", () => finish(role.id)), { text: "crew.cancel" }));
    form.append(called.label, does.label, press);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const changed = rewritten(office, role.id, called.input.value, does.input.value);
      const good = await submit((where) => changeRole(server, where, role.id, changed), text("crew.changed", { name: called.input.value.trim() }));
      if (good) finish(called.input.value.trim().replace(/\s+/g, " "));
    });
    return form;
  }

  function fill(node, row) {
    const [whose, duty, handles, form] = node.children;
    const [title, held] = whose.children;
    const [does, equipment, checks] = duty.children;
    const [, outfit, next] = equipment.children;
    const open = editing === row.id;
    // Nur beim Aufgehen: Danach gehört der Inhalt der Felder dem Nutzer.
    if (open && form.hidden) {
      const [called, task] = form.querySelectorAll("input, textarea");
      called.value = row.draft.name;
      task.value = row.draft.task;
      called.readOnly = row.lead;
      called.title = row.lead ? text("crew.lead_name") : "";
    }
    form.hidden = !open;
    duty.hidden = handles.hidden = open;
    write(title, row.name);
    write(does, row.does);
    write(held, row.held);
    fillModel(models.get(node), row);
    next.hidden = !row.taken;
    fillOutfit(outfit, row);
    fillChecks(checks, row);
    node.style.setProperty("--role", roleColour(row.name, office));
    const [change, away] = handles.children;
    change.ariaLabel = text("crew.change_role", { role: row.name });
    away.hidden = row.hidden;
    away.ariaLabel = text("crew.hide_role", { role: row.name });
    away.ariaDisabled = row.taken ? "true" : null;
    away.title = text(row.taken ? "crew.hide_taken" : "crew.hide_hint");
  }

  function fillModel(model, row) {
    const choice = row.model;
    model.fields.name(versions(offices, office.id), office.modelle.alle);
    model.fields.belong(row.name);
    // Nur, was sich geändert hat: Der Nutzer schreibt vielleicht gerade eine genaue Kennung hinein.
    const facts = JSON.stringify([choice?.modell, choice?.aufwand]);
    if (model.shown === facts) return;
    model.shown = facts;
    model.fields.set(choice, office.modelle.alle.aufwand);
  }

  function fillOutfit(outfit, row) {
    outfit.hidden = row.outfit === null;
    if (outfit.hidden) return;
    const chosen = furnishing.get(row.id);
    if (chosen && !chosen.busy && chosen.value === row.outfit) furnishing.delete(row.id);
    outfit.ariaLabel = text("outfit.of", { role: row.name });
    offerOutfits(outfit);
    outfit.value = chosen?.value ?? row.outfit;
  }

  function fillChecks(label, row) {
    label.hidden = row.checks === null;
    if (label.hidden) return;
    const chosen = checking.get(row.id);
    if (chosen && !chosen.busy && chosen.wanted === (row.checks === "ja")) checking.delete(row.id);
    const [box] = label.children;
    const never = row.checks === "nie";
    box.checked = chosen?.wanted ?? row.checks === "ja";
    box.disabled = never || Boolean(chosen?.busy);
    box.ariaLabel = text("crew.checks_along_of", { role: row.name });
    label.title = never ? text("crew.checks_never") : "";
  }

  function hiddenRow(role) {
    const row = create("li");
    const whose = create("div", "", "whose");
    whose.append(create("strong"), create("p", "", "held"));
    const handles = create("div", "", "handles");
    const back = say(button("", "quiet-button", () => once(back, () => bring(role.id))), { text: "crew.show" });
    handles.append(back);
    row.append(whose, handles);
    return row;
  }

  function render() {
    const shown = rows(office, now);
    if (!shown.some(({ id }) => id === editing)) editing = null;
    keyed(list, shown, roleRow, fill);
    if (landing) land();
    const away = hiddenRows(office, now);
    aside.hidden = away.length === 0;
    keyed(hidden, away, hiddenRow, (node, row) => {
      const [whose, handles] = node.children;
      write(whose.children[0], row.name);
      write(whose.children[1], row.held);
      handles.children[0].ariaLabel = text("crew.show_role", { role: row.name });
      node.style.setProperty("--role", roleColour(row.name, office));
    });
    joining.show(office, offices);
    open.setAttribute("aria-expanded", String(!joining.root.hidden));
    begin.hidden = !shown.some(({ id, taken }) => id === fresh && !taken);
    if (fresh) begin.ariaLabel = text("crew.start_now_role", { role: fresh });
    const { title, notes: told, words: said, press } = errand(office, now);
    write(heading, title);
    write(words, said);
    guidelines.show(office, now);
    keyed(notes, told.map((line, id) => ({ id: `${id}`, line })), () => create("p", "", "hint"), (node, { line }) => write(node, line));
    words.hidden = send.hidden = !said;
    if (press) write(send, text(PRESS[press]));
  }

  return {
    open: clear,
    /** Öffnet gleich das Formular für eine neue Rolle. */
    join,
    /** Gleich zu den Arbeitsregeln. @param {string} [words] was dort steht */
    aim: (words) => guidelines.reach(words),
    show(state, { office: next }) {
      if (next?.id !== office?.id) clear();
      [office, now, offices] = [next, state.zeit, state.bueros];
      open.hidden = down.hidden = !next;
      show(state, next, next ? "" : text("view.no_office"));
      if (next) render();
    },
    focus: () => panel.focus({ preventScroll: true }),
  };
}
