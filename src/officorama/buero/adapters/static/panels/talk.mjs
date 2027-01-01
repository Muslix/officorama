// Das Gespräch in der Karte (Spec 2): was der Nutzer und die Sitzung einander geschrieben haben, das Neueste unten.
// Texte stammen aus Protokollen, sind also nie HTML: Elemente entstehen nur aus den Bausteinen von `markdown.mjs`.

import { moment } from "../amounts.mjs";
import { button, create, keyed, once, refill, say, write } from "../dom.mjs";
import { needOf, stepsOf, Talk } from "../talk.mjs";
import { language, text } from "../texts.mjs";
import { drawn } from "./prose.mjs";

/** So oft fragt eine offene Karte nach Neuem, in Millisekunden. */
const PACE = 1000;
/** So nah am oberen Rand kommt schon das Ältere, in Punkten. */
const AHEAD = 300;
/** So viele Seiten ohne neuen Text holt sie von selbst hintereinander. Danach entscheidet der Nutzer. */
const PATIENCE = 3;
/** Weniger als das unter dem Bild heißt: Er liest am Ende. */
const NEARLY = 24;

/**
 * @param {object} actions
 * @param {(person: string, place: {vor?: string, nach?: string}) => Promise<{page: object | null, trouble: string | null}>} actions.load eine Seite
 * @param {(person: object) => void} actions.saw das Ende mit ihrer letzten Antwort ist zu sehen
 * @param {() => void} actions.toFront holt ihr Fenster
 * @param {() => void} actions.resize der Nutzer will es groß oder wieder klein
 */
export function talkPart({ load, saw, toFront, resize }) {
  let person = null;
  let now = "";
  /** Je Person ein eigenes: Eine späte Antwort landet nie im Gespräch einer anderen. */
  let open = begin();
  let sticks = true;
  let endShows = false;
  /** Tag und Sprache, zu denen die Zeiten und Namen dastehen. */
  let written = "";

  const root = create("section", "", "talk");
  const title = say(create("h3"), { text: "talk.title" });
  title.id = "talk-title";
  const size = button("", "quiet-button", resize);
  const head = create("div", "", "talk-head");
  const roller = create("div", "", "roller");
  Object.assign(roller, { tabIndex: 0, role: "region" });
  roller.setAttribute("aria-labelledby", title.id);
  const earlier = say(button("", "quiet-button", () => once(earlier, () => precede(PATIENCE))), { text: "talk.earlier" });
  const parts = create("div", "", "parts");
  const nothing = say(create("p", "", "quiet"), { text: "talk.nothing" });
  const end = create("i", "", "end");
  roller.append(earlier, parts, nothing, end);
  const newest = say(button("", "quiet-button", () => {
    sticks = true;
    hold(() => {});
    roller.focus({ preventScroll: true });
  }), { text: "talk.newest" });
  head.append(title, newest, size);
  const trouble = create("p", "", "trouble");
  trouble.setAttribute("role", "status");
  const need = create("div", "", "need");
  const wanted = create("p");
  need.append(wanted, say(button("", "choice", () => toFront()), { text: "talk.to_window" }));
  root.append(head, need, roller, trouble);
  setLarge(false);

  function begin() {
    return { talk: new Talk(), busy: false, wanted: false };
  }

  function setLarge(on) {
    say(size, on ? { text: "talk.smaller", title: "talk.smaller_hint" } : { text: "talk.larger", title: "talk.larger_hint" });
  }

  /** Ändert etwas, ohne dass der Nutzer seine Stelle verliert. Liest er am Ende, bleibt er am Ende. */
  function hold(change) {
    const edge = roller.getBoundingClientRect().top;
    const place = (node) => node.getBoundingClientRect().top - roller.getBoundingClientRect().top;
    // Mehr als eines: Schritte ganz oben gehen in einer anderen Zeile auf, wenn davor noch welche kommen.
    const read = sticks ? [] : [...parts.children].filter((node) => node.getBoundingClientRect().bottom > edge).map((node) => [node, place(node)]);
    change();
    const [kept, before] = read.find(([node]) => node.isConnected) ?? [];
    if (kept) roller.scrollTop += place(kept) - before;
    else if (sticks) roller.scrollTop = roller.scrollHeight;
    // Was seitlich rollt, muss auch ohne Maus rollen.
    for (const table of parts.querySelectorAll(".table")) {
      if (table.scrollWidth > table.clientWidth) table.tabIndex = 0;
      else table.removeAttribute("tabindex");
    }
    newest.hidden = sticks;
  }

  function draw() {
    const { talk } = open;
    const rows = talk.rows;
    written = [language(), now.slice(0, 10)].join();
    hold(() => {
      keyed(parts, rows, make, update);
      earlier.hidden = talk.older === null;
      nothing.hidden = talk.newer === null || rows.length > 0 || talk.older !== null;
    });
  }

  function update(node, part) {
    if (part.art === "schritte") return write(node, stepsOf(part));
    if (part.art === "abgebrochen") return write(node, text("talk.interrupted"));
    if (part.art === "neubeginn") return write(node, text("talk.afresh"));
    const [who, at] = node.firstChild.children;
    write(who, SPEAKERS[part.art]?.() ?? person.name);
    who.classList.toggle("unsaid", part.follows);
    write(at, moment(part.zeit, now));
    if (part.art === "du" && part.anzahl) write(node.lastChild, text("talk.enclosures", { count: part.anzahl }));
  }

  /** Fragt den Server und trägt ein, was kommt. @returns {Promise<boolean>} ob es ging und noch jemand zusieht */
  async function ask(place, take) {
    const mine = open;
    if (mine.busy) return false;
    mine.busy = true;
    const { page, trouble: why } = await load(person.id, place);
    mine.busy = false;
    if (open !== mine) return false;
    write(trouble, why ?? "");
    if (!page) return false;
    take(page);
    return true;
  }

  async function follow() {
    // Nach „Büro schließen“ ist die Karte weg, und niemand antwortet mehr.
    if (!person || document.hidden || !root.checkVisibility()) return;
    const mine = open;
    const { talk } = mine;
    const first = talk.newer === null;
    const done = await ask(first ? {} : { nach: talk.newer }, (page) => {
      talk.follow(page);
      if (first || page.von_vorn || page.teile.length) draw();
    });
    if (done) notice();
    if (open === mine && ((done && first) || mine.wanted)) precede(PATIENCE);
  }

  /** Holt Älteres, bis über dem Bild wieder etwas steht. */
  async function precede(patience) {
    const mine = open;
    const { talk } = mine;
    const { older } = talk;
    if (older === null || !person) return;
    // Läuft gerade die Frage nach Neuem, ist das Ältere gleich danach dran.
    mine.wanted = mine.busy;
    if (mine.busy) return;
    let empty = false;
    const done = await ask({ vor: older }, (page) => {
      empty = !page.teile.some(({ art }) => art !== "schritte");
      talk.precede(page, older);
      draw();
    });
    mine.wanted = false;
    const left = empty ? patience - 1 : PATIENCE;
    if (done && left && roller.scrollTop < AHEAD) await precede(left);
  }

  /** Ihre letzte Antwort ist gelesen, wenn sie dasteht und das Ende des Gesprächs zu sehen ist. */
  function notice() {
    const { geantwortet: answered } = person ?? {};
    if (!answered || !watching()) return;
    const last = open.talk.rows.findLast(({ art }) => art === "sitzung");
    if (last && Date.parse(last.zeit) >= Date.parse(answered)) saw(person);
  }

  const watching = () => Boolean(person) && endShows && !document.hidden;

  roller.addEventListener("scroll", () => {
    sticks = roller.scrollHeight - roller.scrollTop - roller.clientHeight < NEARLY;
    newest.hidden = sticks;
    if (roller.scrollTop < AHEAD) precede(PATIENCE);
  }, { passive: true });
  new ResizeObserver(() => sticks && hold(() => {})).observe(roller);
  new IntersectionObserver(([entry]) => {
    endShows = entry.isIntersecting;
    notice();
  }).observe(end);
  document.addEventListener("visibilitychange", follow);
  setInterval(follow, PACE);

  return {
    root,
    /** @param {object} state der Stand @param {object} next wessen Karte offen ist */
    show(state, next) {
      const another = person?.id !== next.id;
      person = next;
      now = state.zeit;
      const what = needOf(state, next);
      need.hidden = what === null;
      write(wanted, what ?? "");
      if (another) {
        open = begin();
        sticks = true;
        write(trouble, "");
        draw();
        follow();
      } else if (written !== [language(), now.slice(0, 10)].join()) draw();
    },
    /** Die Karte ist zu. */
    leave() {
      person = null;
      open = begin();
    },
    /** Ändert die Größe der Karte, und die Stelle bleibt. */
    enlarge(on, change) {
      setLarge(on);
      hold(change);
    },
    /** Ob das Ende des Gesprächs gerade zu sehen ist. */
    watching,
    focus: () => roller.focus({ preventScroll: true }),
  };
}

/** Wer spricht. Sonst ist es die Sitzung, und sie heißt wie die Person. */
const SPEAKERS = { du: () => text("person.you") };

function make(part) {
  if (["schritte", "abgebrochen", "neubeginn"].includes(part.art)) return create("p", "", `part quiet ${part.art}`);
  const prose = ["du", "sitzung"].includes(part.art);
  const node = create("div", "", `part ${part.art}${prose ? " prose" : ""}`);
  const by = create("p", "", "by");
  by.append(create("span"), " ", create("span", "", "time"));
  if (prose) node.append(by, ...drawn(part.text, part.art === "du"));
  else node.append(by, create("p", part.text, "whole"));
  if (part.art === "du" && part.anzahl) node.append(create("p", "", "quiet"));
  return node;
}
