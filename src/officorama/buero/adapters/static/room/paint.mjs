// Bringt das Bild auf den Canvas, so sparsam es geht: Neu gezeichnet wird nur, wo sich etwas geändert hat, und
// was still steht, kommt als fertiges Bild wieder. Ein ganzer Raum kostet rund 60 ms, ein Schritt so nur wenige.

import { Pen } from "./pen.mjs";
import { project } from "./projection.mjs";

const REACH = 0.3;
/** So lange bereitet ein Bild fertige Bilder für das nächste vor, in Millisekunden. */
const SPARE = 1.5;

const overlap = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
const union = (a, b) => [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])];

/** Fasst Rechtecke zusammen, bis keines ein anderes berührt. */
export function merged(rectangles) {
  const done = [];
  for (const rectangle of rectangles) {
    let whole = rectangle;
    for (let index = 0; index < done.length; ) {
      if (overlap(done[index], whole)) {
        whole = union(whole, done.splice(index, 1)[0]);
        index = 0;
      } else index += 1;
    }
    done.push(whole);
  }
  return done;
}

/** Was neu zu zeichnen ist: wo eine Lage neu ist, anders aussieht oder nicht mehr da ist. */
export function changes(before, after) {
  const places = [];
  for (const [id, { key, area }] of after) {
    const old = before.get(id);
    if (old?.key === key) continue;
    places.push(area);
    if (old) places.push(old.area);
  }
  for (const [id, { area }] of before) if (!after.has(id)) places.push(area);
  return merged(places);
}

/** Rechteck auf dem Bild, in Punkten der Seite, das einen Quader samt Rand umschließt. */
export function boxArea(view, [x0, y0, z0, x1, y1, z1], reach = REACH) {
  const edge = reach * Math.SQRT2 * view.scale;
  const [left, right] = [project(view, x0, y1)[0], project(view, x1, y0)[0]];
  const [top, bottom] = [project(view, x0, y0, z1)[1], project(view, x1, y1, z0)[1]];
  return [left - edge, top - edge, right + edge, bottom + edge];
}

export class Paint {
  #layers = new Map();
  #sprites = new Map();
  #background = { key: null, canvas: null };
  #frame = "";

  /** @param {HTMLCanvasElement} canvas @param {(width: number, height: number) => HTMLCanvasElement} blank ein leerer Canvas */
  constructor(canvas, blank) {
    this.canvas = canvas;
    this.context = canvas.getContext("2d");
    this.blank = blank;
  }

  /**
   * @param {object} picture `view`, `mood`, `ratio` (Bildpunkte je Punkt der Seite), `background` und `things` von hinten nach vorn
   * @returns {number} wie viele Stellen neu gezeichnet wurden
   */
  show({ view, mood, ratio, background, things }) {
    const started = performance.now();
    const { canvas } = this;
    const frame = JSON.stringify([canvas.width, canvas.height, view, ratio, mood.evening]);
    if (frame !== this.#frame) {
      this.#frame = frame;
      this.#sprites.clear();
      this.#layers = new Map();
      this.#background.key = null;
    }
    const all = [0, 0, canvas.width, canvas.height];
    const layers = new Map();
    for (const thing of things) {
      for (const layer of thing.layers) {
        const [x0, y0, x1, y1] = layer.area ?? boxArea(view, layer.box ?? thing.box, layer.reach);
        const area = [Math.max(0, Math.floor(x0 * ratio[0])), Math.max(0, Math.floor(y0 * ratio[1])), Math.min(all[2], Math.ceil(x1 * ratio[0])), Math.min(all[3], Math.ceil(y1 * ratio[1]))];
        if (area[2] <= area[0] || area[3] <= area[1]) continue;
        const light = mood.evening ? Math.round((layer.light ?? thing.light ?? 0) * 16) / 16 : 0;
        layers.set(layer.id, { key: `${layer.key}|${light}`, area, light, draw: layer.draw, passing: layer.passing });
      }
    }
    const before = this.#layers;
    this.#layers = layers;
    let dirty;
    if (this.#background.key !== background.key) {
      this.#background.canvas ??= this.blank(1, 1);
      Object.assign(this.#background.canvas, { width: canvas.width, height: canvas.height });
      this.#pen(this.#background.canvas, [0, 0], view, mood, ratio, background.draw);
      this.#background.key = background.key;
      dirty = [all];
    } else dirty = changes(before, layers);

    for (const area of dirty) this.#repair(area, before, { view, mood, ratio });
    for (const id of this.#sprites.keys()) if (this.#sprites.get(id).key !== layers.get(id)?.key) this.#sprites.delete(id);
    // Wer im nächsten Bild jemanden vor sich hat, soll schon fertig sein.
    for (const [id, layer] of layers) {
      if (performance.now() - started > SPARE) break;
      // Was in zwei Bildern schon wieder anders aussieht, lohnt das nicht.
      if (!layer.passing && before.get(id)?.key === layer.key) this.#sprite(id, layer, { view, mood, ratio });
    }
    return dirty.length;
  }

  #repair([x0, y0, x1, y1], before, world) {
    const { context } = this;
    const [width, height] = [x1 - x0, y1 - y0];
    context.save();
    context.setTransform(1, 0, 0, 1, 0, 0);
    context.beginPath();
    context.rect(x0, y0, width, height);
    context.clip();
    context.clearRect(x0, y0, width, height);
    context.drawImage(this.#background.canvas, x0, y0, width, height, x0, y0, width, height);
    for (const [id, layer] of this.#layers) {
      if (!overlap(layer.area, [x0, y0, x1, y1])) continue;
      // Was sich gerade bewegt, sieht im nächsten Bild wieder anders aus: gleich zeichnen, nicht aufheben.
      if (before.get(id)?.key === layer.key) {
        const { canvas, corner } = this.#sprite(id, layer, world);
        context.drawImage(canvas, ...corner);
      } else this.#pen(this.canvas, [0, 0], world.view, world.mood, world.ratio, layer.draw, layer.light);
    }
    context.restore();
  }

  /** Das fertige Bild einer Lage. Es merkt sich seine Ecke: Die Fläche seines Dings kann inzwischen eine andere sein. */
  #sprite(id, { key, area, light, draw }, { view, mood, ratio }) {
    const known = this.#sprites.get(id);
    if (known?.key === key) return known;
    const canvas = this.blank(area[2] - area[0], area[3] - area[1]);
    this.#pen(canvas, area, view, mood, ratio, draw, light);
    const sprite = { key, canvas, corner: [area[0], area[1]] };
    this.#sprites.set(id, sprite);
    return sprite;
  }

  #pen(canvas, [x, y], view, mood, ratio, draw, light = 0) {
    const context = canvas.getContext("2d");
    context.save();
    context.setTransform(ratio[0], 0, 0, ratio[1], -x, -y);
    const pen = new Pen(context, view, mood);
    pen.light = light;
    draw(pen);
    context.restore();
  }
}
