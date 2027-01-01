// Solange kein Büro zu sehen ist: ein leerer Raum und der Weg zum ersten Ordner. Beim allerersten Start steht dabei, was noch fehlt.

import { create, say, translate, write } from "../dom.mjs";
import { SIGN } from "../room/floorplan.mjs";
import { Room } from "../room/room.mjs";
import { hang, letter, lettering, shrink } from "../room/wall.mjs";
import { text as phrase } from "../texts.mjs";

const NOBODY = { id: "leer", name: "", ordner: "", gefunden: true, wandfarbe: "salbei", personen: [], rollen: [], renderplatz: false, team: null, godot: [] };

/**
 * @param {HTMLElement} root
 * @param {{root: HTMLElement, refresh: (now: string) => Promise<number>}} opening
 * @param {object} beginning
 * @param {() => Promise<object | null>} beginning.look ob es der erste Start ist und was dafür da ist; `null`, wenn niemand antwortet
 * @param {(again: () => Promise<boolean>) => {root: HTMLElement, reads: HTMLElement, show: (found: object) => void}} beginning.part
 */
export function welcomePage(root, opening, beginning) {
  const picture = create("div", "", "empty-room");
  picture.setAttribute("aria-hidden", "true");
  const canvas = create("canvas");
  const sign = lettering("p", "", "sign");
  picture.append(canvas, sign);
  const words = create("div", "", "invitation");
  const [title, text] = [create("h2"), create("p")];
  const first = beginning.part(() => look());
  const folders = say(create("h3", "", "folder-step"), { text: "first.folder" });
  const none = say(create("p", "", "no-project"), { text: "first.no_project" });
  words.append(title, text, first.root, folders, opening.root, none);
  const room = new Room(canvas);
  let theme = "light";
  let pending = 0;
  /** Was zum ersten Start zu sagen ist; `null`: Es ist keiner, oder noch hat niemand geantwortet. */
  let found = null;
  /** Auf die letzte Frage kam keine Antwort. Dann gilt, was vorher galt, und sie fragt wieder. */
  let unanswered = false;
  let asked = 0;

  function render(time) {
    pending = 0;
    const size = [picture.clientWidth, picture.clientHeight];
    if (root.hidden || !size[0] || !size[1]) return;
    room.show(NOBODY, "");
    const { scene } = room.draw(time, { size, margin: { top: 12, right: 12, bottom: 12, left: 12 }, theme, moving: false });
    sign.style.setProperty("--scale", scene.view.scale);
    hang(sign, scene.view, SIGN);
    shrink(sign);
  }
  const later = () => {
    pending ||= requestAnimationFrame(render);
  };
  new ResizeObserver(later).observe(picture);
  document.fonts.addEventListener("loadingdone", later);

  /** @returns {Promise<boolean>} ob jemand geantwortet hat */
  async function look() {
    const question = ++asked;
    unanswered = false;
    const answer = await beginning.look();
    if (question !== asked || root.hidden) return answer !== null;
    unanswered = answer === null;
    if (answer) found = answer.offen ? answer : null;
    arrange();
    words.hidden = false;
    return !unanswered;
  }

  function arrange() {
    const begins = found !== null && !opening.root.hidden;
    root.classList.toggle("first", begins);
    for (const part of [first.root, first.reads, folders]) part.hidden = !begins;
    none.hidden = !begins || suggested > 0;
    if (begins) first.show(found);
  }

  let suggested = 1;
  async function suggest(now) {
    suggested = await opening.refresh(now);
    // Inzwischen kann ein Büro offen sein. Dann blendete der erste Start dessen Leisten aus.
    if (!root.hidden) arrange();
  }

  // Wer eben im Terminal war, hat dort vielleicht getan, was noch fehlte.
  addEventListener("focus", () => {
    if (!root.hidden && found) look();
  });

  return {
    /** @param {{trouble: string | null}} why aus `emptiness` @param {string} now `zeit` aus dem Stand */
    show({ trouble }, now) {
      letter(sign, phrase("welcome.sign"));
      if (root.hidden) {
        root.hidden = false;
        root.replaceChildren(picture, first.reads, words);
        translate(root); // Beim Umschalten der Sprache stand es nicht auf der Seite.
        // Bis feststeht, ob es der erste Start ist: Sonst spränge die Seite.
        words.hidden = true;
        found = null;
        look();
        suggest(now);
        later();
      } else if (unanswered) look();
      write(title, trouble ? phrase("welcome.unreadable") : phrase("welcome.title"));
      write(text, trouble ? phrase("welcome.back", { trouble }) : phrase("welcome.what"));
      opening.root.hidden = Boolean(trouble);
      arrange();
    },
    hide() {
      root.hidden = true;
      root.classList.remove("first");
      root.replaceChildren();
    },
    setTheme(name) {
      theme = name;
      later();
    },
  };
}
