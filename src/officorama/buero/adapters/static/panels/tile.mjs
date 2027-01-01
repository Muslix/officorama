// Ein Anhang, bevor er hinausgeht: kleine Vorschau, Name und ein Knopf zum Entfernen.

import { button, create, say } from "../dom.mjs";
import { fileSize } from "../steering.mjs";
import { text } from "../texts.mjs";

/** So groß ist die Vorschau höchstens, in Punkten. */
const [WIDE, HIGH] = [130, 60];

/**
 * @param {File} file
 * @param {() => void} remove
 */
export function tile(file, remove) {
  const node = create("li");
  node.title = `${file.name}, ${fileSize(file.size)}`;
  const view = create("div", "", "view-of");
  node.append(view, create("p", file.name), say(button("", "shut", remove), { title: "enclosure.remove" }));
  describe(node, file);
  preview(view, file).then(() => describe(node, file));
  return node;
}

/** Schreibt dazu, was von der gewählten Sprache abhängt. */
export function describe(node, { name }) {
  node.querySelector("button").ariaLabel = text("enclosure.remove_file", { name });
  const picture = node.querySelector("canvas");
  if (picture) picture.ariaLabel = text("enclosure.preview", { name });
}

/** Auf eine Leinwand gemalt, denn eigene Bilder darf die Seite nicht einsetzen (ADR 0002). Was kein Bild ist, zeigt seine Größe. */
async function preview(view, file) {
  try {
    if (!file.type.startsWith("image/")) throw new TypeError(file.type);
    const picture = await createImageBitmap(file);
    const scale = Math.min(1, (WIDE * devicePixelRatio) / picture.width, (HIGH * devicePixelRatio) / picture.height);
    const canvas = create("canvas");
    [canvas.width, canvas.height] = [picture.width, picture.height].map((length) => Math.max(1, Math.round(length * scale)));
    canvas.role = "img";
    const pen = canvas.getContext("2d");
    pen.imageSmoothingQuality = "high";
    pen.drawImage(picture, 0, 0, canvas.width, canvas.height);
    picture.close();
    view.replaceChildren(canvas);
  } catch {
    view.textContent = fileSize(file.size);
  }
}
