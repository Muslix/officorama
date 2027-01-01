// Die Leiste über der Mediathek: wie viele Urteile noch niemand bekommen hat, und der eine Knopf, der sie abschickt.

import { sendVerdicts, tickOffVerdicts, wordVerdicts } from "../actions.mjs";
import { create, once, sayingButton, button, write } from "../dom.mjs";
import { text } from "../texts.mjs";
import { marksOf, openOnes, outgoing, reachable, stillCopied } from "../verdicts.mjs";

/**
 * @param {object} actions
 * @param {{fetch: typeof fetch, token: string}} actions.server
 * @param {(words: string) => Promise<void>} actions.copy
 * @param {(person: string, words: string) => Promise<{trouble?: string, said?: string}>} actions.bring holt das Fenster und kopiert vorher den Text
 * @param {() => Promise<void>} actions.changed an den Urteilen hat sich etwas geändert
 */
export function outbox({ server, copy, bring, changed }) {
  let [office, open] = [null, []];
  /** Für diese Urteile war niemand zu erreichen, und wer damals da war. */
  let [stuck, around] = [new Set(), ""];
  /** Was zuletzt geschah, und welche Urteile in der Zwischenablage liegen, mit ihren Marken. */
  let [told, copied] = [{ words: "", trouble: false }, {}];
  /** In diesem Büro hat er sie kopiert. */
  let copiedIn = null;

  const count = create("p", "", "how-many-open");
  const why = create("p", "", "hint");
  const send = button("", "main-button", () => once(send, async () => {
    if (outgoing(office, open, stuck).byHand) await hand();
    else await deliver();
  }));
  const tick = sayingButton("outbox.tick", "choice", () => once(tick, async () => {
    const here = office;
    const { trouble } = await tickOffVerdicts(server, here.id, stillCopied(copied, open));
    if (elsewhere(here)) return;
    if (!trouble) copied = {};
    await changed();
    tell(here, trouble ?? text("outbox.ticked"), Boolean(trouble));
  }));
  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const root = create("div", "", "outbox");
  root.append(count, why, said, tick, send);

  /** Der Nutzer ist inzwischen in einem anderen Büro oder hat die Mediathek geschlossen. */
  const elsewhere = (here) => here.id !== office?.id;

  function tell(here, words, trouble = false) {
    if (elsewhere(here)) return;
    told = { words, trouble };
    render();
  }

  async function deliver() {
    const here = office;
    const { answer, trouble } = await sendVerdicts(server, here.id, marksOf(open));
    if (elsewhere(here)) return;
    if (answer) stuck = new Set(answer.offen);
    await changed();
    if (trouble) tell(here, trouble, true);
    else tell(here, answer.abgeschickt.length ? text("outbox.sent", { count: answer.abgeschickt.length }) : "");
  }

  async function hand() {
    const [here, chosen] = [office, marksOf(open)];
    const { answer, trouble } = await wordVerdicts(server, here.id, chosen);
    if (trouble) {
      await changed();
      return tell(here, trouble, true);
    }
    const result = answer.person ? await bring(answer.person, answer.text) : await copy(answer.text).then(() => ({ said: text("outbox.copied") }), () => ({ trouble: text("crew.copy_failed") }));
    // Auch wenn sich das Fenster nicht finden ließ, liegt der Text in der Zwischenablage.
    if (copiedIn === here.id && (!result.trouble || answer.person)) copied = chosen;
    tell(here, result.trouble ?? result.said, Boolean(result.trouble));
  }

  function render() {
    const left = open.length > 0;
    root.hidden = !left && !told.words;
    const way = left ? outgoing(office, open, stuck) : { words: "", why: "" };
    write(count, left ? text("outbox.count", { count: open.length }) : "");
    write(why, told.words ? "" : way.why);
    write(send, way.words);
    send.hidden = !left;
    tick.hidden = !Object.keys(stillCopied(copied, open)).length;
    write(said, told.words);
    said.classList.toggle("trouble", told.trouble);
  }

  return {
    root,
    /** @param {object} list die Mediathek, wie der Server sie liefert */
    show(here, list) {
      if (here.id !== office?.id) {
        [told, stuck, open] = [{ words: "", trouble: false }, new Set(), []];
        // Er schließt sie, um den Text einzufügen, und will danach abhaken.
        if (here.id !== copiedIn) [copied, copiedIn] = [{}, here.id];
      }
      // Es kam oder ging jemand: Vielleicht ist jetzt doch einer zu erreichen.
      if (around !== reachable(here)) [stuck, around] = [new Set(), reachable(here)];
      const next = openOnes(list);
      // Ein neues Urteil: Was zum vorigen Abschicken zu sagen war, ist vorbei.
      if (next.some(({ urteil }) => !open.some((each) => each.urteil.marke === urteil.marke))) told = { words: "", trouble: false };
      [office, open] = [here, next];
      render();
    },
    /** Die Mediathek geht zu. Beim nächsten Öffnen fängt alles von vorn an, nur das Kopierte lässt sich noch abhaken. */
    leave() {
      office = null;
    },
  };
}
