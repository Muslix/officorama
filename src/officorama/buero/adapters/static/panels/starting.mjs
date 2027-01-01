// Jemanden an einen leeren Tisch setzen: Vorlage oder Rolle wählen, auf Wunsch einen ersten Auftrag mitgeben, neu beginnen oder eine frühere Sitzung fortsetzen (Spec 8).

import { moment } from "../amounts.mjs";
import { button, create, once, say, sayingButton, write } from "../dom.mjs";
import { modelName, otherModel } from "../models.mjs";
import { startable, withRole } from "../templates.mjs";
import { text } from "../texts.mjs";
import { anywayQuestion } from "./anyway.mjs";
import { assignmentPart } from "./assignment.mjs";
import { modelChoice } from "./model.mjs";
import { newRoleForm } from "./new-role.mjs";
import { roleChoices } from "./roles.mjs";

/**
 * @param {HTMLElement} root
 * @param {object} actions
 * @param {{fetch: typeof fetch, token: string}} actions.server für `newRoleForm`
 * @param {(office: string, role: string) => Promise<{sessions: object[], trouble: string | null}>} actions.earlier
 * @param {(office: string, role: string, how: {session: string | null, model: object, anyway: boolean, task: string}) => Promise<object>} actions.start
 * @param {Function} actions.choose siehe `modelChoice`
 * @param {() => Promise<{answer: {hintergrund: boolean} | null}>} actions.terminals
 * @param {(wanted: boolean) => Promise<{trouble: string | null}>} actions.startInBackground
 * @param {Function} actions.saveTemplate siehe `assignmentPart`
 * @param {Function} actions.removeTemplate siehe `assignmentPart`
 * @param {(role: string, trouble: string | null) => void} actions.started ihr Fenster geht auf; `trouble`: Ihre Wahl ließ sich nicht merken
 */
export function startingDialog(root, { server, earlier, start, choose: keepModel, terminals, startInBackground, saveTemplate, removeTemplate, started }) {
  /** Für welches Büro, welche Rolle, und wie spät es beim Öffnen war. */
  let [office, role, now] = [null, null, ""];
  /** Das Büro und alle anderen aus dem letzten Stand. */
  let [place, offices] = [null, []];
  /** Für diese Rolle hat der Nutzer das Fenster geöffnet. */
  let first = null;
  let busy = false;
  const title = create("h2");
  const why = create("p", "", "note");
  const roles = roleChoices(choose);
  roles.root.setAttribute("role", "group");
  say(roles.root, { label: "role.role" });
  const joining = newRoleForm({ server, tell: (words, good) => tell(words, Boolean(words) && !good), added: joined, cancelled: () => make(false) });
  const more = sayingButton("crew.new_role_more", "quiet-button", () => make(true));
  const model = modelChoice(keepModel, tell, () => compare());
  const assignment = assignmentPart({
    save: saveTemplate,
    remove: removeTemplate,
    picked: adopt,
    chosen: () => ({ rolle: role, mit: model.value() }),
    tell,
  });
  const only = create("label", "", "only");
  const tick = Object.assign(create("input"), { type: "checkbox" });
  const otherwise = create("span", "", "note");
  only.append(tick, say(create("span"), { text: "model.once" }), otherwise);
  const fresh = sayingButton("start.fresh", "main-button", () => launch(null));
  const before = create("section");
  const rows = create("ul", "", "folders");
  const reread = say(create("p", "", "note"), { text: "model.reread" });
  const too = say(create("p", "", "note"), { text: "templates.also_earlier" });
  before.append(say(create("h3"), { text: "start.or_go_on" }), too, rows, reread);
  const question = anywayQuestion();
  const unseen = create("label", "", "only");
  const curtain = Object.assign(create("input"), { type: "checkbox" });
  unseen.append(curtain, say(create("span"), { text: "terminal.background" }));
  curtain.addEventListener("change", () => once(curtain, async () => {
    const wanted = curtain.checked;
    const { trouble } = await startInBackground(wanted);
    if (trouble) tell(trouble, true);
    unveil(trouble ? !wanted : wanted);
  }));
  const where = create("p", "", "note");
  const said = create("p", "", "said");
  said.setAttribute("aria-live", "polite");
  root.replaceChildren(title, why, assignment.templates, roles.root, more, joining.root, model.fields, only, model.everyone, assignment.root, fresh, before, question.root, said, unseen, where);

  function unveil(background) {
    curtain.checked = background;
    say(where, { text: background ? "terminal.background_note" : "terminal.window_note" });
  }

  function tell(words, trouble = false) {
    write(said, words);
    said.classList.toggle("trouble", trouble);
  }

  /** Solange eine neue Rolle entsteht, steht nur ihr Formular da: Modell und Aufwand gäbe es sonst zweimal. */
  function make(wanted) {
    root.classList.toggle("making", wanted);
    if (!wanted) return more.focus({ preventScroll: true });
    question.drop();
    tell("");
    joining.start(place, offices);
    root.scrollTop = 0;
  }

  /** Die neue Rolle ist gleich gewählt. */
  function joined(name) {
    first = name;
    root.classList.remove("making");
    choose(name);
    tell(text("crew.added", { name }));
    fresh.focus({ preventScroll: true });
    fresh.scrollIntoView({ block: "nearest" });
  }

  /** Der Haken steht nur da, wenn es etwas zu merken gäbe, der Hinweis nur, wenn er für eine der Sitzungen gilt. */
  function compare() {
    if (!place) return;
    only.hidden = !model.differs();
    write(otherwise, text("model.otherwise", { role }));
    const value = model.value();
    reread.hidden = ![...rows.children].some(({ dataset }) => dataset.model && otherModel(dataset.model, value));
  }

  /** Rolle, Modell und Aufwand einer Vorlage. Ohne eine ist es wieder wie beim Öffnen. */
  function adopt(template) {
    const wanted = template?.rolle ?? first;
    const found = startable(place, wanted);
    choose(found);
    if (template && found !== wanted) tell(text("templates.role_gone", { role: wanted }), true);
  }

  async function choose(next) {
    role = next;
    question.drop();
    tell("");
    tick.checked = false;
    model.open(place, offices, next);
    const preset = assignment.active()?.mit;
    if (preset) {
      model.set(preset);
      // Eine Vorlage soll nicht nebenbei ändern, womit die Rolle sonst startet.
      tick.checked = true;
    }
    showRoles();
    const [to, asked] = [office, next];
    const { sessions, trouble } = await earlier(to, asked);
    // Inzwischen kann der Nutzer eine andere Rolle gewählt haben.
    if (to !== office || asked !== role) return;
    before.hidden = !sessions.length;
    rows.replaceChildren(...sessions.map(suggestion));
    compare();
    if (trouble) tell(trouble, true);
  }

  function showRoles() {
    const shown = withRole(place, role);
    roles.show(shown, role);
    // Zu einer fertigen Vorlage gehört ihre eigene Rolle.
    more.hidden = shown !== place;
  }

  function suggestion({ id, titel, zeit, modell }) {
    const row = create("li");
    row.dataset.model = modell ?? "";
    const press = button("", "folder", () => launch(id));
    press.title = titel;
    press.append(create("strong", titel), create("span", moment(zeit, now), "when"), ...(modell ? [create("span", text("model.ran_with", { model: modelName(modell) }), "where")] : []));
    row.append(press);
    return row;
  }

  async function launch(session) {
    if (busy) return;
    const [to, as] = [office, role];
    let [value, keeps, task] = [null, false, ""];
    const done = await question.run(async (anyway) => {
      busy = true;
      // Jedes Mal neu: Solange die Rückfrage offen ist, lassen sich Felder und Haken noch ändern.
      [value, keeps, task] = [model.value(), model.differs() && !tick.checked, assignment.task()];
      tell(text("start.starting"));
      const answer = await start(to, as, { session, model: value, anyway, task });
      tell("");
      busy = false;
      return answer;
    });
    if (!done) return;
    if (done.trouble) return tell(done.trouble, true);
    assignment.sent(to, task);
    if (root.matches(":popover-open")) root.hidePopover();
    // Erst jetzt: Wer es sich bei der Rückfrage anders überlegt, hat auch nichts gewählt.
    const kept = keeps ? await keepModel(to, as, value) : { trouble: null };
    started(as, kept.trouble);
  }

  root.addEventListener("toggle", ({ newState }) => {
    if (newState !== "closed") return;
    question.drop();
    joining.stop();
    root.classList.remove("making");
    assignment.rest();
  });

  return {
    /** @param {object} shown das Büro aus dem Stand @param {string} wanted Rolle @param {string} [reason] warum gefragt wird @param {boolean} [ready] der Nutzer hat schon entschieden, wer kommt: Dann ist „Neu beginnen“ gleich zu sehen */
    open(shown, wanted, { zeit, bueros }, reason = "", ready = false) {
      [office, now, place, offices] = [shown.id, zeit, shown, bueros];
      write(title, text("start.title", { office: shown.name }));
      write(why, reason);
      why.hidden = !reason;
      before.hidden = true;
      // Steht da ein Grund, geht es um diese eine Rolle.
      assignment.open(shown, Boolean(reason));
      first = startable(shown, wanted);
      adopt(assignment.active());
      terminals().then(({ answer }) => {
        unseen.hidden = !answer;
        unveil(answer?.hintergrund ?? false);
      });
      root.showPopover();
      // Bei vielen Rollen steht der Knopf weiter unten. Zuerst zu sehen ist trotzdem der Anfang.
      fresh.focus({ preventScroll: true });
      if (ready) fresh.scrollIntoView({ block: "nearest" });
    },
    /** Der neue Stand: Vielleicht gilt inzwischen für alle etwas anderes. */
    show({ bueros }) {
      if (!root.matches(":popover-open")) return;
      place = bueros.find(({ id }) => id === office) ?? place;
      offices = bueros;
      // Verschwindet die Rolle aus den Team-Dateien, startet mit ihr niemand mehr.
      const still = startable(place, role);
      if (still !== role && !busy) choose(still);
      else showRoles();
      assignment.show(place);
      model.follow(bueros);
      joining.show(place, offices);
    },
  };
}
