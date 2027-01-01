// Hinter „Meeting …“: was die Meetings kosteten, was sie brachten und der Vorschlag, seltener zu tagen (Spec 6). Gelesen wird nur, solange die Liste offen ist.

import { create, once, sayingButton, write } from "../dom.mjs";
import { text } from "../texts.mjs";
import { worth } from "../worth.mjs";

/**
 * @param {{look: (office: string) => Promise<object>, rarer: (office: string, rhythm: string) => Promise<object>, keep: (office: string, after: number) => Promise<object>}} actions
 */
export function worthPart({ look, rarer, keep }) {
  const cost = create("p", "", "note");
  const sum = create("p");
  const offer = create("div", "", "rarer");
  const yes = sayingButton({}, "choice", () => once(yes, async () => {
    const [to, { rhythm }] = [place, shown.rarer];
    const { trouble } = await rarer(to, rhythm);
    if (to !== place) return;
    if (trouble) return tell(trouble, trouble);
    // Der neue Rhythmus steht erst im nächsten Stand. Bis dahin fragt es nicht noch einmal.
    settle("meeting.rarer_done", facts && { ...facts, bilanz: { ...facts.bilanz, seltener: null } });
  }));
  const no = sayingButton("meeting.rarer_no", "choice", () => once(no, async () => {
    const to = place;
    const { answer, trouble } = await keep(to, shown.rarer.after);
    if (to !== place) return;
    if (trouble) return tell(trouble, trouble);
    settle("meeting.rarer_kept", answer);
  }));
  const row = create("div", "", "row");
  row.append(yes, no);
  const why = create("p", "", "note");
  offer.append(why, row);
  const said = create("p", "", "said");
  said.setAttribute("aria-live", "polite");
  said.tabIndex = -1;
  const about = create("div", "", "worth");
  about.append(sum, offer, said);

  let place = null;
  /** Wofür zuletzt gelesen wurde; `null`: Beim nächsten Mal neu. */
  let read = null;
  let turn = 0;
  let facts = null;
  let shown = worth({ letztes: null, bilanz: null });

  function tell(words, trouble = null) {
    write(said, words);
    said.classList.toggle("trouble", Boolean(trouble));
  }

  function take(found) {
    turn += 1;
    facts = found;
    draw();
  }

  /** Der Nutzer hat entschieden: Der Vorschlag geht, und mit ihm der Knopf. Wer darauf stand, steht danach auf der Antwort. */
  function settle(key, found) {
    const stood = offer.contains(document.activeElement);
    tell(text(key));
    take(found);
    if (stood) said.focus({ preventScroll: true });
  }

  function draw() {
    shown = worth(facts ?? { letztes: null, bilanz: null });
    write(cost, shown.cost ?? "");
    cost.hidden = !shown.cost;
    write(sum, shown.sum ?? "");
    sum.hidden = !shown.sum;
    offer.hidden = !shown.rarer;
    write(why, text("meeting.rarer"));
    write(yes, shown.rarer?.name ?? "");
  }

  async function load() {
    const mine = ++turn;
    const { answer, trouble } = await look(place);
    if (mine !== turn) return;
    if (trouble) {
      read = null;
      return tell(trouble, trouble);
    }
    if (said.classList.contains("trouble")) tell("");
    take(answer);
  }

  draw();
  return {
    cost,
    about,
    /** @param {object} office @param {boolean} open ob die Liste offen ist */
    show(office, open) {
      if (place !== office.id) {
        [place, facts, read] = [office.id, null, null];
        turn += 1;
        tell("");
      }
      draw();
      if (!open) {
        read = null;
        tell("");
        return;
      }
      const key = JSON.stringify([office.board?.aenderung, office.team?.meeting?.rhythmus]);
      if (key === read) return;
      read = key;
      load();
    },
  };
}
