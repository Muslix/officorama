// Die Ansicht „Feierabend“ groß über dem Raum: vorher, wer Bescheid bekommt und mit welchen Worten, danach, wie weit jeder ist.
// Worte und Reihenfolge kommen aus `evening.mjs`. Dazu der Abschnitt „Nach Hause“ in der Karte.

import { beginEvening, chooseEvening, endEvening, sendHome, skipMeeting } from "../actions.mjs";
import { button, create, keyed, once, refill, say, sayingButton, write } from "../dom.mjs";
import { audience, bystanders, headline, homeFacts, isRunning, LEAST, meetingOffer, meetingProgress, MOST, prepared, progress, USUAL } from "../evening.mjs";
import { closing } from "../facts.mjs";
import { look } from "../room/colours.mjs";
import { clock } from "../sentences.mjs";
import { text } from "../texts.mjs";
import { frame } from "./boards.mjs";

/** Nach einem Knopfdruck zeigt spätestens der dritte Stand, was daraus wurde. */
const SOON = 3;

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {object} actions
 * @param {{fetch: typeof fetch, token: string}} actions.server
 * @param {() => void} actions.close
 * @param {(person: string) => void} actions.pick öffnet die Karte
 * @param {(words: string) => Promise<void>} actions.copy in die Zwischenablage
 * @param {() => void} actions.read öffnet den Tagesabschluss
 */
export function eveningView(panel, { server, close, pick, copy, read }) {
  const { body, show } = frame(panel, () => text("evening.title"), close);
  let [office, state] = [null, null];
  /** Wen der Nutzer abgewählt hat. */
  let off = new Set();
  /** Diese Felder hat der Nutzer geändert. Ein neuer Stand oder eine andere Zeit ändert daran nichts mehr. */
  let edited = new Set();

  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const before = beforeSheet();
  const after = afterSheet();
  body.append(before.root, after.root, said);

  function tell(words, good = false) {
    write(said, words);
    said.classList.toggle("trouble", Boolean(words) && !good);
  }

  async function submit(request) {
    const where = office.id;
    const { trouble } = await request(where);
    if (where !== office?.id) return false;
    tell(trouble ?? "");
    return !trouble;
  }

  function beforeSheet() {
    const root = create("div", "", "before");
    const left = create("div", "", "left");
    const rows = say(create("ul", "", "team-roles"), { label: "evening.who" });
    const foreign = create("div", "", "foreign");
    const strangers = create("ul", "", "team-roles");
    foreign.append(say(create("h3"), { text: "evening.foreign" }), say(create("p", "", "hint"), { text: "evening.foreign_hint" }), strangers);
    const who = create("div", "", "choosing");
    who.append(say(create("h3"), { text: "evening.who" }), rows, foreign);
    left.append(who);

    const right = create("form", "", "right");
    const minutes = Object.assign(create("input"), { type: "number", min: LEAST, max: MOST, step: 5, required: true, value: USUAL });
    const time = create("label", "", "minutes");
    time.append(say(create("span"), { text: "evening.minutes" }), minutes);
    const [home, homeLabel] = tickBox("evening.home", "evening.home_hint");
    const [meeting, meetingLabel, advice] = tickBox("evening.meeting", "evening.meeting_hint");
    // Bis der Nutzer selbst wählt, gilt der Vorschlag.
    meeting.addEventListener("change", () => edited.add("meeting"));
    const [all, lead] = [["all", "evening.to_all"], ["lead", "evening.to_lead"]].map(([kind, title]) => {
      const field = Object.assign(create("textarea"), { rows: 6, maxLength: 8000, required: true });
      field.addEventListener("input", () => edited.add(kind));
      const label = create("label", "", "wording");
      label.append(say(create("span"), { text: title }), field);
      return { field, label };
    });
    const go = create("button", "", "main-button");
    right.append(all.label, lead.label, time, meetingLabel, homeLabel, go);
    root.append(left, right);
    minutes.addEventListener("input", fill);
    right.addEventListener("submit", (event) => {
      event.preventDefault();
      const people = audience(office, off).reached.filter(({ ticked }) => ticked).map(({ id }) => id);
      once(go, async () => {
        const plan = { personen: people, text: all.field.value, text_leitung: lead.field.value, minuten: minutes.valueAsNumber, nach_hause: home.checked, meeting: !meetingLabel.hidden && meeting.checked };
        if (await submit((where) => beginEvening(server, where, plan))) panel.focus({ preventScroll: true });
      });
    });

    function fill() {
      const given = minutes.checkValidity() ? minutes.valueAsNumber : USUAL;
      const texts = prepared(office, given);
      for (const [kind, { field }] of [["all", all], ["lead", lead]]) if (!edited.has(kind) && field.value !== texts[kind]) field.value = texts[kind];
    }

    function tickBox(title, hint) {
      const box = Object.assign(create("input"), { type: "checkbox", checked: true });
      const [label, words, more] = [create("label", "", "home"), create("span"), create("small")];
      words.append(say(create("span"), { text: title }), more, say(create("small"), { text: hint }));
      label.append(box, words);
      return [box, label, more];
    }

    function make({ id }) {
      const row = create("li");
      const label = create("label");
      const tick = Object.assign(create("input"), { type: "checkbox" });
      tick.addEventListener("change", () => {
        if (tick.checked) off.delete(id);
        else off.add(id);
        render();
      });
      const about = create("span");
      about.append(create("strong"), create("span", "", "doing"));
      label.append(tick, about);
      row.append(label);
      return row;
    }

    function stranger() {
      const row = create("li");
      const press = say(button("", "quiet-button", () => once(press, take)), { text: "evening.copy" });
      row.append(create("strong"), press);
      return row;
    }

    async function take() {
      try {
        await copy(all.field.value);
        tell(text("evening.copied"), true);
      } catch {
        tell(text("crew.copy_failed"));
      }
    }

    return {
      root,
      reset() {
        minutes.value = USUAL;
        home.checked = true;
      },
      show() {
        const { reached, foreign: others } = audience(office, off);
        keyed(rows, reached, make, (row, { id, name, about, ticked }) => {
          const [tick, facts] = row.firstChild.children;
          tick.checked = ticked;
          write(facts.children[0], name);
          write(facts.children[1], about);
          paint(row, id);
        });
        rows.hidden = !reached.length;
        foreign.hidden = !others.length;
        keyed(strangers, others, stranger, (row, { id, name }) => {
          write(row.firstChild, name);
          row.lastChild.ariaLabel = text("evening.copy_for", { name });
          paint(row, id);
        });
        const offer = meetingOffer(office);
        meetingLabel.hidden = !offer;
        if (offer) {
          if (!edited.has("meeting")) meeting.checked = offer.hold;
          write(advice, offer.why);
        }
        const count = reached.filter(({ ticked }) => ticked).length;
        lead.label.hidden = !reached.some(({ ticked, leads }) => ticked && leads);
        go.disabled = !count;
        write(go, count ? text("evening.begin", { count }) : text("evening.begin_nobody"));
        fill();
      },
      focus: () => (go.disabled ? panel : go).focus({ preventScroll: true }),
    };
  }

  function afterSheet() {
    const root = create("div", "", "after right");
    const title = create("h3");
    title.setAttribute("aria-live", "polite");
    const light = create("div", "", "light");
    const rows = say(create("ul", "", "team-roles progress"), { label: "evening.progress" });
    const others = create("div", "", "others");
    const rest = create("ul", "", "team-roles");
    others.append(say(create("h3"), { text: "evening.others" }), rest);
    const scroll = create("div", "", "choosing");
    scroll.append(rows, others, light);
    const stop = button("", "choice", () => once(stop, () => submit((where) => endEvening(server, where))));
    const meeting = create("div", "", "meeting");
    const skip = sayingButton("evening.skip_meeting", "choice", () => once(skip, () => submit((where) => skipMeeting(server, where))));
    meeting.append(create("strong"), create("p"), skip);
    const row = create("div", "", "row");
    row.append(stop, sayingButton("evening.read_day", "choice", read));
    root.append(title, meeting, scroll, row);

    function make({ id }) {
      const row = create("li");
      const top = create("div", "", "top");
      top.append(button("", "quiet-button", () => pick(id)), create("span", "", "stage"));
      const missing = create("ul", "", "lacks");
      row.append(top, create("p", "", "why"), missing, create("div", "", "handles"));
      return row;
    }

    const act = (id, kind) => submit(() => (kind === "heim" ? sendHome(server, id) : chooseEvening(server, id, kind)));

    function other({ id }) {
      const row = create("li");
      row.append(button("", "quiet-button", () => pick(id)), create("span", "", "doing"));
      return row;
    }

    return {
      root,
      show() {
        write(title, headline(office));
        const held = meetingProgress(office);
        meeting.hidden = !held;
        write(meeting.children[0], held?.words ?? "");
        write(meeting.children[1], held?.why ?? "");
        skip.hidden = !held?.skippable;
        keyed(rows, progress(office, clock), make, (row, { id, name, stage, holds, words, why, missing, choices }) => {
          const [top, reason, list, handles] = row.children;
          row.className = [stage, holds && "holds"].filter(Boolean).join(" ");
          write(top.children[0], name);
          top.children[0].title = text("card.open_of", { name });
          write(top.children[1], words);
          write(reason, why);
          keyed(list, missing.map((each) => ({ id: each })), () => create("li"), (line, { id: each }) => write(line, each));
          keyed(handles, choices.map(({ kind, label }) => ({ id: kind, label })), ({ id: kind }) => {
            const press = button("", "choice", () => once(press, () => act(id, kind)));
            return press;
          }, (press, { label }) => {
            write(press, label);
            press.ariaLabel = `${name}: ${label}`;
          });
          paint(row, id);
        });
        const left = bystanders(office);
        others.hidden = !left.length;
        keyed(rest, left, other, (row, { id, name, about }) => {
          write(row.children[0], name);
          write(row.children[1], about);
          paint(row, id);
        });
        const { ready, text: answer, reasons } = closing(state);
        light.classList.toggle("ready", ready);
        // Was die Leute hier noch zu tun haben, steht schon bei ihnen.
        const elsewhere = state.feierabend.offen.flatMap(({ buero, person }, index) => (buero === office.id && person ? [] : [reasons[index]]));
        refill(light, { ready, answer, elsewhere }, () => [
          create("strong", answer),
          ...elsewhere.map(({ office: place, text: why }) => create("p", place ? `${place}: ${why}` : why)),
        ]);
        write(stop, office.feierabend.vorbei ? text("evening.finish") : text("evening.go_on"));
        stop.title = office.feierabend.vorbei ? "" : text("evening.go_on_hint");
      },
      focus: () => panel.focus({ preventScroll: true }),
    };
  }

  function paint(row, id) {
    const person = office.personen.find((each) => each.id === id);
    row.style.setProperty("--role", look(person).desk);
  }

  function render() {
    if (!office) return;
    const runs = isRunning(office);
    before.root.hidden = runs;
    after.root.hidden = !runs;
    if (runs) after.show();
    else before.show();
  }

  function forget() {
    [off, edited] = [new Set(), new Set()];
    before.reset();
    tell("");
  }

  return {
    open: forget,
    show(next, { office: place }) {
      if (place?.id !== office?.id) forget();
      [office, state] = [place, next];
      show(next, place, place ? "" : text("view.no_office"));
      render();
    },
    focus: () => (before.root.hidden ? after : before).focus(),
  };
}

/**
 * Der Abschnitt in der Karte: jemanden einzeln nach Hause schicken, auch ohne Feierabend.
 * @param {(person: string) => Promise<{trouble: string | null}>} actions.send
 * @param {() => void} actions.lost der Fokus verschwand mit dem Knopf
 */
export function homePart({ send, lost }) {
  let shown = null;
  /** Wie viele Stände nach dem Knopfdruck noch abzuwarten sind. */
  let pending = 0;
  const root = create("section", "", "homeward");
  const about = create("div");
  const go = sayingButton("evening.send_home", "choice", () => once(go, press));
  const said = create("p", "", "said");
  said.setAttribute("aria-live", "polite");
  root.append(about, go, said);

  function tell(words) {
    write(said, words);
    said.classList.toggle("trouble", Boolean(words));
  }

  async function press() {
    const person = shown;
    tell("");
    const { trouble } = await send(person);
    if (person !== shown) return;
    tell(trouble ?? "");
    if (!trouble) pending = SOON;
  }

  return {
    root,
    show(person) {
      if (person.id !== shown) this.leave();
      shown = person.id;
      const facts = homeFacts(person);
      pending = Math.max(0, pending - 1);
      const inside = root.contains(document.activeElement);
      root.hidden = !facts;
      if (facts) {
        refill(about, facts, ({ lines, missing }) => {
          const list = create("ul", "", "lacking");
          list.append(...missing.map((each) => create("li", each)));
          return [create("h3", text("evening.card_title")), ...lines.map((each) => create("p", each)), ...(missing.length ? [list] : [])];
        });
      }
      go.hidden = !facts?.button || pending > 0;
      if (inside && !(root.contains(document.activeElement) && document.activeElement.offsetParent)) lost();
    },
    /** Eine andere Karte ist offen oder gar keine. */
    leave() {
      [shown, pending] = [null, 0];
      tell("");
    },
  };
}
