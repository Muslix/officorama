// Ein Raum auf seinem Canvas: wer darin ist, wie er aussieht, und das nächste Bild. Büro und Gebäude nutzen denselben.

import { helperLook, look, YOUR_LOOK } from "./colours.mjs";
import { Crew } from "./crew.mjs";
import { YOU } from "./errands.mjs";
import { pace } from "./pace.mjs";
import { helpersIn, memberOf } from "./helping.mjs";
import { Paint } from "./paint.mjs";
import { screenPixels } from "./projection.mjs";
import { compose, viewOf } from "./scene.mjs";

/** Wie jemand aussieht, je Kennung. Den Nutzer kennt jeder Raum. */
const known = () => new Map([[YOU, YOUR_LOOK]]);
const blank = (width, height) => Object.assign(document.createElement("canvas"), { width, height });

export class Room {
  office = null;
  crew = new Crew();
  looks = known();
  /** Die Bilder auf der Fensterbank, siehe `compose`. */
  pictures = [];
  /** Ob dort der Plattenspieler steht. */
  sounds = false;
  /** So viele Bildpunkte hat der Canvas laut Browser; `null`, wenn er es nicht sagt. */
  pixels = null;
  #last = null;
  #paint;

  /** @param {HTMLCanvasElement} canvas */
  constructor(canvas) {
    this.canvas = canvas;
    this.#paint = new Paint(canvas, blank);
  }

  /** @param {object} office ein Büro aus dem Stand @param {string} now `zeit` aus dem Stand */
  show(office, now) {
    if (this.office?.id !== office.id) this.leave();
    this.office = office;
    for (const person of office.personen) this.looks.set(person.id, look(person));
    for (const { helper, person } of helpersIn(office)) this.looks.set(memberOf(helper.id), helperLook(helper, person));
    this.crew.show(office, now);
  }

  /** Niemand sieht mehr hin. Beim nächsten Mal sind alle gleich dort, wo sie hingehören. */
  leave() {
    Object.assign(this, { office: null, crew: new Crew(), looks: known(), pictures: [], sounds: false });
    this.rest();
  }

  /** Das nächste Bild ist wieder ein erstes: Die Zeit bis dahin zählt nicht. */
  rest() {
    this.#last = null;
  }

  /**
   * Ein Bild.
   * @param {number} time in Millisekunden
   * @param {object} how
   * @param {[number, number]} how.size Breite und Höhe in Punkten der Seite
   * @param {{top: number, right: number, bottom: number, left: number}} how.margin
   * @param {"light" | "dark"} how.theme
   * @param {boolean} how.moving
   */
  draw(time, { size: [width, height], margin, theme, moving }) {
    const { passed, jump, step } = pace(this.#last, time, moving);
    this.#last = moving ? time : null;
    if (!moving && this.crew.meeting) this.crew.adjourn();
    if (jump) this.crew.settle();
    else this.crew.step(step);
    const [wide, high] = screenPixels(this.pixels, [width, height], devicePixelRatio);
    const resized = this.canvas.width !== wide || this.canvas.height !== high;
    if (resized) Object.assign(this.canvas, { width: wide, height: high });
    const scene = compose(viewOf(width, height, margin), theme, this.office, this.crew, this.looks, this.pictures, this.sounds);
    this.#paint.show({ ...scene, ratio: [wide / width, high / height] });
    return { scene, passed, jump, resized };
  }
}
