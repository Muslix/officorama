// Das ganze Gebäude: jedes Büro klein, alle nebeneinander. Es zeichnet reihum, solange die Zeit eines Bildes reicht, und
// nur, was gerade zu sehen ist.

import { button, create, keyed, write } from "../dom.mjs";
import { call, grid, summary } from "../offices.mjs";
import { SIGN } from "./floorplan.mjs";
import { Room } from "./room.mjs";
import { anchor } from "./scene.mjs";
import { hang, letter, lettering, shrink } from "./wall.mjs";

/** So lange zeichnet ein Bild höchstens weiter, in Millisekunden. Die Übrigen sind im nächsten dran. */
const BUDGET = 8;
const SIZES = { gap: 20, caption: 58, least: 260 };
const MARGIN = { top: 6, right: 6, bottom: 6, left: 6 };
/** Darunter ist auf dem Schild nichts mehr zu lesen; der Name steht auch unter dem Raum. */
const SMALLEST_SCALE = 15;

/**
 * @param {HTMLElement} place leere Liste, die den Platz für das Gebäude vorgibt
 * @param {(office: string) => void} enter ein Büro wurde angeklickt
 */
export function buildingView(place, enter) {
  /** @type {Map<string, object>} */
  const tiles = new Map();
  let shown = false;
  let theme = "light";
  let moving = true;
  /** Ob eine andere Ansicht darüber liegt. Dann steht das Zeichnen. */
  let covered = false;
  let pending = 0;
  let next = 0;

  const later = () => {
    if (shown) pending ||= requestAnimationFrame(render);
  };
  const again = () => {
    for (const tile of tiles.values()) tile.stale = true;
    later();
  };

  const sight = new IntersectionObserver((entries) => {
    for (const { target, isIntersecting } of entries) {
      const tile = tiles.get(target.dataset.key);
      if (tile) Object.assign(tile, { visible: isIntersecting, stale: true });
    }
    later();
  }, { root: place });

  function arrange() {
    const style = getComputedStyle(place);
    const inner = [place.clientWidth - 2 * Number.parseFloat(style.paddingLeft), place.clientHeight - 2 * Number.parseFloat(style.paddingTop)];
    if (!shown || inner[0] <= 0 || inner[1] <= 0) return;
    const { columns, width, height } = grid(tiles.size, ...inner, SIZES);
    place.style.gridTemplateColumns = `repeat(${columns}, ${width}px)`;
    place.style.gridAutoRows = `${height}px`;
    for (const tile of tiles.values()) tile.view = null;
    again();
  }

  function render(time) {
    pending = 0;
    if (covered) return;
    const started = performance.now();
    const all = [...tiles.values()].filter(({ visible }) => visible);
    for (let drawn = 0; drawn < all.length && performance.now() - started < BUDGET; drawn += 1) {
      next = (next + 1) % all.length;
      if (moving || all[next].stale) draw(all[next], time);
    }
    if (moving || all.some(({ stale }) => stale)) later();
  }

  function draw(tile, time) {
    const { room, sign, hands } = tile;
    const size = tile.size ?? [room.canvas.clientWidth, room.canvas.clientHeight];
    if (!size[0] || !size[1]) return;
    const { scene } = room.draw(time, { size, margin: MARGIN, theme, moving });
    tile.stale = false;
    if (!tile.view) {
      Object.assign(tile, { view: scene.view, size });
      sign.hidden = scene.view.scale < SMALLEST_SCALE;
      sign.style.setProperty("--scale", scene.view.scale);
      if (!sign.hidden) {
        hang(sign, scene.view, SIGN);
        shrink(sign);
      }
    }
    const waiting = room.office.personen.filter(({ zustand }) => zustand === "wartet_auf_dich");
    while (hands.children.length < waiting.length) hands.append(create("span"));
    [...hands.children].forEach((hand, index) => {
      const point = waiting[index] && anchor(scene.view, scene.people, waiting[index]);
      hand.hidden = !point;
      if (point) hand.style.translate = point.head.map((value) => `${Math.round(value)}px`).join(" ");
    });
  }

  function make({ id }) {
    const tile = create("li");
    const press = button("", "tile", () => enter(id));
    const canvas = create("canvas");
    const sign = lettering("span", "", "sign");
    sign.hidden = true;
    const hands = create("span", "", "hands");
    const picture = create("span", "", "picture");
    picture.setAttribute("aria-hidden", "true");
    picture.append(canvas, sign, hands);
    const words = create("span", "", "words");
    words.append(create("strong"), create("span", "", "busy"), create("span", "", "call"));
    press.append(picture, words);
    tile.append(press);
    tiles.set(id, { room: new Room(canvas), sign, hands, visible: false, stale: true, view: null, size: null });
    return tile;
  }

  function describe(node, office) {
    const facts = summary(office);
    const tile = tiles.get(office.id);
    const [press] = node.children;
    const [, words] = press.children;
    write(words.children[0], facts.name);
    write(words.children[1], facts.text);
    write(words.children[2], call(facts));
    words.children[2].hidden = !facts.waits.length;
    press.title = facts.folder;
    if (tile.sign.textContent !== facts.name) {
      letter(tile.sign, facts.name);
      tile.view = null;
    }
  }

  new ResizeObserver(() => {
    for (const tile of tiles.values()) tile.size = null;
    arrange();
  }).observe(place);
  document.fonts.addEventListener("loadingdone", () => {
    for (const tile of tiles.values()) tile.view = null;
    again();
  });

  return {
    /** @param {object} state der ganze Stand */
    show(state) {
      const before = [...tiles.keys()].join();
      shown = true;
      place.hidden = false;
      const known = new Set(state.bueros.map(({ id }) => id));
      for (const [id] of tiles) if (!known.has(id)) tiles.delete(id);
      keyed(place, state.bueros, make, describe);
      for (const office of state.bueros) tiles.get(office.id).room.show(office, state.zeit);
      if ([...tiles.keys()].join() !== before) {
        for (const tile of tiles.values()) tile.size = null;
        arrange();
        sight.disconnect();
        for (const node of place.children) sight.observe(node);
      }
      again();
    },
    /** Wer nicht zu sehen ist, wird nicht gezeichnet und kostet nichts. */
    hide() {
      if (!shown) return;
      shown = false;
      place.hidden = true;
      sight.disconnect();
      tiles.clear();
      place.replaceChildren();
    },
    tell(event) {
      if (event.art === "nachricht") tiles.get(event.buero)?.room.crew.errands.send(event);
    },
    focus(office) {
      [...place.children].find((node) => node.dataset.key === office)?.firstChild.focus({ preventScroll: true });
    },
    setTheme(name) {
      theme = name;
      again();
    },
    setCovered(on) {
      covered = on;
      again();
    },
    setMoving(on) {
      moving = on;
      again();
    },
  };
}
