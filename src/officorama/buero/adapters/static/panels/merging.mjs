// „Zusammenführen“ an einer geprüften Karte und an ihrem Branch (Spec 3.4): beginnen, zusehen, abbrechen, und was herauskam.

import { create, once, refill, say, sayingButton, write } from "../dom.mjs";
import { EVERY, isRunning, told, worthShowing } from "../merging.mjs";
import { text } from "../texts.mjs";

/**
 * @param {ReturnType<import("../actions.mjs").mergeOf>} merge
 * @param {(office: string) => void} [changed] es ist etwas zusammengeführt
 */
export function mergePart(merge, changed = () => {}) {
  const root = say(create("div", "", "merge-part"), { label: "merge.title" });
  root.setAttribute("role", "group");
  root.hidden = true;
  const line = create("p", "", "state");
  line.setAttribute("role", "status");
  const more = create("p", "", "quiet");
  const files = create("ul", "", "file-list");
  const output = create("details");
  const said = say(create("pre"), { label: "merge.output" });
  said.tabIndex = 0;
  output.append(say(create("summary"), { text: "merge.output" }), said);
  const trouble = create("p", "", "said trouble");
  trouble.setAttribute("role", "alert");
  const begin = sayingButton("merge.begin", "main-button", () => press());
  const cancel = sayingButton("merge.cancel", "choice", () => once(cancel, async () => {
    const [mine, { trouble: why }] = [turn, await merge.cancel(office, number)];
    if (mine === turn) write(trouble, why ?? "");
    await load();
  }));
  const page = say(create("a", "", "choice"), { text: "merge.open_request" });
  Object.assign(page, { target: "_blank", rel: "noopener noreferrer" });
  const anyway = sayingButton("merge.anyway", "choice", () => press(true));
  const rather = sayingButton("merge.rather_not", "quiet-button", () => {
    asking = false;
    write(trouble, "");
    draw();
    begin.focus();
  });
  const row = create("div", "", "row");
  row.append(begin, cancel, page, anyway, rather);
  root.append(line, more, files, output, trouble, row);

  let [office, number] = [null, 0];
  /** Was der Server zuletzt sagte; `null`, bis es da ist. */
  let offer = null;
  /** Ohne Prüfbefehl fragt es nach. */
  let asking = false;
  let seen;
  /** Zählt mit jeder anderen Karte: Kommt eine Antwort danach, gilt sie nicht mehr. */
  let turn = 0;
  let timer = 0;

  function draw() {
    root.hidden = !worthShowing(offer) && !trouble.textContent;
    if (root.hidden) return;
    const now = offer && told(offer);
    root.dataset.kind = now?.kind ?? "";
    write(line, now?.words ?? "");
    write(more, now?.more ?? "");
    refill(files, now?.files ?? [], (paths) => paths.map((path) => create("li", path)));
    files.hidden = !now?.files.length;
    output.hidden = !now?.output;
    if (said.textContent !== (now?.output ?? "")) {
      write(said, now?.output ?? "");
      said.scrollTop = said.scrollHeight;
    }
    begin.hidden = !now?.canBegin || asking;
    say(begin, { text: now?.kind === "failed" ? "merge.retry" : "merge.begin" });
    cancel.hidden = !now?.canCancel;
    page.hidden = !now?.page;
    if (now?.page) page.href = now.page;
    anyway.hidden = rather.hidden = !asking;
  }

  async function load() {
    const mine = turn;
    clearTimeout(timer);
    const { answer, trouble: why } = await merge.look(office, number);
    if (mine !== turn) return;
    const before = isRunning(offer);
    if (answer) offer = answer;
    else write(trouble, why);
    // Was fehlt, steht schon da. Zweimal muss es niemand lesen.
    if (trouble.textContent === offer?.fehlt) write(trouble, "");
    if (before && !isRunning(offer)) changed(office);
    // Bei Rot und Abbruch ist die Ausgabe das, wonach der Nutzer sucht.
    if (isRunning(offer) || (before && offer?.lauf?.ergebnis !== "fertig")) output.open = true;
    draw();
    if (isRunning(offer) && root.isConnected) timer = setTimeout(load, EVERY);
  }

  function press(unchecked = false) {
    return once(begin, async () => {
      const mine = turn;
      write(trouble, "");
      asking = false;
      const { trouble: why, asks } = await merge.begin(office, number, unchecked);
      if (mine !== turn) return;
      asking = Boolean(asks);
      write(trouble, why ?? "");
      await load();
      if (mine !== turn) return;
      // Der gedrückte Knopf ist weg. Der Fokus geht dorthin, wo es weitergeht.
      if (asking) anyway.focus();
      else if (!cancel.hidden) cancel.focus();
    });
  }

  return {
    root,
    /**
     * @param {string | null} place Kennung des Büros; `null`: Hier gibt es nichts zusammenzuführen
     * @param {number} nr
     * @param {unknown} change bleibt gleich, solange sich an Board und Git nichts bewegt hat
     */
    show(place, nr, change) {
      if (place !== office || nr !== number) {
        turn += 1;
        clearTimeout(timer);
        [office, number, offer, asking, seen] = [place, nr, null, false, undefined];
        write(trouble, "");
        output.open = false;
        draw();
      }
      if (!place) return;
      const facet = JSON.stringify([place, nr, change, text("merge.begin")]);
      if (facet === seen) return;
      seen = facet;
      load();
    },
    /** Gleich beginnen, wie mit dem eigenen Knopf. */
    begin: () => press(),
  };
}
