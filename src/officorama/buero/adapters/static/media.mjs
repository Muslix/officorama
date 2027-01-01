// Die Mediathek (Spec 3.11) als Sätze und Reihenfolgen: was im Regal steht, was die Übersicht zeigt und wie groß ein Bild ist. Reine Logik.

import { moment } from "./amounts.mjs";
import { byFamily } from "./sounds.mjs";
import { fileSize } from "./steering.mjs";
import { number, text } from "./texts.mjs";
import { inBrief } from "./verdicts.mjs";

export const isPicture = ({ art }) => art === "bild" || art === "sprite";
/** Was nur `<video>` zeigt. Ein bewegtes WebP ist auch ein Film, aber seine Datei ist ein Bild. */
export const isVideo = ({ name }) => /\.(mp4|webm|ogv|mov)$/i.test(name);
/** Ob es ein Vorschaubild gibt und Bildpunkte, auf die der Nutzer zeigen kann. */
export const hasPicture = ({ art, dateien }) => art !== "klang" && !isVideo(dateien[0]);
/** Worauf es liegt: Ein bewegtes Bild kann durchsichtig sein, ein Film nie. */
export const liesAs = (entry) => (entry.art === "film" && hasPicture(entry) ? "bild" : entry.art);
/** Wonach sich die Übersicht einschränken lässt. */
export const KINDS = ["alles", "bild", "klang", "film"];
export const SORTS = ["name", "neueste", "groesste"];

const fileAddress = (office, file) => `/api/bueros/${encodeURIComponent(office)}/mediathek/dateien/${encodeURIComponent(file.id)}`;
/** Ändert sich die Datei, ändert sich die Adresse. Sonst zeigte der Browser weiter das alte Bild. */
const asOf = (file) => `?v=${encodeURIComponent(file.geaendert)}`;
export const pictureAddress = (office, file) => `${fileAddress(office, file)}${asOf(file)}`;
/** Von SVG gibt es kein Vorschaubild, und es ist selbst klein. */
export const isDrawing = ({ name }) => /\.svg$/i.test(name);
export const previewAddress = (office, file) => (isDrawing(file) ? pictureAddress(office, file) : `${fileAddress(office, file)}/vorschau${asOf(file)}`);

/** Ein Sprite ist zusammengesetzt zu sehen. Den ändert auch seine JSON. */
export const entryPreview = (office, entry) => (entry.art === "sprite"
  ? `/api/bueros/${encodeURIComponent(office)}/mediathek/eintraege/${encodeURIComponent(entry.id)}/vorschau?v=${encodeURIComponent([entry.geaendert, entry.beschrieben].join())}`
  : previewAddress(office, entry.dateien[0]));

/** Ebenen wie bei einem Sprite, aber niemand sagt, wie sie zusammengehören. */
export const unexplained = (entry) => hasPicture(entry) && !entry.beschreibung && new Set(entry.dateien.map(({ ebene }) => ebene).filter(Boolean)).size > 1;

/** „‚Rover fährt‘ von Grafik, gestern 14:02 Uhr“ */
export function madeBy(office, { titel, zeit, person, rolle }, now) {
  const name = person && office.personen.find(({ id }) => id === person)?.name;
  return text("media.made", { title: titel, by: name ?? rolle ?? text("media.by_team"), time: moment(zeit, now) });
}

/**
 * Der letzte Commit eines Eintrags. Ohne Git oder außerhalb des Projekts weiß es niemand: Dann bleibt es leer, statt nach einem Versäumnis zu klingen.
 * @param {{commit: object | null, uncommittet: boolean}} details
 */
export const committed = (office, { commit, uncommittet: changed }, now) => (commit ? madeBy(office, commit, now) : changed ? text("media.never_committed") : "");

/** „312 Bilder, 60 Klänge“; leer, wenn es nichts gibt. */
export function contents({ bilder, klaenge, filme }) {
  const all = [[bilder, text("media.pictures", { count: bilder })], [klaenge, text("media.sounds", { count: klaenge })], [filme, text("media.films", { count: filme })]];
  return all.filter(([count]) => count).map(([, words]) => words).join(", ");
}

/** So lange gilt, was das Regal zeigt, in Millisekunden. */
export const FRESH = 5 * 60_000;

/** @typedef {{title: string, sounds: string, newest: {id: string, title: string, picture: {key: string, image: HTMLImageElement}}[]}} Shelf */

/** Was in den Regalen steht. Gefragt wird nur für das Büro, das zu sehen ist, und höchstens alle fünf Minuten. */
export class Shelves {
  #known = new Map();
  #world;

  /**
   * @param {object} world
   * @param {(office: string) => Promise<object | null>} world.ask `null`, wenn es sich gerade nicht sagen lässt
   * @param {(address: string) => Promise<HTMLImageElement | null>} world.load
   * @param {() => number} world.now
   * @param {() => void} world.changed
   */
  constructor(world) {
    this.#world = world;
  }

  /** @returns {Shelf | null} was bekannt ist; `null`, wenn dort nichts steht */
  of(office) {
    const known = this.#known.get(office);
    const words = known?.counts ? contents(known.counts) : "";
    if (!words) return null;
    const { klaenge: count } = known.counts;
    return { title: text("media.shelf", { contents: words }), sounds: count ? text("sounds.on_sill", { count }) : "", newest: known.newest.map(({ id, name, picture }) => ({ id, picture, title: text("media.frame", { name }) })) };
  }

  /** Fragt nach, wenn es Zeit ist. */
  async look(office) {
    const { ask, load, now, changed } = this.#world;
    const known = this.#known.get(office) ?? { counts: null, newest: [], at: -Infinity };
    if (now() - known.at < FRESH) return;
    this.#known.set(office, Object.assign(known, { at: now() }));
    const answer = await ask(office);
    if (!answer) return;
    const before = new Map(known.newest.map(({ picture }) => [picture.key, picture]));
    const newest = await Promise.all(answer.neueste.map(async ({ id, name, art, geaendert, beschrieben, datei }) => {
      const key = entryPreview(office, { id, art, geaendert, beschrieben, dateien: [datei] });
      if (before.has(key)) return { id, name, picture: before.get(key) };
      const image = await load(key);
      return image && { id, name, picture: { key, image } };
    }));
    // Ein beschädigtes Bild bekommt keinen Rahmen.
    Object.assign(known, { counts: answer, newest: newest.filter(Boolean) });
    changed();
  }

  /** Der Nutzer war in der Mediathek: Vielleicht steht jetzt etwas anderes da. */
  forget(office) {
    const known = this.#known.get(office);
    if (known) known.at = -Infinity;
  }
}

const RANKS = {
  neueste: (one, other) => Date.parse(other.geaendert) - Date.parse(one.geaendert),
  groesste: (one, other) => other.groesse - one.groesse,
};
const fitsKind = (entry, kind) => kind === "alles" || (kind === "bild" ? isPicture(entry) : entry.art === kind);

/**
 * Was die Übersicht zeigt. Nach Namen kommt alles schon geordnet vom Server. Sonst stehen die Gruppen vorn, die das neueste oder größte haben.
 * Klänge für sich stehen danach beisammen, wozu sie da sind: Bei ihnen sagt das der Name, nicht der Ordner.
 * @param {object} list Antwort von `GET …/mediathek`
 * @param {{group: string | null, words: string, kind: string, sort: string, news?: Set<string> | null}} wish `news`: nur Neues und was darin steht, denn was der Nutzer eben ansah, soll ihm nicht unter der Hand verschwinden
 * @returns {{groups: {id: string, name: string, count: number, entries: object[]}[], count: number, sections: object[]}} `groups` alle, mit der Zahl der Treffer; `sections`, was davon zu sehen ist
 */
export function overview(list, { group, words, kind, sort, news = null }) {
  const wanted = words.toLowerCase().split(/\s+/).filter(Boolean);
  const rank = RANKS[sort];
  const groups = list.gruppen.map(({ id, name, ordner, eintraege }) => {
    const entries = eintraege.filter((entry) => {
      if (!fitsKind(entry, kind) || (news && !entry.neu && !news.has(entry.id))) return false;
      if (!wanted.length) return true;
      const about = [name, ordner, entry.ordner, entry.name, ...entry.dateien.map((file) => file.name)].join(" ").toLowerCase();
      return wanted.every((word) => about.includes(word));
    });
    return { id, name, count: entries.length, entries: rank ? entries.sort(rank) : entries };
  });
  const count = groups.reduce((sum, each) => sum + each.count, 0);
  const sections = groups.filter(({ id, entries }) => entries.length && (group === null || id === group));
  if (kind === "klang") {
    const all = list.gruppen.flatMap(({ eintraege }) => eintraege).filter((entry) => fitsKind(entry, kind));
    return { groups, count, sections: byFamily(sections.flatMap(({ entries }) => entries), all, rank) };
  }
  if (rank) sections.sort((one, other) => rank(one.entries[0], other.entries[0]));
  return { groups, count, sections };
}

/**
 * Zeigt die Übersicht nichts: welcher Filter schuld ist und was ohne ihn da wäre. Hilft keiner allein, sind es alle zusammen.
 * @returns {{id: "kind" | "words" | "news" | "all", lift: object, contents: string}[]} `lift` ändert den Wunsch so, dass etwas zu sehen ist; leer, wenn auch das nicht hilft
 */
export function waysOut(list, wish) {
  const lifts = [
    { id: "kind", on: wish.kind !== "alles", lift: { kind: "alles" } },
    { id: "words", on: Boolean(wish.words.trim()), lift: { words: "" } },
    { id: "news", on: Boolean(wish.news), lift: { news: null } },
  ].filter(({ on }) => on);
  const without = ({ id, lift }) => {
    const entries = overview(list, { ...wish, ...lift }).sections.flatMap((section) => section.entries);
    const many = (fits) => entries.filter(fits).length;
    return { id, lift, contents: contents({ bilder: many(isPicture), klaenge: many(({ art }) => art === "klang"), filme: many(({ art }) => art === "film") }) };
  };
  const helping = (each) => each.contents !== "";
  const alone = lifts.map(without).filter(helping);
  if (alone.length || lifts.length < 2) return alone;
  return [without({ id: "all", lift: Object.assign({}, ...lifts.map(({ lift }) => lift)) })].filter(helping);
}

/** Die ersten `most` Einträge, mit ihren Gruppen. */
export function first(sections, most) {
  let left = most;
  return sections.flatMap((section) => {
    const entries = section.entries.slice(0, Math.max(0, left));
    left -= entries.length;
    return entries.length ? [{ ...section, entries }] : [];
  });
}

/** Was unter dem Namen einer Kachel steht. */
export const note = (entry) => (entry.urteil ? inBrief(entry.urteil) : entry.dateien.length > 1 ? text("media.files", { count: entry.dateien.length }) : fileSize(entry.groesse));

/** Wie eine Datei in ihrem Eintrag heißt: „body, color“ oder „Variante 2“. */
export function partName(entry, { bogen, ebene, variante, name }) {
  const parts = [entry.art === "sprite" || bogen !== entry.name ? bogen : "", variante === null ? "" : text("media.variant", { number: variante }), ebene ?? ""].filter(Boolean);
  const words = parts.join(", ");
  const same = entry.dateien.filter((file) => file.bogen === bogen && file.ebene === ebene && file.variante === variante);
  return words && same.length === 1 ? words : name;
}

/** Ein Pfad, wie ihn der Explorer versteht. `path` zählt vom Ordner des Büros aus oder ist schon ganz. */
export function wholePath(folder, path) {
  const windows = /^[a-z]:|^\\\\/i.test(folder);
  const whole = /^([a-z]:|\/)/i.test(path) ? path : `${folder.replace(/[\\/]+$/, "")}/${path}`;
  return windows ? whole.replaceAll("/", "\\") : whole;
}

/** Ob ein SVG selbst sagt, wie groß es ist. Sonst erfindet der Browser eine Größe, etwa 150 × 150. @param {string} source sein Inhalt */
export function namesItsSize(source) {
  const [root = ""] = source.replace(/<!--.*?-->/gs, "").match(/<svg\b[^>]*>/i) ?? [];
  const given = ["width", "height"].filter((name) => new RegExp(`\\s${name}\\s*=\\s*["']\\s*[\\d.]+\\s*[a-z]*\\s*["']`, "i").test(root));
  return given.length === 2 || (given.length === 1 && /\sviewBox\s*=/.test(root));
}

/** „512 × 256 Pixel“ */
export const dimensions = (width, height) => (width && height ? text("media.dimensions", { width: number(width), height: number(height) }) : "");

/** Kleine Bilder werden zum Einpassen vergrößert, aber nicht beliebig. */
const LARGEST_FIT = 6;
const [LEAST, MOST] = [0.02, 40];
/** Ab hier soll man die einzelnen Bildpunkte sehen. */
export const PIXELS_FROM = 2;
export const STEP = 1.25;

/**
 * Wo ein Bild auf seiner Fläche liegt. `x` und `y` sind der Abstand seiner Mitte von ihrer Mitte.
 * @typedef {{scale: number, x: number, y: number, fits: boolean}} Place
 */

/** @returns {Place} ganz zu sehen */
export function fitted([width, height], [wide, high]) {
  return { scale: Math.min(LARGEST_FIT, wide / width, high / height), x: 0, y: 0, fits: true };
}

/** Weiter als bis zu seinem Rand lässt sich ein Bild nicht wegschieben. */
function held({ scale, x, y, fits }, size, field) {
  const [across, down] = size.map((value, axis) => Math.max(0, (value * scale - field[axis]) / 2));
  return { scale, x: Math.min(across, Math.max(-across, x)) || 0, y: Math.min(down, Math.max(-down, y)) || 0, fits };
}

/** Größer oder kleiner; was unter `point` liegt, bleibt dort. @param {[number, number]} point von der Mitte der Fläche aus */
export function zoomed(place, factor, size, field, point = [0, 0]) {
  const scale = Math.min(MOST, Math.max(LEAST, place.scale * factor));
  const share = scale / place.scale;
  return held({ scale, x: point[0] - (point[0] - place.x) * share, y: point[1] - (point[1] - place.y) * share, fits: false }, size, field);
}

export const moved = (place, [x, y], size, field) => held({ ...place, x: place.x + x, y: place.y + y }, size, field);

/** Der Nächste in einer Reihe; am Ende geht es vorn weiter. */
export function beside(entries, id, step) {
  const at = entries.findIndex((entry) => entry.id === id);
  return at < 0 ? (entries[0] ?? null) : entries[(at + step + entries.length) % entries.length];
}

/**
 * Welche Kachel mit einer Pfeiltaste dran ist.
 * @param {{left: number, top: number}[]} places wo sie liegen, in ihrer Reihenfolge
 * @returns {number} dieselbe, wenn es dort nicht weitergeht
 */
export function neighbour(places, at, key) {
  if (key === "ArrowLeft") return Math.max(0, at - 1);
  if (key === "ArrowRight") return Math.min(places.length - 1, at + 1);
  if (key === "Home") return 0;
  if (key === "End") return places.length - 1;
  const down = key === "ArrowDown";
  const row = places.map(({ top }, index) => ({ top, index })).filter(({ top }) => (down ? top > places[at].top + 1 : top < places[at].top - 1));
  if (!row.length) return at;
  const next = down ? Math.min(...row.map(({ top }) => top)) : Math.max(...row.map(({ top }) => top));
  const near = row.filter(({ top }) => Math.abs(top - next) <= 1).map(({ index }) => index);
  return near.reduce((best, index) => (Math.abs(places[index].left - places[at].left) < Math.abs(places[best].left - places[at].left) ? index : best));
}
