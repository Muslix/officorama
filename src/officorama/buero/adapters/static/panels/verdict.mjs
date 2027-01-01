// „Dein Urteil“ neben einem Eintrag der Mediathek: gefällt, bitte ändern oder offen. Hinaus geht davon nichts, das tut erst `outbox.mjs`.

import { judgeEntry } from "../actions.mjs";
import { create, keyed, once, say, sayingButton, write } from "../dom.mjs";
import { hasPicture } from "../media.mjs";
import { text } from "../texts.mjs";
import { formerly, whether } from "../verdicts.mjs";

/** So viel nimmt der Server an. */
const LONGEST = 2000;

/**
 * @typedef {{datei: string, x: number, y: number, bild?: string}} Spot
 * @param {object} actions
 * @param {{fetch: typeof fetch, token: string}} actions.server
 * @param {() => Promise<void>} actions.changed ein Urteil ist gemerkt
 * @param {{ask: (found: (spot: Spot) => void) => void, stop: () => void, show: (spot: Spot | null) => void} | null} [actions.marker] lässt eine Stelle auf dem Bild wählen; `null`, wo es keines gibt
 */
export function verdictPart({ server, changed, marker = null }) {
  let [office, entry, now] = [null, null, ""];
  /** Was der Nutzer angefangen hat, je Eintrag. Beim Blättern geht nichts verloren. @type {Map<string, {stamp: string, open: boolean, words: string, spot: Spot | null}>} */
  const drafts = new Map();
  let choosing = false;

  const like = sayingButton("verdict.like", "choice", () => once(like, () => judge({ art: "gefaellt" })));
  const change = sayingButton("verdict.change", "choice", () => {
    const { open } = draft();
    edit({ open: !open });
    if (!open) words.focus({ preventScroll: true });
  });
  const press = create("div", "", "press");
  press.append(like, change);

  const words = say(Object.assign(create("textarea"), { rows: 3, maxLength: LONGEST }), { example: "verdict.words", label: "verdict.words" });
  words.addEventListener("input", () => edit({ words: words.value }));
  words.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) keep.click();
    else if (event.key === "Escape") {
      edit({ open: false });
      change.focus({ preventScroll: true });
    } else return;
    event.preventDefault();
  });
  const mark = sayingButton("verdict.mark", "choice", () => {
    if (choosing) return stop();
    choosing = true;
    marker.ask((spot) => {
      choosing = false;
      edit({ spot });
    });
    render();
  });
  const unmark = sayingButton("verdict.unmark", "quiet-button", () => {
    edit({ spot: null });
    mark.focus({ preventScroll: true });
  });
  const keep = sayingButton("verdict.keep", "main-button", () => once(keep, () => {
    const { words: said, spot } = draft();
    return judge({ art: "aendern", text: said, stelle: spot });
  }));
  const where = create("p", "", "hint");
  const tools = create("div", "", "press");
  tools.append(mark, unmark, keep);
  const form = create("div", "", "wish");
  form.append(words, where, tools);

  const said = create("p", "", "said-so");
  const status = create("p", "", "hint");
  const undo = sayingButton("verdict.take_back", "quiet-button", () => once(undo, () => judge({ art: "offen" })));
  const trouble = create("p", "", "said trouble");
  trouble.setAttribute("role", "status");
  const before = create("details", "", "earlier");
  before.append(create("summary"), create("ul"));
  const root = say(create("section", "", "verdict"), { label: "verdict.yours" });
  root.append(say(create("h4"), { text: "verdict.yours" }), press, form, said, status, undo, trouble, before);

  /**
   * Was im Feld steht. Gemerkt wird es erst, wenn der Nutzer etwas tut: Sonst verdeckte ein leerer Entwurf das Urteil, das gleich vom Server kommt.
   * Ändert sich die Datei, passt die Stelle nicht mehr. Die Worte vielleicht schon.
   */
  function draft() {
    const known = drafts.get(entry.id);
    if (known?.stamp === entry.stempel) return known;
    const open = entry.urteil?.art === "aendern" && !entry.urteil.abgeschickt ? entry.urteil : null;
    return { stamp: entry.stempel, open: known?.open ?? false, words: known?.words || (open?.text ?? ""), spot: open?.stelle ?? null };
  }

  function edit(change) {
    drafts.set(entry.id, { ...draft(), ...change });
    if (change.open === false) stop();
    write(trouble, "");
    render();
  }

  function stop() {
    if (!choosing) return;
    choosing = false;
    marker.stop();
    render();
  }

  async function judge(wanted) {
    const judged = entry;
    // Mit dem Feld verschwindet auch sein Knopf, und die Tasten der Ansicht gingen ins Leere.
    const inside = root.contains(document.activeElement);
    const { trouble: why } = await judgeEntry(server, office.id, judged.id, { stempel: judged.stempel, ...wanted });
    if (!why) drafts.delete(judged.id);
    await changed();
    if (entry?.id === judged.id) {
      write(trouble, why ?? "");
      render();
      const focused = document.activeElement;
      if (inside && (focused === document.body || !focused.checkVisibility())) change.focus({ preventScroll: true });
    }
  }

  function render() {
    const { open, words: written, spot } = draft();
    const verdict = entry.urteil;
    const shown = open ? spot : (verdict?.stelle ?? null);
    like.setAttribute("aria-pressed", String(!open && verdict?.art === "gefaellt"));
    change.setAttribute("aria-pressed", String(open || verdict?.art === "aendern"));
    change.setAttribute("aria-expanded", String(open));
    form.hidden = !open;
    if (words.value !== written) words.value = written;
    mark.hidden = !marker || !hasPicture(entry);
    mark.setAttribute("aria-pressed", String(choosing));
    unmark.hidden = !spot;
    keep.disabled = !written.trim() && !spot;
    write(where, choosing ? text("verdict.marking") : spot ? text("verdict.spot", spot) : "");
    said.hidden = open || !verdict;
    write(said, verdict ? [verdict.text, verdict.stelle ? text("verdict.spot", verdict.stelle) : ""].filter(Boolean).join(" · ") : "");
    write(status, !open && verdict ? whether(verdict, now) : "");
    undo.hidden = open || !verdict || Boolean(verdict.abgeschickt);
    marker?.show(shown);
  }

  return {
    root,
    /** @param {object[]} earlier frühere Urteile, das neueste zuerst */
    show(here, next, time, earlier) {
      if (entry?.id !== next.id) {
        if (entry) stop();
        write(trouble, "");
        before.open = false;
      }
      [office, entry, now] = [here, next, time];
      before.hidden = !earlier.length;
      write(before.firstChild, text("verdict.earlier", { count: earlier.length }));
      keyed(before.lastChild, earlier.map((verdict, index) => ({ id: String(index), verdict })), () => create("li"), (line, { verdict }) => {
        write(line, formerly(verdict, now));
        line.title = whether(verdict, now);
      });
      render();
    },
    stop,
    leave() {
      if (entry) stop();
      entry = null;
    },
  };
}

