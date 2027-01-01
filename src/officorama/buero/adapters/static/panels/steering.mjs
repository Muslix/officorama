// Der Fuß der Karte: schreiben, zurückziehen, anhalten, weiterlaufen lassen, fortsetzen und das Fenster holen (Spec 8).

import { button, create, once, say, sayingButton, write } from "../dom.mjs";
import { lookThere, steering } from "../steering.mjs";
import { text as words } from "../texts.mjs";
import { anywayQuestion } from "./anyway.mjs";
import { joiningPart } from "./joining.mjs";
import { unfoldingList } from "./unfolding.mjs";
import { writingForm } from "./writing.mjs";

/** So lange wartet der Knopf höchstens darauf, dass der Stand „Hold“ oder „Weiter“ zeigt, in Millisekunden. */
const PATIENCE = 3000;

/**
 * @param {object} actions jede liefert `{trouble}`, den Satz, was schiefging, oder `null`
 * @param {(person: string, message: object) => Promise<object>} actions.write Text und Anhänge aus `Drafts`
 * @param {(person: string, letter: string) => Promise<object>} actions.withdraw
 * @param {(person: string, command: "hold" | "weiter") => Promise<object>} actions.steer
 * @param {(person: string, anyway: boolean) => Promise<object>} actions.resume
 * @param {(person: string, text: string) => Promise<object>} actions.toFront holt das Fenster und kopiert vorher den Text
 * @param {(person: string) => Promise<object>} actions.hide versteckt ihr Terminal
 * @param {(person: string) => Promise<object>} actions.unmark hebt auf, was in ihrem Terminal markiert ist
 * @param {(text: string) => Promise<{text: string | null, trouble: string | null}>} actions.read holt eine eigene Nachricht ganz
 * @param {object} actions.joining siehe `joiningPart`
 * @param {() => void} actions.lost der Fokus verschwand mit einer eigenen Nachricht
 */
export function steeringPart({ write: send, withdraw, steer, resume, toFront, hide, unmark, read, joining, lost }) {
  let shown = null;
  let held = false;
  let able = false;
  let away = false;
  let joins = false;
  /** Der Knopf zu ihrem Fenster, und ob er schon oben steht, wo sie wartet. */
  let [window, above] = [null, false];
  /** Bei wem gerade gedrückt wurde und was gelten soll. */
  const pressed = new Map();
  const root = create("div", "", "foot");
  // Warum hier kein Feld steht, in einer Zeile. Was hilft, klappt darunter auf.
  const why = button("", "unfold why", () => explain(way.hidden));
  const way = create("p", "", "quiet way");
  const board = joiningPart(joining, (person, said) => {
    form.say(person, said);
    update();
  });
  const list = create("ul", "", "letters");
  say(list, { label: "steer.your_messages" });
  const letters = unfoldingList(list, { read, make: entry, update: renew, keep: false, lost });
  const back = sayingButton("steer.continue", "main-button", () => once(back, goOn));
  const question = anywayQuestion();
  const form = writingForm(send, () => update());
  const hold = button("", "choice hold", press);
  form.row.append(hold);
  const state = create("p", "", "quiet");
  const front = button("", "quiet-button", bring);
  const conceal = button("", "quiet-button", () => once(conceal, async () => {
    const person = shown;
    const { trouble } = await hide(person);
    form.say(person, trouble ? { trouble } : { said: words("terminal.hidden") });
    // Gleich steht hier nur noch „Terminal zeigen“.
    front.focus();
  }));
  const windows = create("div", "", "windows");
  windows.append(front, conceal);
  root.append(why, back, way, board.root, question.root, list, form.root, state, windows);

  /** Klappt alles zu und lässt die Frage fallen: Eine andere Karte ist offen oder gar keine. */
  function leave() {
    letters.clear();
    question.drop();
    explain(false);
  }

  function explain(open) {
    way.hidden = !open;
    board.show(open && joins ? shown : null);
    why.setAttribute("aria-expanded", String(open));
  }

  function bring() {
    return once(front, async () => {
      const person = shown;
      form.say(person, await toFront(person, form.draft(person).trim()));
    });
  }

  async function goOn() {
    const person = shown;
    const done = await question.run((anyway) => resume(person, anyway));
    if (done) form.say(person, done.trouble ? done : { said: words("terminal.starting") });
  }

  async function press() {
    if (pressed.has(shown)) return;
    const [person, wanted] = [shown, !held];
    pressed.set(person, wanted);
    update();
    const { trouble } = await steer(person, wanted ? "hold" : "weiter");
    form.say(person, { trouble });
    if (trouble) pressed.delete(person);
    else setTimeout(() => done(person, wanted), PATIENCE);
    update();
  }

  function done(person, wanted) {
    if (pressed.get(person) !== wanted) return;
    pressed.delete(person);
    update();
  }

  function update() {
    write(hold, held ? words("steer.release") : words("steer.hold"));
    hold.disabled = !able;
    hold.ariaDisabled = pressed.has(shown) ? "true" : null;
    const copies = form.draft(shown).trim() !== "";
    front.hidden = !window || (above && !copies);
    write(front, (copies ? window?.copies : window?.plain) ?? "");
    write(conceal, words("terminal.hide"));
    windows.hidden = front.hidden && conceal.hidden;
    // Ohne Feld passt der Knopf in die Zeile mit dem Grund.
    root.classList.toggle("brief", form.isBare());
  }

  function entry({ id }, text) {
    const row = create("li");
    const undo = sayingButton("steer.withdraw", "quiet-button", () => once(undo, async () => {
      const person = shown;
      const { trouble } = await withdraw(person, id);
      form.say(person, { trouble });
      // Die Zeile verschwindet gleich, der Fokus soll nicht mit ihr gehen.
      if (!trouble && document.activeElement === undo) form.focus();
    }));
    row.append(text, create("span", "", "note"), undo);
    return row;
  }

  function renew(row, { note, waits }) {
    const [, when, undo] = row.children;
    write(when, note);
    undo.hidden = !waits;
  }

  return {
    root,
    show(person, now) {
      const another = shown !== person.id;
      if (another) leave();
      const facts = steering(person, now, letters.isOpen);
      // Sie ist da: „Startet“ hat sich erledigt.
      if (!another && away && !facts.away) form.say(shown, {});
      shown = person.id;
      ({ held, able, away, joins, front: window } = facts);
      above = lookThere(person) !== "";
      if (pressed.get(shown) === held) pressed.delete(shown);
      write(why, facts.why);
      why.hidden = !facts.why;
      if (!facts.why) explain(false);
      write(way, facts.way);
      board.show(joins && !way.hidden ? shown : null);
      letters.show(facts.letters);
      write(state, facts.hold);
      state.hidden = !facts.hold;
      // Wem das Büro nicht schreiben kann, bei dem steht das Feld nur mit etwas Vorbereitetem da, zum Hinüberkopieren.
      form.show(shown, able, !away, true);
      conceal.hidden = !facts.hides;
      if (!away) question.drop();
      back.hidden = !away || !question.root.hidden;
      update();
    },
    leave,
    /** Holt das Fenster, wie der Knopf hier unten. */
    toFront: bring,
    /** @param {HTMLButtonElement} pressed gleich steht er nicht mehr da */
    unmark: (pressed) =>
      once(pressed, async () => {
        const person = shown;
        const { trouble } = await unmark(person);
        form.say(person, trouble ? { trouble } : { said: words("terminal.unmarked") });
        update();
        if (!trouble && pressed.ownerDocument.activeElement === pressed) lost();
      }),
    /** Setzt etwas Vorbereitetes in das Feld. */
    prepare(person, text, files) {
      form.prepare(person, text, files);
      form.say(person, { said: able ? words("steer.prepared_send") : words("steer.prepared_paste") });
      update();
    },
  };
}
