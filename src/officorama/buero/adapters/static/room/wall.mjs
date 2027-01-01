// Text an den Wänden: Er liegt im selben Winkel wie sie und passt immer hinein.

import { create } from "../dom.mjs";
import { project } from "./projection.mjs";

const SMALLEST = 9;

/** Text für die Wand. Er steht in einem eigenen Kind, damit `shrink` ihn kürzen kann. */
export function lettering(tag, text, kind) {
  const element = create(tag, "", `on-wall ${kind}`);
  element.append(create("span", text));
  return element;
}

export function letter(element, text) {
  element.firstChild.textContent = text;
}

/** Hängt ein Element flach an die rechte Wand oder, mit `left`, an die linke. `off` ist sein Abstand von ihr, in Metern. */
export function hang(element, view, { left: mirrored = false, off = 0.1, from, to, bottom, top }) {
  // An der linken Wand läuft die Strecke auf dem Bild nach links: Was dort links steht, ist ihr Ende.
  const [left, high] = mirrored ? project(view, off, to, top) : project(view, from, off, top);
  const [right, low] = mirrored ? project(view, off, from, bottom) : project(view, to, off, bottom);
  const width = right - left;
  element.style.width = `${width}px`;
  element.style.height = `${low - high - (mirrored ? -1 : 1) * width / 2}px`;
  element.style.transform = `matrix(1, ${mirrored ? -0.5 : 0.5}, 0, 1, ${left}, ${high})`;
}

/**
 * Wird kleiner, bis alles hineinpasst, auch in zwei Zeilen. Was noch in der kleinsten Schrift zu lang ist, wird getrennt
 * und endet mit „…“; ganz steht es im Tooltip.
 * @param {HTMLElement} element aus `lettering`
 */
export function shrink(element) {
  const [text] = element.children;
  element.style.fontSize = "";
  text.style.webkitLineClamp = "";
  element.classList.remove("cut");
  let size = Math.floor(Number.parseFloat(getComputedStyle(element).fontSize));
  const tooBig = () => element.scrollWidth > element.clientWidth || element.scrollHeight > element.clientHeight;
  while (tooBig() && size > SMALLEST) {
    size -= 1;
    element.style.fontSize = `${size}px`;
  }
  if (!tooBig()) return;
  element.classList.add("cut");
  text.style.webkitLineClamp = Math.max(1, Math.floor(element.clientHeight / Number.parseFloat(getComputedStyle(text).lineHeight)));
}
