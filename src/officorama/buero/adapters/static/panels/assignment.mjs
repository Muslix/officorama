// Der erste Auftrag im Fenster zum Starten: Vorlagen, der Text, worum es geht und das Speichern einer eigenen Vorlage (Spec 8).

import { button, create, keyed, once, say, write } from "../dom.mjs";
import { LONGEST_NAME, LONGEST_TASK, replaced, savedId, templatesOf, withTopic, written } from "../templates.mjs";
import { text } from "../texts.mjs";

/** So viel passt in „Worum geht es?“. Mehr gehört in den Auftrag. */
const LONGEST_TOPIC = 200;

/**
 * Was der Nutzer schreibt, bleibt je Büro stehen, bis damit jemand startet: Ein Klick daneben schließt das Fenster.
 *
 * @param {object} actions
 * @param {(office: string, template: object, before: string | null) => Promise<{trouble: string | null}>} actions.save
 * @param {(office: string, name: string) => Promise<{trouble: string | null}>} actions.remove
 * @param {(template: object | null) => void} actions.picked der Nutzer hat eine Vorlage gewählt oder wieder abgewählt
 * @param {() => {rolle: string, mit: object}} actions.chosen Rolle, Modell und Aufwand, die gerade gewählt sind
 * @param {(words: string, trouble?: boolean) => void} actions.tell
 */
export function assignmentPart({ save, remove, picked, chosen, tell }) {
  let office = null;
  /** Kennung der gewählten Vorlage; leer: keine. */
  let current = "";
  /** Was der Nutzer je Vorlage schon geschrieben hat: Wer eine andere ansieht, verliert nichts. */
  let drafts = new Map();
  /** Womit die Zeile zum Thema zuletzt entstand. */
  let topicBefore = "";
  /** Was in anderen Büros noch dasteht, je Büro. @type {Map<string, {current: string, drafts: Map<string, string>, topic: string}>} */
  const kept = new Map();
  /** Diese Vorlage soll wirklich weg? Es fragt der Knopf selbst; wer woanders hinklickt, meint nein. */
  let sure = false;

  const templates = create("section", "", "templates");
  const chips = say(create("div", "", "chips"), { label: "templates.all" });
  chips.setAttribute("role", "group");
  templates.append(say(create("h3"), { text: "templates.title" }), chips);

  const root = create("section", "", "assignment");
  const task = say(Object.assign(create("textarea"), { id: "first-task", rows: 2, maxLength: LONGEST_TASK }), { example: "templates.task_example" });
  const topic = say(Object.assign(create("input"), { id: "first-topic", type: "text", maxLength: LONGEST_TOPIC, autocomplete: "off" }), { example: "templates.topic_example" });
  const about = create("div", "", "topic");
  about.append(labelFor(topic, "templates.topic"), topic);
  const hint = create("p", "", "note");
  const keep = say(button("", "quiet-button", () => unfold(form.hidden)), { text: "templates.keep" });
  keep.setAttribute("aria-expanded", "false");
  const drop = button("", "quiet-button", () => (sure ? once(drop, forget) : ask(true)));
  drop.addEventListener("blur", () => ask(false));
  const handles = create("div", "", "handles");
  handles.append(keep, drop);
  const form = create("form", "", "keeping");
  const name = Object.assign(create("input"), { id: "template-name", type: "text", maxLength: LONGEST_NAME, required: true, autocomplete: "off" });
  const press = say(create("button", "", "choice"), { text: "templates.save" });
  form.append(labelFor(name, "templates.name"), name, press);
  form.hidden = true;
  root.append(labelFor(task, "templates.task"), task, about, hint, handles, form);

  function labelFor(field, key) {
    const label = say(create("label"), { text: key });
    label.htmlFor = field.id;
    return label;
  }

  const active = () => templatesOf(office).find(({ id }) => id === current) ?? null;
  const bare = () => withTopic(office, task.value, topicBefore, "");

  function pick(id) {
    drafts.set(current, bare());
    current = id === current ? "" : id;
    const template = active();
    fill();
    unfold(false);
    tell("");
    render();
    picked(template);
  }

  /** Schreibt den Text zur gewählten Vorlage ins Feld, mit dem Thema. */
  function fill() {
    topicBefore = topic.value.trim();
    task.value = withTopic(office, drafts.get(current) ?? active()?.auftrag ?? "", "", topicBefore);
  }

  function clear() {
    [current, drafts, topicBefore, sure] = ["", new Map(), "", false];
    task.value = topic.value = "";
  }

  /** Hebt auf, was hier geschrieben ist, oder räumt weg, was nur angesehen wurde. */
  function rest() {
    if (!office) return;
    drafts.set(current, bare());
    if (written(templatesOf(office), drafts, topic.value.trim())) kept.set(office.id, { current, drafts, topic: topic.value });
    else kept.delete(office.id);
  }

  function unfold(wanted) {
    form.hidden = !wanted;
    keep.setAttribute("aria-expanded", String(wanted));
    if (!wanted) return;
    const template = active();
    name.value = template?.own ? template.name : "";
    name.focus({ preventScroll: true });
    form.scrollIntoView({ block: "nearest" });
  }

  function ask(wanted) {
    sure = wanted;
    render();
  }

  async function forget() {
    const [to, template] = [office.id, active()];
    const { trouble } = await remove(to, template.name);
    if (to !== office.id) return;
    if (trouble) return tell(trouble, true);
    // Der Text bleibt stehen, falls es ein Versehen war. Die Rolle ist wieder frei zu wählen.
    drafts.delete(current);
    current = "";
    sure = false;
    render();
    picked(null);
    tell(text("templates.removed", { name: template.name }));
    keep.focus({ preventScroll: true });
  }

  function render() {
    if (!office) return;
    const template = active();
    keyed(chips, templatesOf(office), ({ id }) => button("", "choice", () => pick(id)), (chip, { id, name: called, own }) => {
      write(chip, called);
      chip.classList.toggle("mine", own);
      chip.setAttribute("aria-pressed", String(id === current));
    });
    const some = task.value.trim() !== "";
    about.hidden = handles.hidden = !some;
    if (!some && !form.hidden) unfold(false);
    drop.hidden = !template?.own;
    write(drop, text(sure ? "squads.remove_really" : "templates.remove"));
    // Bei den fertigen steht im Text, dass die Sitzung nichts ändern soll. Mehr als bitten kann das Büro nicht.
    write(hint, some ? [text("templates.arrives"), template && !template.own && text("templates.only_asked")].filter(Boolean).join(" ") : "");
    hint.hidden = !some;
  }

  task.addEventListener("input", () => {
    render();
    tell("");
  });
  topic.addEventListener("input", () => {
    const after = topic.value.trim();
    task.value = withTopic(office, task.value, topicBefore, after);
    topicBefore = after;
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    once(press, async () => {
      const [to, called] = [office.id, name.value];
      const { trouble } = await save(to, { name: called, auftrag: bare(), ...chosen() }, replaced(active(), called));
      if (to !== office.id) return;
      tell(trouble ?? text("templates.saved", { name: called.trim() }), Boolean(trouble));
      if (trouble) return;
      drafts.delete(current);
      // Der Stand mit der neuen Vorlage kommt gleich, dann ist sie auch zu sehen.
      current = savedId(called);
      unfold(false);
      render();
      keep.focus({ preventScroll: true });
    });
  });
  form.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    unfold(false);
    keep.focus();
  });

  return {
    templates,
    root,
    active,
    /** Was sie als Erstes bekommt; leer, wenn der Nutzer nichts geschrieben hat. */
    task: () => task.value.trim(),
    rest,
    /** @param {boolean} plain ohne Vorlage: Gefragt ist eine bestimmte Rolle. Ihr Text kommt wieder, sobald man sie wählt. */
    open(place, plain) {
      office = place;
      clear();
      const before = kept.get(place.id);
      if (before) {
        [current, drafts, topic.value] = [before.current, before.drafts, before.topic];
        // Gibt es die Vorlage nicht mehr, bleibt ihr Text.
        if (current && !active()) {
          drafts.set("", drafts.get(current));
          current = "";
        }
        if (plain) current = "";
        fill();
      }
      unfold(false);
      render();
    },
    /** Mit diesem Text ist jemand gestartet. Was der Nutzer sonst noch schrieb, bleibt. */
    sent(to, words) {
      kept.delete(to);
      if (to !== office.id || words !== task.value.trim()) return;
      drafts.delete(current);
      current = topic.value = "";
      fill();
    },
    /** Der neue Stand. Was im Feld steht, gehört dem Nutzer. */
    show(place) {
      office = place;
      render();
    },
  };
}
