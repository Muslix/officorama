// Ideen durchgehen, groß über dem Raum (Spec 2): eine nach der anderen, mit „Machen“, „Später“ und „Nein“. Welche dran ist, sagt `ideas.mjs`.

import { moment } from "../amounts.mjs";
import { button, create, keyed, refill, say, write } from "../dom.mjs";
import { decisionOf, effortOf, outcomeOf, Round, saidAbout, undoneOf } from "../ideas.mjs";
import { calledOf, keyOf, nameOf } from "../kanban.mjs";
import { roleColour } from "../room/colours.mjs";
import { text } from "../texts.mjs";
import { frame } from "./boards.mjs";
import { named } from "../exhibits.mjs";
import { drawn } from "./prose.mjs";

/** Knopf mit seiner Taste. */
function keyButton(key, words, className, pressed) {
  const press = button("", className, pressed);
  press.append(say(create("span"), { text: words }), create("kbd", key));
  press.setAttribute("aria-keyshortcuts", key);
  return press;
}

/**
 * @param {HTMLElement} panel leeres Element über dem Raum
 * @param {object} actions
 * @param {ReturnType<import("../actions.mjs").boardOf>} actions.board
 * @param {(office: string) => Promise<void>} actions.refresh holt das Board dieses Büros neu
 * @param {() => void} actions.openBoard
 * @param {() => void} actions.close
 */
export function ideasView(panel, { board, refresh, openBoard, close, exhibits }) {
  const { head, body, show: frameShow } = frame(panel, () => text("ideas.title"), close);
  let state = null;
  let office = null;
  let round = new Round();
  /** Für welches Büro die Runde gilt. */
  let place = null;
  /** Die ganzen Karten vom Server, je mit der Änderung des Boards, zu der sie gehören. */
  const known = new Map();
  const asking = new Set();
  /** Was der Nutzer zu einer Idee geschrieben hat, je Karte. */
  const words = new Map();
  let shown = null;
  /** Die Runde, in der gerade eine Antwort aussteht. */
  let busy = null;

  const left = create("p", "", "left-over");
  head.append(left);
  const sheet = create("article", "", "idea");
  sheet.setAttribute("aria-labelledby", "idea-title");
  const from = create("p", "", "from");
  const title = create("h3");
  title.id = "idea-title";
  const facts = create("dl");
  const more = create("div", "", "prose");
  const reread = (place) => board.card(place, round.current(office)?.nummer);
  const media = exhibits.part(reread);
  const remarks = create("ul", "", "remarks");
  /** Je Satz dazu seine Kacheln. */
  const tiles = new WeakMap();
  const scroll = create("div", "", "sheet");
  scroll.append(from, title, facts, more, media.root, remarks);
  const field = create("textarea");
  Object.assign(field, { rows: 1, maxLength: 8_000 });
  const label = create("label");
  label.append(say(create("span"), { text: "ideas.sentence" }), field);
  const presses = create("div", "", "decide");
  const undoing = keyButton("Z", "ideas.undo", "quiet-button", () => undo());
  for (const [key, words, className, decision] of [["M", "ideas.do", "main-button", "machen"], ["S", "ideas.later", "choice", "spaeter"], ["N", "ideas.no", "choice", "nein"]]) {
    // Der zweite Klick eines Doppelklicks träfe schon die nächste Idee.
    presses.append(keyButton(key, words, className, ({ detail }) => detail < 2 && decide(decision)));
  }
  sheet.append(scroll, label, presses);

  const end = create("div", "", "the-end");
  const endWords = create("p", "", "nothing-left");
  const again = button("", "main-button", () => {
    round.withShelved();
    draw();
    focus();
  });
  const onward = say(button("", "choice", openBoard), { text: "ideas.to_board" });
  const ways = create("div", "", "row");
  ways.append(again, onward);
  end.append(endWords, ways);

  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const foot = create("div", "", "after");
  foot.append(said, undoing);
  const middle = create("div", "", "middle");
  middle.append(sheet, end, foot);
  body.append(middle);

  const focus = () => panel.focus({ preventScroll: true });
  const tell = (message, trouble = false) => {
    write(said, message);
    said.classList.toggle("trouble", trouble);
  };

  field.addEventListener("input", () => words.set(shown, field.value));
  panel.addEventListener("keydown", (event) => {
    if (event.target === field) {
      // `Esc` verlässt nur das Feld: Danach gelten die Tasten wieder.
      if (event.key !== "Escape") return;
      event.preventDefault();
      return focus();
    }
    const wish = decisionOf(event, false);
    if (!wish) return;
    event.preventDefault();
    if (wish === "zurueck") undo();
    else decide(wish);
  });

  /** Solange eine Antwort aussteht, zählt nichts Weiteres: Sonst träfe die nächste Taste eine Idee, die der Nutzer noch nicht gelesen hat. */
  async function alone(work) {
    if (busy) return;
    busy = round;
    try {
      await work();
    } finally {
      busy = null;
    }
  }

  function decide(decision) {
    const card = round.current(office);
    if (!card) return;
    const [here, mine, running] = [office.id, keyOf(office.id, card.nummer), round];
    return alone(async () => {
      const { answer, trouble } = await board.decide(here, card.nummer, decision, (words.get(mine) ?? "").trim());
      if (!trouble) {
        running.decided(card);
        words.delete(mine);
      }
      await refresh(here);
      if (round !== running) return;
      tell(trouble ?? outcomeOf(decision, card.titel, answer.leitung), Boolean(trouble));
      draw();
      focus();
    });
  }

  function undo() {
    const { last } = round;
    if (!last) return;
    const [here, running] = [office.id, round];
    return alone(async () => {
      const { answer, trouble } = await board.decide(here, last.number, last.before, "");
      await refresh(here);
      if (!trouble) running.undone();
      if (round !== running) return;
      tell(trouble ?? undoneOf(last.title, answer.leitung), Boolean(trouble));
      draw();
      focus();
    });
  }

  /** Holt die ganze Karte, wenn sie fehlt oder das Board sich seitdem geändert hat. */
  async function load({ nummer }) {
    const [here, change] = [office.id, office.kanban.aenderung];
    const id = keyOf(here, nummer);
    if (known.get(id)?.change === change || asking.has(id)) return;
    asking.add(id);
    const { answer } = await board.card(here, nummer);
    asking.delete(id);
    // Klappt es nicht, versucht es der nächste Stand wieder.
    if (!answer) return;
    known.set(id, { change, card: answer });
    if (state && !panel.hidden) redraw();
  }

  /** Was die Seite von selbst zeichnet. Steht eine Antwort aus, bleibt die Idee stehen: Die nächste zeigt erst, wer auch ihre Tasten annimmt. */
  function redraw() {
    if (busy !== round) draw();
  }

  function draw() {
    const card = round.current(office);
    const open = round.left(office);
    write(left, card ? text("ideas.left", { count: open.length }) : "");
    sheet.hidden = !card;
    end.hidden = Boolean(card) || !office?.kanban;
    undoing.hidden = !round.last;
    if (card) {
      drawIdea(card);
      // Die nächste gleich mit, damit sie beim Weiterblättern schon ganz da ist.
      for (const each of open.filter((one) => one !== card).slice(0, 1).concat(card)) load(each);
      return;
    }
    // Kommt die letzte zurück, zeigt das Feld wieder, was wirklich mitgeht.
    shown = null;
    const waiting = round.waiting(office);
    write(endWords, text(round.last ? "ideas.all_decided" : "ideas.none_new"));
    write(again, waiting ? text("ideas.look_again", { count: waiting }) : "");
    again.hidden = !waiting;
  }

  function drawIdea(listed) {
    const id = keyOf(office.id, listed.nummer);
    const card = known.get(id)?.card ?? null;
    if (shown !== id) {
      shown = id;
      scroll.scrollTop = 0;
      field.value = words.get(id) ?? "";
    }
    const author = card?.verlauf.find(({ was }) => was === "angelegt");
    write(title, listed.titel);
    write(from, author ? text("ideas.from", { number: calledOf(listed), who: nameOf(author.wer), time: moment(author.zeit, state.zeit) }) : text("kanban.card_number", { number: calledOf(listed) }));
    sheet.style.setProperty("--role", author?.wer.rolle ? roleColour(author.wer.rolle, office) : "var(--petrol)");
    refill(facts, card && [card.nutzen, card.aufwand, card.erster_schritt, card.medien], () => (card ? [
      ["ideas.benefit", card.nutzen], ["ideas.effort", effortOf(card.aufwand)], ["ideas.first_step", card.erster_schritt],
    ].filter(([, value]) => value).map(([key, value]) => {
      const pair = create("div");
      const words = create("dd", "", "prose");
      words.append(...drawn(named(value, card.medien)));
      pair.append(say(create("dt"), { text: key }), words);
      return pair;
    }) : []));
    refill(more, card && [card.beschreibung, card.fertig_wenn, card.medien], () => (card ? [
      ...drawn(named(card.beschreibung, card.medien)), ...(card.fertig_wenn ? [say(create("h4"), { text: "kanban.field_done_when" }), ...drawn(named(card.fertig_wenn, card.medien))] : []),
    ] : []));
    more.hidden = !more.childElementCount;
    media.show(office.id, card?.medien);
    const about = card ? saidAbout(card) : [];
    keyed(remarks, about.map((each, index) => ({ ...each, id: String(index) })), makeRemark, (row, { wer, words: remark, medien }) => {
      write(row.children[0], nameOf(wer));
      write(row.children[1], named(remark, medien));
      tiles.get(row).show(office.id, medien);
    });
    remarks.hidden = !remarks.childElementCount;
    field.placeholder = text("ideas.sentence_hint");
  }

  function makeRemark() {
    const row = create("li");
    const part = exhibits.part(reread);
    tiles.set(row, part);
    row.append(create("strong"), " ", create("span"), part.root);
    return row;
  }

  return {
    /** Beginnt von vorn: Wer die Ansicht neu öffnet, sieht zuerst wieder die neuen. */
    open() {
      place = null;
    },
    show(next, { office: here }) {
      [state, office] = [next, here];
      if (place !== (office?.id ?? null)) {
        place = office?.id ?? null;
        round = new Round();
        tell("");
      }
      const why = !office ? text("view.no_office") : office.kanban ? "" : text(office.board ? "ideas.loading" : "ideas.none_new");
      frameShow(state, office, why, { still: false, source: "Board" }); // kein Text: So heißt die Quelle in der Schnittstelle.
      redraw();
    },
    focus,
  };
}
