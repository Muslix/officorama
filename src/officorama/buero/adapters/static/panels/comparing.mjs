// Vorher und nachher: eine andere Fassung neben dem, was gerade groß zu sehen ist, oder mit einem Schieber darüber. Die jetzige zeigt weiter `viewer.mjs`.

import { earlierFile, earlierSprite, mediaVersions } from "../actions.mjs";
import { boxOf, choices, cut, keyOf, MODES, newer, slid } from "../comparing.mjs";
import { button, create, refill, say, sayingButton, write } from "../dom.mjs";
import { alongside, mayMove } from "../film.mjs";
import { dimensions, isVideo, PIXELS_FROM } from "../media.mjs";
import { usable } from "../sprites.mjs";
import { text } from "../texts.mjs";
import { pictureReel, videoReel } from "./reel.mjs";
import { switchOf } from "./switch.mjs";

const MODE_NAMES = { neben: "comparing.side_by_side", schieber: "comparing.slider" };
/** Wer schnell weiterblättert, fragt nicht für jeden Eintrag, in Millisekunden. */
const SOON = 250;

/**
 * @param {object} world
 * @param {{fetch: typeof fetch}} world.server
 * @param {ReturnType<import("./player.mjs").player>} world.play malt auch die andere Fassung eines Sprites
 * @param {() => import("./reel.mjs").Reel | null} world.reel der Film, der gerade groß zu sehen ist
 * @param {() => void} world.focus
 */
export function comparingPart({ server, play, reel, focus }) {
  let [office, entry, file, now] = [null, null, null, ""];
  /** @type {import("../comparing.mjs").Version[]} */
  let versions = [];
  let [asked, timer, turn] = ["", 0, 0];
  let [on, chosen, mode, percent] = [false, "", MODES[0], 50];
  /** Was die andere Fassung zeigt, wie groß sie ist, und ihr Film, wenn es einer ist. */
  let [node, size, own] = [null, null, null];
  /** Wie die jetzige gerade liegt. */
  let lies = null;

  const pane = create("div", "", "lying other");
  const [then, today] = [create("span", "", "which"), say(create("span", "", "which"), { text: "comparing.now" })];
  today.hidden = true;
  const lacks = create("p", "", "lacks");
  pane.role = "group";
  pane.append(then, lacks);
  const divider = create("div", "", "divider");
  divider.append(create("span"));
  const fields = create("div", "", "fields");

  const image = Object.assign(create("img"), { draggable: false });
  image.addEventListener("load", () => image.hasAttribute("src") && place(image, [image.naturalWidth || 300, image.naturalHeight || 300]));
  image.addEventListener("error", () => image.hasAttribute("src") && miss());
  const reels = { film: videoReel(() => follow()), picture: pictureReel(server.fetch, () => {}) };
  reels.film.setQuiet(true);

  const toggle = sayingButton("comparing.compare", "choice", () => (on ? stop() : start()));
  const which = say(create("select"), { label: "comparing.version" });
  which.addEventListener("change", () => {
    chosen = which.value;
    render();
    load();
  });
  const modes = switchOf("comparing-mode", "comparing.how", MODES.map((each) => [each, MODE_NAMES[each]]), (value) => {
    mode = value;
    render();
  });
  modes.set(mode);
  const slider = say(Object.assign(create("input"), { type: "range", min: 0, max: 100 }), { label: "comparing.divider" });
  slider.addEventListener("input", () => slide(Number(slider.value)));
  const hint = create("p", "", "hint");
  const look = button("", "quiet-button", () => {
    chosen = keyOf(versions.find(({ branch }) => branch));
    start();
  });
  say(look, { text: "comparing.look" });
  const said = create("p", "", "hint");
  said.setAttribute("role", "status");
  const root = create("div", "", "comparing");
  root.append(toggle, hint, look, which, modes.root, slider, said);
  root.hidden = true;
  toggle.addEventListener("click", ({ detail }) => detail && focus());

  divider.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    event.preventDefault();
    divider.setPointerCapture(event.pointerId);
  });
  divider.addEventListener("pointermove", (event) => divider.hasPointerCapture(event.pointerId) && slide(slid(event.clientX, fields.getBoundingClientRect())));

  const version = () => versions.find((each) => keyOf(each) === chosen) ?? null;

  function start() {
    on = true;
    if (!version()) chosen = keyOf(versions[0]);
    render();
    load();
  }

  function stop() {
    if (!on) return false;
    on = false;
    drop();
    render();
    return true;
  }

  function slide(next) {
    percent = next;
    render();
  }

  /** Gibt die andere Fassung her. */
  function drop() {
    turn += 1;
    image.removeAttribute("src");
    for (const each of Object.values(reels)) each.leave();
    play.compare(null);
    node?.remove();
    [node, size, own] = [null, null, null];
    pane.classList.remove("ready");
    write(lacks, "");
    write(said, "");
  }

  function miss(words = text("comparing.not_shown")) {
    write(lacks, words);
    lacks.hidden = false;
  }

  function place(next, itsSize) {
    if (node !== next) node?.remove();
    [node, size] = [next, itsSize];
    node.ariaLabel = pane.ariaLabel;
    pane.prepend(node);
    write(lacks, "");
    pane.classList.add("ready");
    settle();
  }

  async function load() {
    drop();
    image.alt = pane.ariaLabel = `${entry.name}, ${then.textContent}`;
    const mine = turn;
    const wanted = version();
    const from = office.id;
    const where = (each) => earlierFile(from, wanted.id, each);
    if (!file) {
      const { answer, trouble } = await earlierSprite(server, from, entry.id, wanted.id);
      if (mine !== turn) return;
      if (!answer || !usable(answer).length) return miss(trouble ?? answer.grund ?? undefined);
      return play.compare(answer, where, (works) => {
        if (mine !== turn) return;
        if (works) place(play.otherCanvas, null);
        else miss();
      });
    }
    const film = isVideo(file);
    if (film || mayMove(file, entry)) {
      const next = film ? reels.film : reels.picture;
      const works = await next.load(where(wanted.datei));
      if (mine !== turn) return;
      if (works) {
        own = next;
        place(own.node, own.size);
        return follow();
      }
      if (film) return miss();
    }
    image.src = where(wanted.datei);
  }

  /** Legt sie genauso hin wie die jetzige. */
  function settle() {
    if (!on || !node || !lies) return;
    const { size: mine, place: { scale, x, y } } = lies;
    const [width, height] = size ? boxOf(size, mine) : mine;
    const [wide, high] = [pane.clientWidth, pane.clientHeight];
    Object.assign(node.style, { width: `${width * scale}px`, height: `${height * scale}px`, translate: `${(wide - width * scale) / 2 + x}px ${(high - height * scale) / 2 + y}px` });
    pane.classList.toggle("pixels", scale >= PIXELS_FROM);
    const differs = size && String(size) !== String(mine);
    write(said, differs ? text("comparing.sizes", { before: dimensions(...size), after: dimensions(...mine) }) : size || play.alike() ? "" : text("comparing.no_movement"));
  }

  /** Der Film von früher zeigt dieselbe Stelle wie der jetzige. */
  function follow() {
    const main = reel();
    if (!own || !main) return;
    if (!main.timed) return void (own.at !== Math.min(main.at, own.length) && own.seek(main.at));
    const { playing, seek } = alongside(main, own);
    if (own.speed !== main.speed) own.setSpeed(main.speed);
    if (own.playing !== playing) own.toggle(playing);
    // Springt er gerade, meldet er sich danach selbst.
    if (seek !== null && !own.node.seeking) own.seek(seek);
  }

  function render() {
    root.hidden = !versions.length;
    toggle.setAttribute("aria-pressed", String(on));
    write(hint, on ? "" : newer(versions));
    hint.hidden = look.hidden = !hint.textContent;
    which.hidden = modes.root.hidden = said.hidden = !on;
    const over = on && mode === "schieber";
    slider.hidden = !over;
    // Die zweite Fläche hängt nur in der Seite, solange verglichen wird.
    if (!on) pane.remove();
    else if (!pane.isConnected) fields.prepend(pane);
    if (over) fields.append(divider);
    else divider.remove();
    slider.value = percent;
    today.hidden = !on;
    const later = Boolean(version()?.branch);
    fields.classList.toggle("over", over);
    fields.classList.toggle("later", on && later);
    write(then, text(later ? "comparing.in_the_branch" : "comparing.before"));
    pane.style.clipPath = over ? cut(percent, later) : "";
    divider.style.left = `${percent}%`;
    if (versions.length) {
      refill(which, choices(versions, office, now), (groups) => groups.map(({ name, rows }) => {
        const group = Object.assign(create("optgroup"), { label: name });
        group.append(...rows.map(({ id, words }) => Object.assign(create("option", words), { value: id })));
        return group;
      }));
      which.value = chosen;
      which.title = which.selectedOptions[0]?.label ?? "";
    }
    settle();
  }

  async function ask(mine) {
    const { answer } = await mediaVersions(server, office.id, entry.id, file?.id ?? null);
    // Sagt Git gerade nichts, fehlt nur das Vergleichen. Beim nächsten Öffnen fragt die Ansicht wieder.
    if (mine !== asked) return;
    versions = answer?.fassungen ?? [];
    if (on && !version()) stop();
    render();
    if (on) load();
  }

  return {
    root,
    pane,
    fields,
    today,
    /** Was gerade groß zu sehen ist. @param {object | null} shown eine Datei; `null` ist das zusammengesetzte Sprite */
    show(here, next, shown, time) {
      const other = office?.id !== here.id || entry?.id !== next.id || file?.id !== shown?.id;
      [office, entry, file, now] = [here, next, shown, time];
      const key = JSON.stringify([here.id, next.id, shown?.id, shown?.geaendert ?? [next.geaendert, next.beschrieben]]);
      if (other) {
        stop();
        [versions, chosen] = [[], ""];
      }
      if (key !== asked) {
        asked = key;
        clearTimeout(timer);
        timer = setTimeout(() => ask(key), SOON);
      }
      render();
    },
    /** So liegt die jetzige Fassung. */
    lay(mine, at) {
      lies = { size: mine, place: at };
      settle();
    },
    follow,
    /** @returns {boolean} ob verglichen wurde */
    stop,
    leave() {
      clearTimeout(timer);
      stop();
      [office, entry, file, versions, asked, lies] = [null, null, null, [], "", null];
      root.hidden = true;
    },
  };
}
