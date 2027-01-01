// Die Ansicht „Schlanke Sitzungen“ (Spec 8): was an bleibt, für alle und für einzelne Rollen. Reine Logik; wie es aussieht,
// steht in `panels/slim.mjs`.

import { shortDate } from "./amounts.mjs";
import { compare, text } from "./texts.mjs";

const KINDS = { plugins: "slim.plugins", server: "slim.servers", skills: "slim.skills", werkzeuge: "slim.tools" };
/** Wie eine Werkzeuggruppe heißt und wozu sie gut ist. */
const TOOLS = {
  artefakte: ["slim.artefacts", "slim.artefacts_for"],
  aufgabenliste: ["slim.todo", "slim.todo_for"],
  helfer: ["slim.helpers", "slim.helpers_for"],
  internet: ["slim.internet", "slim.internet_for"],
  konnektoren: ["slim.connectors", "slim.connectors_for"],
  mitgelieferte_skills: ["slim.bundled", "slim.bundled_for"],
  mitteilungen: ["slim.push", "slim.push_for"],
  notebooks: ["slim.notebooks", "slim.notebooks_for"],
  planmodus: ["slim.plan", "slim.plan_for"],
  powershell: ["slim.powershell", "slim.powershell_for"],
  pruefberichte: ["slim.findings", "slim.findings_for"],
  ueberwachen: ["slim.monitor", "slim.monitor_for"],
  workflows: ["slim.workflows", "slim.workflows_for"],
  worktrees: ["slim.worktrees", "slim.worktrees_for"],
  zeitplaene: ["slim.schedules", "slim.schedules_for"],
};
/** So nennt Claude Code Plugins, die aus dem Konto des Nutzers kommen. */
const ACCOUNT = "synced";

const idOf = (kind, name) => `${kind}/${name}`;
const idsOf = (lists) => new Set(Object.keys(KINDS).flatMap((kind) => (lists[kind] ?? []).map((name) => idOf(kind, name))));

/**
 * Was die Ansicht zeigt und der Nutzer ändert, bis er speichert.
 * @typedef {{on: boolean, everybody: Set<string>, roles: Map<string, Set<string>>}} Draft `roles`: was sie zusätzlich behalten
 */

const drafted = (on, { bleibt, rollen }) => ({ on, everybody: idsOf(bleibt), roles: new Map(rollen.map((row) => [row.rolle, idsOf(row.bleibt)])) });

/**
 * Wie die Ansicht beginnt. Hat der Nutzer noch nie gewählt, steht da der Vorschlag, und ohne ihn bleibt alles an: So schaltet
 * niemand aus Versehen etwas ab. Der Schalter selbst ist dann aus.
 * @param {object} facts Antwort von `/schlank`
 * @returns {Draft}
 */
export function begin(facts) {
  if (facts.gewaehlt) return drafted(facts.an, facts);
  if (facts.vorschlag) return drafted(false, facts.vorschlag);
  return { on: false, everybody: new Set(facts.vorhanden.map(({ art, name }) => idOf(art, name))), roles: new Map() };
}

/** Den Vorschlag übernehmen. Der Schalter bleibt, wie er steht. @returns {Draft} */
export const proposed = (facts, draft) => drafted(draft.on, facts.vorschlag);

/** Ein Häkchen. @param {string | null} role `null`: für alle @returns {Draft} */
export function toggled(draft, role, id) {
  const flipped = (ids) => (ids.has(id) ? new Set([...ids].filter((each) => each !== id)) : new Set([...ids, id]));
  if (role === null) return { ...draft, everybody: flipped(draft.everybody) };
  return { ...draft, roles: new Map([...draft.roles, [role, flipped(draft.roles.get(role) ?? new Set())]]) };
}

function lists(ids) {
  const found = Object.fromEntries(Object.keys(KINDS).map((kind) => [kind, []]));
  for (const id of [...ids].sort()) {
    const cut = id.indexOf("/");
    found[id.slice(0, cut)].push(id.slice(cut + 1));
  }
  return found;
}

/** So bekommt sie der Server. */
export const asked = (draft) => ({
  an: draft.on,
  bleibt: lists(draft.everybody),
  rollen: [...draft.roles].filter(([, ids]) => ids.size).map(([rolle, ids]) => ({ rolle, bleibt: lists(ids) })),
});

/** Ob das schon gespeichert ist. */
export const isSaved = (facts, draft) => facts.gewaehlt && JSON.stringify(asked(draft)) === JSON.stringify(asked(drafted(facts.an, facts)));
/** Ob der Vorschlag etwas anderes sagt als das, was dasteht. */
export const differs = (facts, draft) => Boolean(facts.vorschlag) && JSON.stringify(asked(draft)) !== JSON.stringify(asked(proposed(facts, draft)));

/** Links: alle zusammen, darunter jede Rolle mit dem, was sie zusätzlich behält. */
export function audience({ rollen }, draft) {
  const more = (name) => [...(draft.roles.get(name) ?? [])].filter((id) => !draft.everybody.has(id)).length;
  return [
    { id: "", name: text("slim.everybody"), note: text("slim.keeps", { count: draft.everybody.size }) },
    ...rollen.map(({ name }) => ({ id: name, name, note: more(name) ? text("slim.keeps_more", { count: more(name) }) : text("slim.like_everybody") })),
  ];
}

/**
 * Rechts: alles, was sich abschalten lässt, nach Art.
 * @param {string | null} role
 * @returns {{id: string, title: string, rows: {id: string, name: string, whole: string, about: string, used: string, on: boolean, fixed: boolean}[]}[]}
 *   `fixed`: Das behalten schon alle, für die Rolle gibt es nichts zu wählen
 */
export function shelves(facts, draft, role) {
  const mine = role === null ? draft.everybody : (draft.roles.get(role) ?? new Set());
  const there = new Map(facts.vorhanden.map((each) => [idOf(each.art, each.name), each]));
  // Was an bleiben soll und gerade fehlt, steht trotzdem da: Sonst ließe es sich nie mehr abwählen.
  const lost = Object.entries(lists(mine)).flatMap(([art, names]) => names.map((name) => ({ art, name, benutzt: null })));
  const all = [...there.values(), ...lost.filter(({ art, name }) => !there.has(idOf(art, name)))];
  return Object.entries(KINDS).map(([kind, title]) => ({
    id: kind,
    title: text(title),
    rows: all
      .filter(({ art }) => art === kind)
      .map((each) => {
        const id = idOf(kind, each.name);
        const fixed = role !== null && draft.everybody.has(id);
        return { id, ...called(each), used: used(facts, each), on: fixed || mine.has(id), fixed };
      })
      .sort((a, b) => compare(a.name, b.name)),
  })).filter(({ rows }) => rows.length);
}

function called({ art, name }) {
  if (art === "werkzeuge") {
    const [title, purpose] = TOOLS[name] ?? [];
    return { name: title ? text(title) : name, whole: name, about: purpose ? text(purpose) : "" };
  }
  if (art !== "plugins") return { name, whole: name, about: "" };
  const [short, source = ""] = name.split("@");
  return { name: short, whole: name, about: source === ACCOUNT ? text("slim.from_account") : source && text("slim.from", { source }) };
}

function used({ seit }, { benutzt }) {
  if (benutzt === null) return text("slim.missing");
  if (!seit) return "";
  return benutzt ? text("slim.used", { count: benutzt }) : text("slim.never_used");
}

/** Woher die Zahlen kommen, und ob das hier nur ein Vorschlag ist. */
export function counted({ seit, unlesbar, gewaehlt, vorschlag }) {
  return [
    !gewaehlt && vorschlag && text("slim.is_proposal"),
    seit ? text("slim.counted", { day: shortDate(seit) }) : text("slim.not_counted"),
    unlesbar.length && text("slim.unreadable", { files: unlesbar.join(", ") }),
  ].filter(Boolean).join(" ");
}
