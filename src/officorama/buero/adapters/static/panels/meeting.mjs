// Das Meeting zum Bedienen und Lesen: die Leiste, solange es läuft, die Liste oben hinter „Meeting …“ und das Ganze als
// Text. Worte kommen aus `minutes.mjs`, vorgespielt wird es in `room/`.

import { button, create, keyed, once, say, sayingButton, write } from "../dom.mjs";
import { staleness } from "../facts.mjs";
import { invitation, minutes, progress } from "../minutes.mjs";
import { look, roleColour } from "../room/colours.mjs";
import { text as phrase } from "../texts.mjs";
import { worthPart } from "./worth.mjs";

/**
 * Die Leiste am Raum. Sie steht nur da, solange ein Meeting läuft.
 * @param {HTMLElement} bar leeres Element
 * @param {{pause: (on: boolean) => void, skip: () => void, read: () => void}} actions
 */
export function meetingBar(bar, { pause, skip, read }) {
  let paused = false;
  const title = create("strong");
  const text = create("span");
  const words = create("p");
  words.append(title, text);
  const hold = button("", "choice", () => pause(!paused));
  const over = sayingButton({ text: "meeting.skip", title: "meeting.skip_hint" }, "choice", skip);
  bar.replaceChildren(words, hold, over, sayingButton("meeting.read", "choice", read));
  return (status) => {
    bar.hidden = status === null;
    if (!status) return;
    ({ paused } = status);
    const facts = progress(status);
    write(title, facts.title);
    write(text, facts.text);
    write(hold, paused ? phrase("meeting.resume") : phrase("meeting.pause"));
  };
}

/**
 * Der Knopf „Meeting …“ oben und seine Liste.
 * @param {HTMLElement} press
 * @param {HTMLElement} list
 * @param {{replay: () => void, read: () => void, convene: (office: string) => Promise<{trouble: string | null}>, callOff: (office: string) => Promise<{trouble: string | null}>, value: object}} actions
 *   `value` geht an `worthPart`
 */
export function meetingList(press, list, { replay, read, convene, callOff, value }) {
  const next = create("p");
  const how = say(create("p", "", "note"), { text: "meeting.how" });
  /** Das Büro, dem die Liste gerade gilt. */
  let place = null;
  const said = create("p", "", "said");
  said.setAttribute("aria-live", "polite");
  const step = (node, work, done) => once(node, async () => {
    const to = place;
    const { trouble } = await work(to);
    if (to !== place) return;
    write(said, trouble ?? done());
    said.classList.toggle("trouble", Boolean(trouble));
  });
  const call = sayingButton("everyone.meeting", "choice", () => step(call, convene, () => phrase("everyone.meeting_called")));
  const off = sayingButton("meeting.call_off", "choice", () => step(off, callOff, () => ""));
  const tools = create("div", "", "row");
  tools.append(call, off);
  const last = create("h3");
  const again = sayingButton("meeting.again", "main-button", replay);
  const still = say(create("p", "", "note"), { text: "meeting.still" });
  const row = create("div", "", "row");
  row.append(again, sayingButton("meeting.read", "choice", read));
  const worth = worthPart(value);
  list.replaceChildren(say(create("h2"), { text: "meeting.title" }), next, how, tools, said, last, worth.cost, still, row, worth.about);
  let latest = null;
  list.addEventListener("toggle", () => latest && worth.show(latest, list.matches(":popover-open")));
  return (office, moving) => {
    const facts = invitation(office);
    press.hidden = !facts;
    if (!facts) return;
    latest = office;
    worth.show(office, list.matches(":popover-open"));
    if (place !== office.id) write(said, "");
    place = office.id;
    write(press, facts.label);
    press.classList.toggle("due", facts.due);
    write(next, facts.running ?? facts.next);
    call.hidden = !facts.callable;
    off.hidden = !facts.running;
    tools.hidden = call.hidden && off.hidden;
    write(last, facts.last ?? phrase("meeting.none_here"));
    row.hidden = !facts.last;
    again.hidden = !facts.playable || !moving;
    still.hidden = !facts.playable || moving;
  };
}

/**
 * Das letzte Meeting als Text, groß über dem Raum.
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {{pick: (person: string) => void, close: () => void}} actions
 */
export function minutesView(panel, { pick, close }) {
  const heading = create("h2");
  heading.id = `${panel.id}-title`;
  const where = create("p", "", "where");
  const stale = create("p", "", "stale");
  const head = create("div", "", "title");
  head.append(heading, where, stale);
  const nothing = say(create("p", "", "nothing"), { text: "meeting.none" });
  const decision = create("div", "", "decision");
  decision.append(say(create("h3"), { text: "meeting.from_now" }), create("p"));
  const proposal = create("div", "", "decision proposal");
  const decides = create("p", "", "note");
  proposal.append(say(create("h3"), { text: "meeting.proposed" }), create("p"), decides);
  const conflicts = create("section");
  conflicts.append(say(create("h3"), { text: "meeting.conflicts" }), create("p"));
  const speeches = create("ol");
  say(speeches, { label: "meeting.speeches" });
  const body = create("div", "", "body");
  body.tabIndex = 0;
  body.setAttribute("role", "group");
  body.setAttribute("aria-labelledby", heading.id);
  body.append(decision, proposal, speeches, conflicts);
  const shut = sayingButton({ label: "meeting.close", title: "view.close_hint" }, "shut", close);
  panel.replaceChildren(head, nothing, body, shut);

  const fill = (part, text) => {
    write(part.children[1], text);
    part.hidden = !text;
  };
  const speechOf = () => {
    const row = create("li");
    const top = create("p", "", "top");
    top.append(button("", "author", () => pick(row.dataset.who)), create("span", "", "author"), create("span", "", "kind"));
    row.append(top, create("p", "", "text"));
    return row;
  };
  return {
    show(state, { office }) {
      const facts = minutes(office, state.fuer_dich);
      write(heading, facts?.title ?? phrase("meeting.title"));
      write(where, office?.name ?? "");
      write(stale, staleness(state, "Team"));
      nothing.hidden = Boolean(facts);
      body.hidden = !facts;
      if (!facts) return;
      fill(decision, facts.decision);
      fill(proposal, facts.proposal);
      write(decides, facts.decides);
      fill(conflicts, facts.conflicts);
      keyed(speeches, facts.speeches, speechOf, (row, { role, person, kind, text, silent }) => {
        const [top, said] = row.children;
        const [press, plain, what] = top.children;
        const found = office.personen.find(({ id }) => id === person);
        row.dataset.who = found?.id ?? "";
        row.style.setProperty("--role", found ? look(found).desk : roleColour(role, office));
        write(press, found ? role : "");
        press.title = found ? phrase("card.open_of", { name: found.name }) : "";
        write(plain, found ? "" : role);
        write(what, kind);
        write(said, text);
        row.classList.toggle("silent", silent);
      });
    },
    focus: () => panel.focus({ preventScroll: true }),
  };
}
