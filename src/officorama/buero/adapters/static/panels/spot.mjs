// Eine Stelle auf einem Bild, die der Nutzer meint: der Ring darüber und der Ausschnitt, der mit in die Nachricht kommt.

import { create } from "../dom.mjs";
import { cutout } from "../verdicts.mjs";

const RING = 22;

/** Der Ring auf der Fläche. Er bleibt gleich groß, egal wie nah das Bild ist. */
export function spotRing() {
  const root = create("span", "", "spot-ring");
  root.hidden = true;
  return {
    root,
    /** @param {[number, number] | null} at in Punkten der Fläche */
    show(at) {
      root.hidden = !at;
      if (at) root.style.translate = `${at[0]}px ${at[1]}px`;
    },
  };
}

/**
 * Ein kleines PNG um die Stelle, mit einem Ring darum.
 * @param {HTMLImageElement | HTMLCanvasElement} source
 * @param {[number, number]} size so groß ist das Bild in seinen eigenen Punkten
 * @param {[number, number]} point ebenso
 * @returns {string} Base64
 */
export function pictureOf(source, size, point) {
  const { left, top, width, height, scale, at } = cutout(size, point);
  // Eine große Fläche ist manchmal kleiner gemalt, als sie zählt.
  const factor = source instanceof HTMLCanvasElement ? source.width / size[0] : 1;
  const canvas = Object.assign(create("canvas"), { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)) });
  const context = canvas.getContext("2d");
  context.imageSmoothingEnabled = scale < 1;
  // Durchsichtiges wäre bei der Sitzung schwarz.
  context.fillStyle = "#dfe6e6";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(source, left * factor, top * factor, width * factor, height * factor, 0, 0, canvas.width, canvas.height);
  for (const [style, line] of [["#ffffff", 6], ["#b3372b", 3]]) {
    Object.assign(context, { strokeStyle: style, lineWidth: line });
    context.beginPath();
    context.arc(at[0], at[1], RING, 0, 2 * Math.PI);
    context.stroke();
  }
  return canvas.toDataURL("image/png").split(",")[1];
}
