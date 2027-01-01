// Bögen laden und daraus ein Bild malen. Ausgepackt braucht ein Bogen vier Bytes je Pixel, darum gehen sie einzeln wieder weg.

import { cellsOf } from "./sprites.mjs";

/** So viele Pixel bleiben ausgepackt liegen, damit der Wechsel zwischen Bewegungen sofort geht. Was gerade zu sehen ist, bleibt immer. */
const KEPT = 48_000_000;
const NIGHT = "rgb(16 24 58 / 0.55)";

/** @param {typeof fetch} fetch */
export function sheetStore(fetch) {
  /** Je Adresse das Bild oder das Versprechen darauf; was zuletzt gebraucht wurde, hinten. */
  const known = new Map();
  let leaving = new AbortController();
  /** Was zuletzt verlangt wurde. Das ist zu sehen oder gleich, auch wenn eine ältere Anfrage erst danach fertig wird. */
  let wanted = new Set();

  async function load(address, signal) {
    const answer = await fetch(address, { signal });
    if (!answer.ok) throw new Error(address);
    // Packt neben der Seite aus: Ein großer Bogen hält sie nicht an.
    const bitmap = await createImageBitmap(await answer.blob());
    if (signal.aborted) {
      bitmap.close();
      throw signal.reason;
    }
    return bitmap;
  }

  function make(address) {
    const entry = { bitmap: null, coming: null };
    entry.coming = load(address, leaving.signal).then((bitmap) => (entry.bitmap = bitmap));
    entry.coming.catch(() => known.get(address) === entry && known.delete(address));
    return entry;
  }

  function tidy() {
    let pixels = [...known.values()].reduce((sum, { bitmap }) => sum + (bitmap ? bitmap.width * bitmap.height : 0), 0);
    for (const [address, { bitmap }] of known) {
      if (pixels <= KEPT) return;
      if (!bitmap || wanted.has(address)) continue;
      pixels -= bitmap.width * bitmap.height;
      bitmap.close();
      known.delete(address);
    }
  }

  return {
    /** Lädt alle auf einmal und wirft, wenn eines fehlt. @param {string[]} addresses */
    async load(addresses) {
      wanted = new Set(addresses);
      const entries = addresses.map((address) => {
        const entry = known.get(address) ?? make(address);
        known.delete(address);
        known.set(address, entry);
        return entry;
      });
      await Promise.all(entries.map(({ coming }) => coming));
      tidy();
    },
    /** @returns {ImageBitmap | null} */
    of: (address) => known.get(address)?.bitmap ?? null,
    /** Gibt den Speicher frei. Was noch lädt, bricht ab. */
    drop() {
      leaving.abort();
      leaving = new AbortController();
      for (const { bitmap } of known.values()) bitmap?.close();
      known.clear();
      wanted = new Set();
    },
  };
}

const SVG = "http://www.w3.org/2000/svg";
/**
 * Wie aus Helligkeit Deckkraft wird, als Matrix für R, G, B und A. Bei `team` ist das Grau die Stärke; `glow` behält seine Farbe und deckt schnell,
 * sonst verlöre schwaches Licht (`GLOW_COVERS` in `adapters/pillow_previews.py`).
 */
const FROM_LIGHT = {
  team: "0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0.299 0.587 0.114 0 0",
  glow: "1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  2 2 2 0 0",
};
const filterOf = (layer) => `from-light-${layer}`;

/** Die Filter dazu. Eine Zeichenfläche findet sie nur, wenn sie in der Seite stehen. */
function addFilters() {
  if (document.getElementById(filterOf("team"))) return;
  const svg = document.createElementNS(SVG, "svg");
  for (const [name, value] of Object.entries({ width: 0, height: 0, "aria-hidden": true })) svg.setAttribute(name, value);
  svg.style.position = "absolute";
  for (const [layer, values] of Object.entries(FROM_LIGHT)) {
    const filter = svg.appendChild(document.createElementNS(SVG, "filter"));
    Object.assign(filter, { id: filterOf(layer) });
    filter.setAttribute("color-interpolation-filters", "sRGB");
    filter.appendChild(document.createElementNS(SVG, "feColorMatrix")).setAttribute("values", values);
  }
  document.body.append(svg);
}

/** Zum Nachsehen reicht ein kleines Bild: Wo Transparenz die Form vorgibt, ist viel davon da. */
const PROBE = 32;
/** Brave verändert gelesene Pixel ein wenig. */
const NEARLY_SOLID = 250;

/** Malt Bögen übereinander, den Fußpunkt immer an derselben Stelle. */
export function painter() {
  const scratch = document.createElement("canvas");
  const tinting = scratch.getContext("2d");
  /** Je Bogen, ob ihm Transparenz fehlt. In `team` und `glow` heißt Schwarz dann „hier ist nichts“. */
  const known = new WeakMap();

  function solid(bitmap) {
    if (!known.has(bitmap)) {
      const probe = Object.assign(document.createElement("canvas"), { width: PROBE, height: PROBE }).getContext("2d");
      probe.drawImage(bitmap, 0, 0, PROBE, PROBE);
      const { data } = probe.getImageData(0, 0, PROBE, PROBE);
      known.set(bitmap, data.every((value, index) => index % 4 !== 3 || value >= NEARLY_SOLID));
    }
    return known.get(bitmap);
  }

  /** Der Ausschnitt auf der Zwischenfläche; fehlt dem Bogen die Transparenz, kommt sie aus seiner Helligkeit. */
  function cut(bitmap, layer, [x, y, width, height]) {
    if (scratch.width < width || scratch.height < height) Object.assign(scratch, { width: Math.max(scratch.width, width), height: Math.max(scratch.height, height) });
    if (solid(bitmap)) {
      addFilters();
      tinting.filter = `url(#${filterOf(layer)})`;
    }
    tinting.globalCompositeOperation = "copy";
    tinting.drawImage(bitmap, x, y, width, height, 0, 0, width, height);
    tinting.filter = "none";
  }

  /** In der Teamfarbe. Was transparent ist, bleibt es. */
  function tinted(bitmap, [x, y, width, height], colour) {
    cut(bitmap, "team", [x, y, width, height]);
    if (solid(bitmap)) {
      tinting.globalCompositeOperation = "source-in";
      tinting.fillStyle = colour;
      tinting.fillRect(0, 0, width, height);
      return scratch;
    }
    // Diese Ebene ist hell, wo Teamfarbe hingehört, und dunkler, wo sie im Schatten liegt.
    tinting.globalCompositeOperation = "multiply";
    tinting.fillStyle = colour;
    tinting.fillRect(0, 0, width, height);
    tinting.globalCompositeOperation = "destination-in";
    tinting.drawImage(bitmap, x, y, width, height, 0, 0, width, height);
    return scratch;
  }

  /**
   * @param {CanvasRenderingContext2D} context
   * @param {object} scene
   * @param {{sheet: import("./sprites.mjs").Sheet, frame: number}[]} scene.shown das Unterste zuerst
   * @param {(sheet: object, layer: string) => ImageBitmap | null} scene.bitmap
   * @param {[number, number]} scene.foot
   * @param {{values: Record<string, number>, at: [number, number]}[]} scene.views eine, oder je Richtung eine, und wo sie liegt
   */
  return function paint(context, { shown, bitmap, foot, views, team, night }) {
    /** Wo dieser Bogen gerade zu sehen ist; nirgends, wenn in diesem Bild nichts zu zeichnen ist. */
    const spots = ({ sheet, frame }) => views.flatMap(({ values, at }) => cellsOf(sheet, values, frame)
      .map((cell) => ({ cell, left: at[0] + foot[0] - sheet.fuss[0] + cell[4], top: at[1] + foot[1] - sheet.fuss[1] + cell[5] })));
    const plain = (picture, { cell: [x, y, width, height], left, top }) => context.drawImage(picture, x, y, width, height, left, top, width, height);
    const fromScratch = ({ cell, left, top }) => plain(scratch, { cell: [0, 0, cell[2], cell[3]], left, top });
    const inTeamColour = (picture, spot) => {
      tinted(picture, spot.cell, team);
      // Ohne eigene Schatten: Die stehen schon im Bild darunter und sollen zu sehen bleiben.
      context.globalCompositeOperation = solid(picture) ? "multiply" : "source-over";
      fromScratch(spot);
      context.globalCompositeOperation = "source-over";
    };
    const shining = (picture, spot) => {
      if (!solid(picture)) return plain(picture, spot);
      cut(picture, "glow", spot.cell);
      fromScratch(spot);
    };
    const draw = (one, layer, how = plain) => {
      const picture = bitmap(one.sheet, layer);
      if (picture) for (const spot of spots(one)) how(picture, spot);
    };
    context.globalCompositeOperation = "source-over";
    for (const one of shown) draw(one, "shadow");
    for (const one of shown) {
      draw(one, "color");
      draw(one, "team", inTeamColour);
    }
    if (night) {
      // Nur, was gemalt ist, wird dunkler. Der Hintergrund gehört dem Nutzer.
      context.save();
      context.resetTransform();
      context.globalCompositeOperation = "source-atop";
      context.fillStyle = NIGHT;
      context.fillRect(0, 0, context.canvas.width, context.canvas.height);
      context.restore();
    }
    context.globalCompositeOperation = "lighter";
    for (const one of shown) if (glows(one.sheet, night)) draw(one, "glow", shining);
    context.globalCompositeOperation = "source-over";
  };
}

/** Ein reines Leuchten ist auch bei Tag zu sehen, sonst bliebe die Fläche leer. */
const glows = ({ ebenen }, night) => night || !ebenen.color;
/** Welche Dateien ein Bogen gerade braucht. */
export const layersOf = (sheet, night) => Object.entries(sheet.ebenen).filter(([layer, file]) => file && (layer !== "glow" || glows(sheet, night))).map(([, file]) => file);
