// Aufträge eines Büros über den Spalten des Boards (Spec 2): mehrere Wünsche in einen Text schreiben und sehen, was daraus wurde.

import { awayLine, commissionsOf, sentLine } from "../commissions.mjs";
import { button, create, keyed, once, say, sayingButton, write } from "../dom.mjs";
import { text } from "../texts.mjs";

/**
 * @param {ReturnType<import("../actions.mjs").boardOf>} board
 * @param {object} actions
 * @param {(number: number) => void} actions.open zeigt eine Karte
 * @param {(question: object) => void} actions.ask bringt eine offene Frage ins Bild
 * @param {(office: string) => Promise<void>} actions.refresh holt das Board dieses Büros neu
 */
export function commissionsPart(board, { open, ask, refresh }) {
  const root = say(create("section", "", "commissions"), { label: "commissions.title" });
  let office = null;
  let rows = [];
  /** Was der Nutzer angefangen hat, je Büro: Es ist noch da, wenn er zwischendurch etwas anderes ansieht. */
  const drafts = new Map();
  /** Was sich zurücknehmen lässt. */
  let away = null;

  const form = create("form", "", "commission-form");
  form.hidden = true;
  const field = create("textarea");
  Object.assign(field, { rows: 5, maxLength: 8_000 });
  const label = create("label");
  label.append(say(create("span"), { text: "commissions.field" }), field);
  say(field, { example: "commissions.example" });
  const send = say(create("button", "", "main-button"), { text: "commissions.send" });
  const buttons = create("div", "", "row");
  buttons.append(send, sayingButton("kanban.cancel", "quiet-button", () => shut()));
  form.append(label, buttons);

  const said = create("p", "", "said");
  said.setAttribute("role", "status");
  const undo = sayingButton("commissions.undo", "quiet-button", () => putBack());
  undo.hidden = true;
  const news = create("div", "", "news");
  news.append(said, undo);
  const list = say(create("ul", "", "commission-list"), { label: "commissions.title" });
  root.append(form, news, list);

  const start = sayingButton({ text: "commissions.write", title: "commissions.write_hint" }, "choice", () => {
    form.hidden = false;
    settle();
    field.focus();
  });

  function tell(words, trouble = false) {
    write(said, words);
    said.classList.toggle("trouble", trouble);
    settle();
  }

  /** Ohne Inhalt nimmt der Streifen keinen Platz. */
  function settle() {
    undo.hidden = !away;
    news.hidden = !said.textContent;
    list.hidden = !rows.length;
    root.hidden = form.hidden && news.hidden && list.hidden;
  }

  function shut() {
    form.hidden = true;
    settle();
    start.focus();
  }

  field.addEventListener("input", () => drafts.set(office, field.value));
  form.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      // Nur das Feld geht zu, nicht das Board. Der Text bleibt.
      event.preventDefault();
      shut();
    } else if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const [place, words] = [office, field.value];
    if (!words.trim()) return field.focus();
    return once(send, async () => {
      const { answer, trouble } = await board.commission(place, words);
      if (!trouble) {
        // Schreibt der Nutzer schon weiter, bleibt es stehen.
        if (drafts.get(place) === words) drafts.delete(place);
        await refresh(place);
      }
      if (place !== office) return;
      if (trouble) return tell(trouble, true);
      away = null;
      tell(sentLine(answer.auftrag, answer.leitung), answer.leitung === "nicht_erreicht");
      if (drafts.has(place)) return;
      field.value = "";
      shut();
    });
  });

  function putAway(press, number) {
    const place = office;
    return once(press, async () => {
      const { answer, trouble } = await board.putAway(place, number, true);
      await refresh(place);
      if (place !== office) return;
      away = trouble ? null : number;
      tell(trouble ?? awayLine(answer.auftrag, answer.leitung), Boolean(trouble));
      if (!trouble) undo.focus();
    });
  }

  function putBack() {
    const [place, number] = [office, away];
    return once(undo, async () => {
      const { trouble } = await board.putAway(place, number, false);
      await refresh(place);
      if (place !== office) return;
      if (!trouble) away = null;
      tell(trouble ?? "", Boolean(trouble));
      if (!trouble) list.querySelector(`[data-key="${number}"] summary`)?.focus();
    });
  }

  const link = (pressed) => button("", "link", pressed);

  function makeRow({ id }) {
    const item = create("li");
    const more = create("details");
    const head = create("summary");
    head.append(create("strong"), create("span", "", "gist"), create("span", "", "progress"));
    const body = create("div", "", "unfolded");
    const press = button("", "quiet-button", () => putAway(press, Number(id)));
    body.append(create("p", "", "wish"), create("ul", "", "from-it"), create("p", "", "wish"), press);
    more.append(head, body);
    item.append(more, create("div", "", "waits"));
    return item;
  }

  function makeCard({ number }) {
    const item = create("li");
    item.append(link(() => open(number)), create("span", "", "quiet"));
    return item;
  }

  function makeWait({ number }) {
    const item = create("span", "", "wait");
    // Welche Frage es ist, steht erst beim Klick fest: Bis dahin kann sie beantwortet sein.
    const show = link(() => {
      const wait = rows.flatMap(({ waits }) => waits).find((each) => each.number === number);
      if (wait?.question) ask(wait.question);
      else if (wait) open(number);
    });
    const go = button("", "quiet-button", () => approve(go, number));
    item.append(show, go);
    return item;
  }

  function drawWait(item, { number, question, words }) {
    const [show, go] = item.children;
    write(show, words);
    go.hidden = Boolean(question);
    write(go, text("commissions.approve"));
    [go.title, go.ariaLabel] = [text("commissions.approve_hint", { number: String(number) }), `${text("commissions.approve")}: ${words}`];
  }

  /** „Machen“, wie beim Durchgehen der Ideen: Die Leitung erfährt davon. */
  function approve(press, number) {
    const place = office;
    return once(press, async () => {
      const { answer, trouble } = await board.decide(place, number, "machen", "");
      await refresh(place);
      if (place !== office) return;
      away = null;
      const said = text("commissions.approved", { number: String(number) });
      const missed = answer?.leitung === "nicht_erreicht";
      tell(trouble ?? (missed ? `${said} ${text("ideas.lead_not_reached")}` : said), Boolean(trouble) || missed);
      if (!trouble) start.focus();
    });
  }

  function drawRow(item, row) {
    const [more, waits] = item.children;
    const [head, body] = more.children;
    item.dataset.kind = row.kind;
    write(head.children[0], text("commissions.name", { number: String(row.number) }));
    write(head.children[1], row.title);
    write(head.children[2], row.state);
    write(body.children[0], row.words);
    keyed(body.children[1], row.cards, makeCard, (node, card) => {
      node.classList.toggle("done", card.done);
      write(node.children[0], text("queue.card", { number: String(card.number), title: card.title }));
      write(node.children[1], card.column);
    });
    write(body.children[2], row.report);
    body.children[2].hidden = !row.report;
    write(body.children[3], row.putAway ? text(row.putAway) : "");
    body.children[3].hidden = !row.putAway;
    waits.hidden = !row.waits.length;
    // Die Aufschrift steht vor den Verweisen und gehört nicht zu ihnen.
    waits.dataset.words = text("commissions.waits_for_you");
    keyed(waits, row.waits, makeWait, drawWait);
  }

  return {
    root,
    /** Der Knopf, der das Feld öffnet; er steht in der Zeile für neue Karten. */
    start,
    /** @param {object} place Büro aus dem Stand, mit `kanban` */
    show(place) {
      if (place.id !== office) {
        office = place.id;
        [away, form.hidden] = [null, true];
        write(said, "");
        field.value = drafts.get(office) ?? "";
      }
      rows = commissionsOf(place.kanban);
      keyed(list, rows, makeRow, drawRow);
      settle();
    },
  };
}
