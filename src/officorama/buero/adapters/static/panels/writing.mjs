// Ein Feld für Nachrichten mit Anhängen, in der Karte und für das ganze Büro. Jeder Empfänger hat seinen eigenen Entwurf.

import { create, keyed, say, write } from "../dom.mjs";
import { added } from "../starting.mjs";
import { carriesFiles, Drafts, filesIn, isPicture } from "../steering.mjs";
import { text as phrase } from "../texts.mjs";
import { describe, tile } from "./tile.mjs";

/**
 * @param {(to: string, message: object) => Promise<{trouble?: string | null, said?: string}>} send
 * @param {() => void} [changed] der Nutzer hat weitergeschrieben oder das Feld verlassen
 */
export function writingForm(send, changed = () => {}) {
  const drafts = new Drafts();
  let to = null;
  let able = false;
  let writable = false;
  let spare = false;
  /** Ob gerade eine Maustaste oder ein Finger unten ist. */
  let pressed = false;
  /** Er hat das Feld verlassen, aber der Klick dazu ist noch nicht zu Ende. */
  let leaving = false;
  const root = create("form", "", "writing");
  const label = create("label");
  const field = create("textarea");
  Object.assign(field, { rows: 2, autocomplete: "off" });
  label.append(say(create("span"), { text: "writing.label" }), field);
  const tiles = say(create("ul", "", "enclosures"), { label: "enclosure.title" });
  const press = say(create("button", "", "choice"), { text: "writing.send", title: "writing.key" });
  const row = create("div", "", "row");
  row.append(press, say(create("span", "", "hint"), { text: "writing.key" }));
  const said = create("p", "", "said");
  said.setAttribute("aria-live", "polite");
  root.append(label, tiles, row, said);

  function update() {
    const bare = spare && !able && drafts.isEmpty(to) && !leaving && document.activeElement !== field;
    root.classList.toggle("bare", bare);
    label.hidden = bare;
    row.hidden = spare && !able;
    if (field.value !== drafts.text(to)) field.value = drafts.text(to);
    field.disabled = !writable;
    field.placeholder = able ? phrase("enclosure.hint") : "";
    keyed(tiles, drafts.enclosures(to), ({ id, file }) => tile(file, () => drop(id)), (node, { file }) => {
      describe(node, file);
      node.querySelector("button").disabled = drafts.sending(to);
    });
    tiles.hidden = !tiles.children.length;
    press.disabled = !able || !drafts.ready(to);
    const { text, trouble } = drafts.note(to);
    write(said, text);
    said.classList.toggle("trouble", trouble);
  }

  /** @param {DataTransfer} transfer */
  function enclose(transfer) {
    if (able) drafts.enclose(to, filesIn(transfer));
    else drafts.say(to, { trouble: phrase("enclosure.unreachable") });
    update();
    field.focus();
  }

  function drop(id) {
    drafts.drop(to, id);
    // Der Knopf verschwindet mit dem Anhang. Zuerst der Fokus, sonst ginge ein Feld, das nur dafür da war, unter ihm weg.
    field.focus();
    update();
    changed();
  }

  async function submit() {
    const [receiver, message] = [to, able ? drafts.take(to) : null];
    if (message === null) return;
    // „Senden“ geht gleich aus, der Fokus soll nicht mitgehen.
    if (document.activeElement === press) field.focus();
    update();
    // Wer inzwischen eine andere Karte offen hat, findet die Antwort bei der Rückkehr.
    drafts.sent(receiver, message, await send(receiver, message));
    update();
  }

  field.addEventListener("input", () => {
    drafts.write(to, field.value);
    update();
    changed();
  });
  // Ein leeres Feld, das nur zum Vorbereiten da war, geht jetzt weg. Verlässt er es mit der Maus, dann erst, wenn er
  // loslässt: Vorher rückte weg, worauf er gerade drückt, und der Klick ginge ins Leere.
  field.addEventListener("blur", () => {
    leaving = true;
    if (!pressed) left();
  });
  addEventListener("pointerdown", () => (pressed = true), true);
  for (const end of ["pointerup", "pointercancel"]) {
    addEventListener(end, () => {
      pressed = false;
      if (leaving) left();
    }, true);
  }

  /** Der Klick selbst kommt gleich nach dem Loslassen, deshalb erst danach. */
  function left() {
    setTimeout(() => {
      leaving = false;
      update();
      changed();
    });
  }

  field.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || !(event.ctrlKey || event.metaKey)) return;
    event.preventDefault();
    submit();
  });
  field.addEventListener("paste", (event) => {
    if (!isPicture(event.clipboardData)) return;
    event.preventDefault();
    enclose(event.clipboardData);
  });
  root.addEventListener("dragover", (event) => {
    if (!writable || !carriesFiles(event.dataTransfer)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
    root.classList.add("aimed");
  });
  root.addEventListener("dragleave", (event) => {
    if (!root.contains(event.relatedTarget)) root.classList.remove("aimed");
  });
  root.addEventListener("drop", (event) => {
    root.classList.remove("aimed");
    if (!writable || !carriesFiles(event.dataTransfer)) return;
    event.preventDefault();
    enclose(event.dataTransfer);
  });
  root.addEventListener("submit", (event) => {
    event.preventDefault();
    submit();
  });

  return {
    root,
    /** Die Zeile mit „Senden“, für weitere Knöpfe. */
    row,
    /**
     * @param {string} next wem geschrieben wird
     * @param {boolean} reachable ob sich etwas abschicken lässt
     * @param {boolean} open ob man trotzdem schon schreiben kann, etwa um den Text zu kopieren
     * @param {boolean} sparing ob das Feld fehlt, solange sich nichts abschicken lässt und kein Entwurf darin steht
     */
    show(next, reachable, open = reachable, sparing = false) {
      [to, able, writable, spare] = [next, reachable, open, sparing];
      update();
    },
    /** Ob nur noch die Meldung zu sehen ist. */
    isBare: () => root.classList.contains("bare"),
    /** Der Entwurf an diesen Empfänger. */
    draft: (receiver) => drafts.text(receiver),
    /** Etwas Vorbereitetes: Es steht da, damit der Nutzer es liest und selbst abschickt. @param {File[]} files hängen gleich daran */
    prepare(receiver, text, files = []) {
      drafts.write(receiver, added(drafts.text(receiver), text));
      drafts.replaceEnclosures(receiver, files);
      update();
      field.focus();
      // Gelesen wird von vorn.
      field.setSelectionRange(0, 0);
      field.scrollTop = 0;
    },
    /** Sagt etwas unter dem Feld, bis der Nutzer weiterschreibt. */
    say(receiver, words) {
      drafts.say(receiver, words);
      update();
    },
    focus: () => field.focus(),
  };
}
