// Leiste oben, rechts: allen im Büro schreiben, das Büro oder alles anhalten und weiterlaufen lassen (Spec 8).

import { button, create, once, say, sayingButton, write } from "../dom.mjs";
import { WAYS } from "../fresh.mjs";
import { crowd, curtain, missed, reach, strangers } from "../steering.mjs";
import { text as said } from "../texts.mjs";
import { dispatchSwitch } from "./dispatch.mjs";
import { writingForm } from "./writing.mjs";

/** So lange steht in der Leiste, wer nicht erreicht wurde, in Millisekunden. */
const READING = 8000;
const CHOICES = { aus: "fresh.way_aus", fragen: "fresh.way_fragen", von_selbst: "fresh.way_von_selbst" };

/**
 * @param {(id: string) => HTMLElement} element
 * @param {object} actions
 * @param {(office: string, message: object) => Promise<object>} actions.write Text und Anhänge aus `Drafts`
 * @param {(command: "hold" | "weiter", office?: string) => Promise<object>} actions.steer
 * @param {(command: "zeigen" | "verstecken") => Promise<object>} actions.turnTerminals gilt für alle Büros
 * @param {(office: string, choice: {art: string, unter: number}) => Promise<object>} actions.afterCard was nach jeder Karte geschieht
 * @param {(office: string) => Promise<{trouble: string | null}> | null} actions.meet beruft ein Meeting ein; `null`, wo es dafür nur eine Nachricht an die Leitung aufsetzt
 * @param {object} actions.dispatch siehe `dispatchSwitch`
 */
export function everyone(element, { write: send, steer, turnTerminals, meet, afterCard, dispatch }) {
  let state = null;
  /** Das gezeigte Büro, und das, für das die offene Liste gilt. */
  let [current, office] = [null, null];
  /** Angehalten, aber in keinem offenen Büro: Der Stand kennt sie nicht, „Weiter“ gilt ihnen trotzdem. */
  let elsewhere = [];
  let fading = 0;
  /** Die letzte Wahl für nach der Karte, bis der Server sie hat. */
  let chosen = Promise.resolve();

  const title = create("h2");
  const whom = create("p", "", "note");
  const form = writingForm(async (to, message) => {
    const { answer, trouble } = await send(to, message);
    if (trouble) return { trouble };
    const reached = Object.keys(answer.nachrichten).length;
    if (!reached) return { trouble: missed(state, answer.nicht_erreicht) || said("everyone.unreachable") };
    return { said: [said("everyone.goes_to", { count: reached }), missed(state, answer.nicht_erreicht)].filter(Boolean).join(" ") };
  });
  const hold = sayingButton("everyone.hold", "choice", () => once(hold, () => steerOffice("hold")));
  const release = button("", "choice", () => once(release, () => steerOffice("weiter")));
  const row = create("div", "", "row");
  row.append(hold, release);
  const lead = create("div", "", "row");
  const call = sayingButton("everyone.meeting", "choice", () => once(call, async () => {
    const to = office;
    const done = await meet(to);
    if (done) form.say(to, done.trouble ? { trouble: done.trouble } : { said: said("everyone.meeting_called") });
  }));
  lead.append(call);
  const about = create("p", "", "note");
  const after = create("section", "", "after-card");
  const ways = new Map(
    WAYS.map((way) => {
      const radio = Object.assign(create("input"), { type: "radio", name: "after-card", value: way });
      radio.addEventListener("change", chooseWay);
      return [way, radio];
    }),
  );
  const picks = say(create("div"), { label: "fresh.after_each" });
  picks.setAttribute("role", "radiogroup");
  for (const [way, radio] of ways) {
    const label = create("label", "", "only");
    label.append(radio, say(create("span"), { text: CHOICES[way] }));
    picks.append(label);
  }
  const small = Object.assign(create("input"), { type: "number", min: 0, max: 1000, step: 10, required: true });
  small.addEventListener("change", chooseWay);
  const smallLabel = create("label", "", "small");
  smallLabel.append(say(create("span"), { text: "fresh.small" }), small);
  after.append(say(create("h3"), { text: "fresh.after_each" }), picks, smallLabel, say(create("p", "", "note"), { text: "fresh.after_note" }));
  const handing = dispatchSwitch(dispatch);
  const curtains = create("section");
  const raise = say(button("", "choice", () => once(raise, () => turn("zeigen"))), { text: "terminal.show_all" });
  const lower = say(button("", "choice", () => once(lower, () => turn("verstecken"))), { text: "terminal.hide_all" });
  const both = create("div", "", "row");
  both.append(raise, lower);
  curtains.append(say(create("h3"), { text: "terminal.all" }), both, say(create("p", "", "note"), { text: "terminal.all_note" }));
  element("everyone-list").replaceChildren(
    title, whom, form.root, row, say(create("p", "", "note"), { text: "everyone.step" }),
    say(create("h3"), { text: "everyone.meeting_title" }), lead, about,
    after, handing.root, curtains,
  );

  async function steerOffice(command) {
    const to = office;
    const { answer, trouble } = await steer(command, to);
    form.say(to, { trouble: trouble ?? (missed(state, answer.nicht_erreicht) || null) });
    refresh();
  }

  /**
   * Gilt sofort. Ging es schief, zeigt der nächste Stand wieder, was gilt. Zahl und Art ändert er oft kurz nacheinander:
   * Zugleich geschickt, gälte vielleicht am Ende die ältere Wahl.
   */
  async function chooseWay() {
    if (!small.reportValidity()) return;
    const to = office;
    const [way] = [...ways].find(([, radio]) => radio.checked);
    const choice = { art: way, unter: Number(small.value) * 1000 };
    const sent = chosen.then(() => afterCard(to, choice));
    chosen = sent.catch(() => {});
    const { trouble } = await sent;
    form.say(to, { trouble: trouble ?? null });
    if (trouble) refresh();
  }

  async function turn(command) {
    const { answer, trouble } = await turnTerminals(command);
    const count = answer?.anzahl ?? 0;
    form.say(office, trouble ? { trouble } : { said: command === "zeigen" ? said("terminal.all_shown", { count }) : said("terminal.all_hidden", { count }) });
  }

  async function steerAll(command) {
    const { answer, trouble } = await steer(command);
    if (!trouble) elsewhere = command === "hold" ? strangers(state, answer.personen) : [];
    const nobody = !trouble && !answer.personen.length && !answer.nicht_erreicht.length;
    tell(trouble ?? (nobody ? said("bar.none_started") : missed(state, answer.nicht_erreicht)));
    refresh();
  }

  function tell(text, good = false) {
    write(element("steered"), text);
    element("steered").classList.toggle("good", good);
    clearTimeout(fading);
    fading = setTimeout(() => write(element("steered"), ""), READING);
  }

  for (const [id, command] of [["hold-all", "hold"], ["release-all", "weiter"]]) element(id).addEventListener("click", () => once(element(id), () => steerAll(command)));

  function refresh() {
    const all = crowd(state);
    const count = all.held.length + elsewhere.length;
    write(element("release-all"), count ? said("bar.release_all_count", { count }) : said("bar.release_all"));
    // Der Knopf verschwindet, der Fokus geht zu seinem Gegenstück.
    if (!count && document.activeElement === element("release-all")) element("hold-all").focus();
    element("release-all").hidden = !count;
    element("everyone").hidden = !current;
    const there = office && state.bueros.find(({ id }) => id === office);
    if (!there) return;
    const here = crowd(state, office);
    write(title, said("everyone.title", { office: there.name }));
    write(whom, reach(here));
    form.show(office, here.able.length > 0);
    write(about, said(there.team?.meeting ? "everyone.meeting_note" : "everyone.lead_note"));
    write(release, here.held.length ? said("steer.release_count", { count: here.held.length }) : said("steer.release"));
    hold.disabled = here.held.length >= here.able.length;
    release.disabled = !here.held.length;
    after.hidden = !there.board;
    const { art, unter } = there.nach_der_karte;
    // Was er gerade einstellt, überschreibt kein Stand.
    if (!after.contains(document.activeElement)) {
      ways.get(art).checked = true;
      small.value = Math.round(unter / 1000);
    }
    smallLabel.hidden = art === "aus";
    handing.show(there, state.limits);
    const { hidden, visible } = curtain(state);
    curtains.hidden = !hidden && !visible;
    raise.disabled = !hidden;
    lower.disabled = !visible;
  }

  return {
    /** Sagt für einen Moment etwas in der Leiste. @param {boolean} [good] es hat geklappt */
    tell,
    /** Beim Öffnen der Liste: Ab jetzt gilt sie diesem Büro, auch wenn der Nutzer in ein anderes geht. */
    open() {
      office = current;
      refresh();
    },
    show(next, shown) {
      state = next;
      current = shown?.id ?? null;
      refresh();
    },
  };
}
