// Die Git-Ansicht in Worten und Linien (Spec 3.4): welcher Branch wohin gehört, was ihm fehlt und wie der Verlauf aussieht. Reine Logik.

import { ago } from "./amounts.mjs";
import { listFor, number, text, textFor } from "./texts.mjs";

const GROUPS = [
  { id: "arbeit", title: "branches.working", hint: "branches.working_hint", empty: "branches.working_empty" },
  { id: "wartet", title: "branches.waiting", hint: "branches.waiting_hint", empty: "branches.waiting_empty" },
  { id: "fertig", title: "branches.done", hint: "branches.done_hint", empty: "branches.done_empty" },
];
/** So viele Dateien mit Konflikt stehen in der Zeile, die übrigen im Tooltip. */
const FILES_SHOWN = 3;
/** So viele Branches nennt eine vorbereitete Nachricht. */
const NAMED = 30;
/** So viele Commits kommen auf einmal, und mehr als die Grenze gibt der Server nicht heraus (Spec 5). */
const PAGE = 200;
const MOST_COMMITS = 5000;
/** Breiter wird das Bild des Verlaufs nicht: Was darüber hinausgeht, liegt auf der letzten Spur. */
export const MOST_LANES = 10;

/** Wie viele Commits die Ansicht als Nächstes fragt; `null`, wenn es keine älteren mehr gibt oder sie an der Grenze ist. */
export function further(count, view) {
  if (view && !view.mehr) return null;
  return count < MOST_COMMITS ? Math.min(count + PAGE, MOST_COMMITS) : null;
}

const byTime = (a, b) => Date.parse(b.letzter.zeit) - Date.parse(a.letzter.zeit);
const mainOf = ({ haupt }) => haupt?.name ?? "main";

/** Bleibt gleich, solange es derselbe Branch ist. */
const idOf = ({ name, worktree, letzter }) => (name === null ? `worktree:${worktree?.name ?? letzter.id}` : `branch:${name}`);

/** Wie ein Branch in der Liste heißt; ohne Namen ist es ein Worktree, in dem keiner ausgecheckt ist. */
export const nameOf = ({ name, worktree }) => name ?? text("branches.no_branch", { worktree: worktree?.name ?? "" });

/** Wer es war: die Person, sonst die Rolle, sonst das Team. */
export const makerOf = ({ wer }) => wer ?? text("branches.team");

/** Die drei Gruppen, jede mit dem Neuesten zuerst. */
export function groups({ branches }) {
  return GROUPS.map(({ id, title, hint, empty }) => ({
    id,
    title: text(title),
    hint: text(hint),
    empty: text(empty),
    branches: branches.filter(({ stand }) => stand === id).sort(byTime).map((branch) => ({ ...branch, id: idOf(branch) })),
  }));
}

/** Was an einem Branch noch offen ist, jedes für sich ein Satzteil. Was null ist oder niemand weiß, fehlt. */
export function facts(branch, view) {
  const { vor, hinter, ungepusht, hinter_origin, worktree, nicht_committet, uebernommen } = branch;
  const main = mainOf(view);
  return [
    nicht_committet > 0 && text("branches.uncommitted", { count: nicht_committet }),
    ungepusht > 0 && text("branches.unpushed", { count: ungepusht }),
    hinter_origin > 0 && text("branches.behind_remote", { count: hinter_origin }),
    uebernommen === "inhaltlich" && text("branches.squashed", { main }),
    !uebernommen && vor > 0 && text("branches.ahead", { count: vor, main }),
    !uebernommen && hinter > 0 && text("branches.behind", { count: hinter, main }),
    worktree && (worktree.fehlt ? text("branches.worktree_lost", { name: worktree.name }) : worktree.hauptordner ? text("branches.main_folder") : text("branches.worktree", { name: worktree.name })),
  ].filter(Boolean);
}

/**
 * Was beim Zusammenführen geschähe.
 * @returns {{kind: "smooth" | "clash" | "unsure", words: string, files: string} | null} `files` sind alle, die der Server nennt; `null`, wenn es nichts zusammenzuführen gibt
 */
export function merging({ zusammenfuehren: trial }, view) {
  if (!trial) return null;
  const main = mainOf(view);
  if (trial.stand === "glatt") return { kind: "smooth", words: text("branches.smooth", { main }), files: "" };
  if (trial.stand === "unverwandt") return { kind: "unsure", words: text("branches.unrelated", { main }), files: "" };
  if (trial.stand === "unbekannt") return { kind: "unsure", words: text("branches.unknown"), files: "" };
  const shown = trial.dateien.slice(0, FILES_SHOWN);
  const more = trial.dateien.length - shown.length + trial.weitere;
  const files = shown.join(", ");
  return { kind: "clash", words: more ? text("branches.clash_more", { files, count: more }) : text("branches.clash", { files }), files: trial.dateien.join("\n") };
}

const REASONS = { ohne_rolle: "branches.catch_nobodys", nicht_da: "branches.catch_away", nicht_frei: "branches.catch_busy" };

/** Wie viele Branches so weit zurückliegen, dass sie aufholen sollten, und noch nicht an der Reihe sind. */
export const overdue = (view, office) => view.branches.filter((branch) => branch.aufholen === "noetig" && !isQueued(branch, office)).length;

const turnOf = ({ name }, office) => office?.git?.aufholen.find(({ branch }) => branch === name) ?? null;
const isQueued = (branch, office) => ["wartet", "gebeten"].includes(turnOf(branch, office)?.stand);

/** Ob an diesem Branch „Aufholen lassen“ steht. */
export const canCatchUp = (branch, office) => Boolean(branch.aufholen) && !isQueued(branch, office);

/** Wie es mit dem Aufholen dieses Branches steht; `null`, wenn ihn niemand darum bat. */
export function catchingUp(branch, office) {
  const turn = turnOf(branch, office);
  if (!turn) return null;
  const { stand, wer: who, grund, karten: count } = turn;
  if (stand === "gebeten") return text("branches.catch_asked", { who });
  if (stand === "liegen_geblieben") return text("branches.catch_left", { who });
  const words = text(REASONS[grund] ?? "branches.catch_next", { who: who ?? "" });
  return count ? text("branches.catch_cards", { words, count }) : words;
}

/** Wie viele noch aufholen sollen, in einem Satz; leer, wenn die Reihe leer ist. */
export function catchQueue(office) {
  const count = office?.git?.aufholen.length ?? 0;
  return count ? text("branches.catch_queue", { count }) : "";
}

/** Der Hauptbranch und der Hauptordner in einem Satz. */
export function mainline({ haupt, nicht_committet }) {
  const open = nicht_committet ? text("branches.main_uncommitted", { count: nicht_committet }) : "";
  if (!haupt) return [text("branches.no_main"), open].filter(Boolean).join(" ");
  const { name: main, ungepusht, hinter_origin } = haupt;
  const pushed = ungepusht === null ? text("branches.main_no_remote", { main }) : ungepusht ? text("branches.main_unpushed", { main, count: ungepusht }) : text("branches.main_pushed", { main });
  return [pushed, hinter_origin ? text("branches.main_behind", { count: hinter_origin }) : "", open].filter(Boolean).join(" ");
}

/** Die Karte, von der die Rede ist, wenn es sie am Board gibt. */
export const cardOf = ({ karte }, office) => (karte === null ? null : office?.kanban?.karten.find(({ nummer }) => nummer === karte) ?? null);

function named(branches, office) {
  const names = branches.slice(0, NAMED).map((branch) => (branch.name === null ? textFor(office, "branches.no_branch", { worktree: branch.worktree?.name ?? "" }) : `\`${branch.name}\``));
  const more = branches.length - names.length;
  return more ? textFor(office, "branches.names_more", { names: names.join(", "), count: more }) : listFor(office, names);
}

/** „Zusammenführen lassen“: eine Nachricht an die Leitung; leer, wenn nichts zusammenzuführen ist. */
export function mergeOrder(view, office) {
  const ready = view.branches.filter(({ stand, zusammenfuehren: trial }) => stand === "wartet" && trial && trial.stand !== "unverwandt").sort(byTime);
  if (!ready.length) return "";
  const clashing = ready.filter(({ zusammenfuehren: { stand } }) => stand === "konflikt");
  const main = mainOf(view);
  return [
    textFor(office, "branches.order_merge", { count: ready.length, names: named(ready, office), main }),
    clashing.length ? textFor(office, "branches.order_clashes", { count: clashing.length, names: named(clashing, office) }) : "",
    textFor(office, "branches.order_check"),
  ].filter(Boolean).join(" ");
}

/** „Aufräumen lassen“. Nach einem Squash lehnt `git branch -d` ab, darum steht so ein Branch nur im eigenen Satz. */
export function cleanOrder(view, office) {
  const done = view.branches.filter(({ stand }) => stand === "fertig").sort(byTime);
  if (!done.length) return "";
  const main = mainOf(view);
  const [branches, loose] = [done.filter(({ name }) => name !== null), done.filter(({ name }) => name === null)];
  const squashed = branches.filter(({ uebernommen }) => uebernommen === "inhaltlich");
  const merged = branches.filter(({ uebernommen }) => uebernommen !== "inhaltlich");
  const checkedOut = branches.filter(({ worktree }) => worktree?.hauptordner);
  return [
    textFor(office, "branches.order_tidy"),
    merged.length ? textFor(office, "branches.order_clean", { count: merged.length, names: named(merged, office), main }) : "",
    squashed.length ? textFor(office, "branches.order_squashed", { count: squashed.length, names: named(squashed, office), main }) : "",
    checkedOut.length ? textFor(office, "branches.order_main_folder", { names: named(checkedOut, office), main }) : "",
    done.some(({ worktree }) => worktree && !worktree.hauptordner) ? textFor(office, "branches.order_worktrees") : "",
    loose.length ? textFor(office, "branches.order_loose", { count: loose.length, names: named(loose, office) }) : "",
    textFor(office, "branches.order_remote"),
  ].filter(Boolean).join(" ");
}

/** „+12 −3“; was kein Text ist, hat keine Zeilen. */
export const lines = ({ dazu, weg, bild }) => (bild ? text("branches.picture") : dazu === null ? text("branches.not_text") : `+${number(dazu)} −${number(weg)}`);

export const written = (commit, now) => text("branches.by", { who: makerOf(commit), when: ago(commit.zeit, now) });

/**
 * Eine Änderung Zeile für Zeile. Der Kopf mit den Dateinamen fehlt: Sie stehen schon darüber.
 * @returns {{kind: "add" | "remove" | "place" | "same", words: string}[]}
 */
export function changed(diff) {
  const all = diff.replace(/\n$/, "").split("\n");
  const first = all.findIndex((line) => line.startsWith("@@"));
  if (first < 0) return [];
  const kinds = { "+": "add", "-": "remove", "@": "place" };
  return all.slice(first).map((words) => ({ kind: kinds[words[0]] ?? "same", words }));
}

/**
 * Der Verlauf als Linien. Der Hauptbranch liegt immer ganz links.
 * @param {{id: string, eltern: string[]}[]} commits das Neueste zuerst
 * @param {string | null} main sein letzter Commit
 * @returns {{lane: number, above: [number, number][], below: [number, number][]}[]} je Commit seine Spur und die Linien
 *   darüber (von der Oberkante zur Mitte) und darunter (von der Mitte zur Unterkante), je von welcher Spur zu welcher
 */
export function lanes(commits, main) {
  /** Je Spur der Commit, auf den sie zuläuft; `null`, wenn sie frei ist. */
  const waiting = [null];
  const passed = new Set();
  const free = () => {
    const found = waiting.indexOf(null, 1);
    return found < 0 ? waiting.length : found;
  };
  const narrow = (lane) => Math.min(lane, MOST_LANES - 1);
  const drawn = (pairs) => pairs.map((pair) => pair.map(narrow));
  return commits.map(({ id, eltern }) => {
    const before = waiting.flatMap((wanted, lane) => (wanted === null ? [] : [lane]));
    const here = before.filter((lane) => waiting[lane] === id);
    const lane = id === main ? 0 : here[0] ?? free();
    const above = before.map((each) => [each, here.includes(each) ? lane : each]);
    for (const each of here) waiting[each] = null;
    passed.add(id);
    const below = before.filter((each) => !here.includes(each)).map((each) => [each, each]);
    // Steht ein Vorgänger schon darüber (die Uhr eines PCs ging falsch), führt keine Linie mehr zu ihm.
    eltern.filter((parent) => !passed.has(parent)).forEach((parent, index) => {
      const known = index ? waiting.indexOf(parent) : -1;
      const next = known >= 0 ? known : waiting[lane] == null && !index ? lane : free();
      waiting[next] = parent;
      if (known < 0 || !below.some(([from, to]) => from === lane && to === next)) below.push([lane, next]);
    });
    return { lane: narrow(lane), above: drawn(above), below: drawn(below) };
  });
}
